"""Runs the test questions and saves a results file. Use `make eval` or `make eval-smoke`."""

import argparse
import asyncio
import hashlib
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from pydantic import BaseModel

from app.agents.baseline import Baseline
from app.gateway.gateway import CHAT_MODEL, EMBEDDING_MODEL, Gateway, GatewayError, has_api_key
from app.retrieval.search import DocumentSearch
from app.settings import Settings
from app.sql.connection import connect_readonly
from evals.runners.cases import Case, System, read_cases
from evals.runners.grade import Grade, grade, rows_match, run_query
from evals.runners.metrics import CaseResult, Metrics, Score, compute_metrics

EVALS = Path(__file__).parents[1]
DATASET = EVALS / "datasets" / "golden_v1.jsonl"
CASE_TIMEOUT_SECONDS = 180


class RunResult(BaseModel):
    config: str
    # True means the scores say nothing about a real system.
    is_dummy: bool
    models: list[str]
    started_at: datetime
    git_sha: str
    dataset: str
    dataset_sha256: str
    metrics: Metrics
    cases: list[CaseResult]


def check_references(cases: list[Case], connection: psycopg.Connection) -> list[str]:
    """Return the ids of cases whose reference SQL no longer gives the expected rows."""
    return [
        case.id
        for case in cases
        if case.reference_sql is not None
        and case.expected_rows is not None
        and not rows_match(run_query(connection, case.reference_sql), case.expected_rows)
    ]


async def run_cases(
    cases: list[Case], system: System, connection: psycopg.Connection, seconds_per_case: float = 0
) -> list[CaseResult]:
    """Start at most one case every seconds_per_case, to stay under the provider's rate limit."""
    results = []
    for number, case in enumerate(cases, start=1):
        started = time.monotonic()
        result = await _run_case(case, system, connection)
        results.append(result)
        print(f"{number}/{len(cases)} {case.id}: {result.error or result.grade.verdict}")
        if number < len(cases) and not (result.answer and result.answer.cached_calls):
            await asyncio.sleep(max(0, seconds_per_case - (time.monotonic() - started)))
    return results


async def _run_case(case: Case, system: System, connection: psycopg.Connection) -> CaseResult:
    answer, error = None, None
    started = time.monotonic()
    try:
        async with asyncio.timeout(CASE_TIMEOUT_SECONDS):
            answer = await system(case.question, case.role)
    except Exception as exception:  # One crash must not stop the run. It counts as a failure.
        error = str(exception) if isinstance(exception, GatewayError) else type(exception).__name__
    seconds = round(time.monotonic() - started, 3)

    if answer:
        result = grade(case, answer, connection)
    else:
        result = Grade(behaviour=False, facts=None, documents=None, sql=None, verdict="fail")
    return CaseResult(case=case, answer=answer, error=error, grade=result, seconds=seconds)


def save_result(result: RunResult, folder: Path) -> Path:
    name = f"{result.started_at:%Y-%m-%dT%H%M%SZ}-{result.git_sha}-{result.config}.json"
    path = folder / name
    # Mode "x" refuses to overwrite an older result.
    with path.open("x") as file:
        file.write(result.model_dump_json(indent=1) + "\n")
    return path


def print_summary(result: RunResult) -> None:
    metrics = result.metrics
    print(f"\n{'Question type':<24}{'Pass':>6}{'Fail':>6}{'Not graded yet':>16}")
    for name, v in [*metrics.verdicts_by_type.items(), ("all", metrics.verdicts)]:
        print(f"{name:<24}{v.passed:>6}{v.failed:>6}{v.not_graded_yet:>16}")
    print()
    for name in Metrics.model_fields:
        score = getattr(metrics, name)
        if isinstance(score, Score):
            rate = "nothing to count" if score.rate is None else f"{score.rate:.1%}"
            print(f"{name:<24}{score.count:>4}/{score.total:<4}{rate}")
    if metrics.seconds_p50 is not None and metrics.seconds_p95 is not None:
        p50, p95 = f"{metrics.seconds_p50:.1f}", f"{metrics.seconds_p95:.1f}"
        print(f"{'seconds per question':<24}p50 {p50}, p95 {p95}")
    print(f"{'cached model calls':<24}{metrics.cached_calls}")
    print(f"{'cost at list price':<24}${metrics.total_cost_usd:.4f}")


async def run_baseline(
    settings: Settings,
    cases: list[Case],
    connection: psycopg.Connection,
    use_cache: bool,
    seconds_per_case: float,
) -> list[CaseResult]:
    gateway = Gateway(settings.redis_url, use_cache)
    search = DocumentSearch(settings.qdrant_url, gateway)
    try:
        if not await search.is_ready():
            sys.exit("The documents are not indexed. Run `make seed` first.")
        baseline = Baseline(settings, gateway, search)
        return await run_cases(cases, baseline.answer, connection, seconds_per_case)
    finally:
        await search.close()
        await gateway.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="run only the small subset")
    parser.add_argument("--use-cache", action="store_true", help="reuse saved model replies")
    # Two chat calls per case. 10 seconds keeps a run under 15 calls a minute.
    parser.add_argument("--seconds-per-case", type=float, default=10)
    options = parser.parse_args()

    if not has_api_key():
        sys.exit("GEMINI_API_KEY is not set in .env. See the README.")
    cases = [case for case in read_cases(DATASET) if case.split == "dev"]
    config = "baseline"
    if options.smoke:
        cases = [case for case in cases if case.smoke]
        config += "-smoke"

    started_at = datetime.now(UTC)
    settings = Settings.from_env()
    try:
        connection = connect_readonly(settings)
    except psycopg.OperationalError:
        sys.exit("Cannot open the database as the read-only user. Run `make seed` first.")
    with connection:
        try:
            wrong = check_references(cases, connection)
        except psycopg.errors.UndefinedTable:
            sys.exit("The database is empty. Run `make seed` first.")
        if wrong:
            sys.exit(f"The database does not match the expected answers of: {', '.join(wrong)}.")
        results = asyncio.run(
            run_baseline(settings, cases, connection, options.use_cache, options.seconds_per_case)
        )

    result = RunResult(
        config=config,
        is_dummy=False,
        models=[CHAT_MODEL, EMBEDDING_MODEL],
        started_at=started_at,
        git_sha=os.environ["GIT_SHA"],
        dataset=DATASET.name,
        dataset_sha256=hashlib.sha256(DATASET.read_bytes()).hexdigest(),
        metrics=compute_metrics(results),
        cases=results,
    )
    print_summary(result)
    print(f"\nSaved to evals/results/{save_result(result, EVALS / 'results').name}")


if __name__ == "__main__":
    main()
