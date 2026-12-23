"""Runs the test questions and saves a results file. Use `make eval` or `make eval-smoke`."""

import argparse
import asyncio
import hashlib
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import psycopg
from pydantic import BaseModel

from app.agents.baseline import Baseline
from app.agents.planner import PlannedAgent
from app.gateway.gateway import (
    CHAT_MODEL,
    EMBEDDING_MODEL,
    DailyLimitError,
    Gateway,
    GatewayError,
    has_api_key,
)
from app.retrieval.search import DocumentSearch, SearchOptions
from app.settings import Settings
from app.sql.connection import connect_readonly
from evals.runners.cases import Case, System, read_cases
from evals.runners.grade import Grade, grade, rows_match, run_query
from evals.runners.metrics import CaseResult, Metrics, Score, compute_metrics

EVALS = Path(__file__).parents[1]
DATASETS = EVALS / "datasets"
DATASET = DATASETS / "golden_v1.jsonl"
DATASET_NAMES = ["golden_v1", "conversation_v1", "calculation_v1", "refusal_v1"]
CASE_TIMEOUT_SECONDS = 180

BEST_SEARCH = SearchOptions(titles=True, hybrid=True, current_only=True, rerank=True)

# The systems we can score, oldest first. Each one changes one thing.
SYSTEMS: dict[str, tuple[type[Baseline] | type[PlannedAgent], SearchOptions]] = {
    "baseline": (Baseline, SearchOptions()),
    "better-search": (Baseline, SearchOptions(titles=True, hybrid=True, current_only=True)),
    "better-search-rerank": (Baseline, BEST_SEARCH),
    # The planner of milestone 5, plus Python and follow-ups from milestone 6.
    "agent": (PlannedAgent, BEST_SEARCH),
}


class RunResult(BaseModel):
    config: str
    # True means the scores say nothing about a real system.
    is_dummy: bool
    models: list[str]
    started_at: datetime
    git_sha: str
    dataset: str
    dataset_sha256: str
    # Set when saved answers were graded again after a test question changed.
    rescored_from: str | None = None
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
            answer = await system(case.question, case.role, case.history)
    except DailyLimitError:  # Not the system's fault, so do not score it. Stop the run.
        raise
    except Exception as exception:  # One crash must not stop the run. It counts as a failure.
        error = str(exception) if isinstance(exception, GatewayError) else type(exception).__name__
    seconds = round(time.monotonic() - started, 3)

    if answer:
        result = grade(case, answer, connection)
    else:
        result = Grade(behaviour=False, facts=None, documents=None, sql=None, verdict="fail")
    return CaseResult(case=case, answer=answer, error=error, grade=result, seconds=seconds)


def rescore(old: RunResult, cases: list[Case], connection: psycopg.Connection) -> list[CaseResult]:
    """Grade the saved answers again with the current questions. Calls no model."""
    current = {case.id: case for case in cases}
    results = []
    for result in old.cases:
        case = current[result.case.id]
        if case.question != result.case.question or case.role != result.case.role:
            sys.exit(f"{case.id} asks something else now, so its saved answer cannot be reused.")
        new_grade = grade(case, result.answer, connection) if result.answer else result.grade
        results.append(result.model_copy(update={"case": case, "grade": new_grade}))
    return results


class SavedResult(Protocol):
    """What every kind of results file has."""

    config: str
    started_at: datetime
    git_sha: str

    def model_dump_json(self, *, indent: int) -> str: ...


def dataset_hash(dataset: Path = DATASET) -> str:
    return hashlib.sha256(dataset.read_bytes()).hexdigest()


def save_result(result: SavedResult, folder: Path) -> Path:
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


async def run_system(
    settings: Settings,
    name: str,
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
        agent, options = SYSTEMS[name]
        system = agent(settings, gateway, search, options)
        return await run_cases(cases, system.answer, connection, seconds_per_case)
    finally:
        await search.close()
        await gateway.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="run only the small subset")
    parser.add_argument("--dataset", choices=DATASET_NAMES, default="golden_v1")
    parser.add_argument("--system", choices=SYSTEMS, default="agent")
    parser.add_argument("--use-cache", action="store_true", help="reuse saved model replies")
    # Most cases need four or five chat calls. The free tier allows about 15 a minute.
    parser.add_argument("--seconds-per-case", type=float, default=20)
    parser.add_argument(
        "--rescore", metavar="FILE", help="grade the answers in a results file again"
    )
    options = parser.parse_args()
    dataset = DATASETS / f"{options.dataset}.jsonl"

    if not options.rescore and not has_api_key():
        sys.exit("GEMINI_API_KEY is not set in .env. See the README.")
    cases = [case for case in read_cases(dataset) if case.split == "dev"]
    old = None
    config = options.system
    if dataset != DATASET:
        config += f"-{dataset.stem}"
    if options.smoke:
        cases = [case for case in cases if case.smoke]
        config += "-smoke"

    if options.rescore:
        old = RunResult.model_validate_json((EVALS / "results" / options.rescore).read_text())
        config = f"{old.config}-rescored"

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
        if old:
            results = rescore(old, cases, connection)
        else:
            try:
                results = asyncio.run(
                    run_system(
                        settings,
                        options.system,
                        cases,
                        connection,
                        options.use_cache,
                        options.seconds_per_case,
                    )
                )
            except DailyLimitError as error:
                sys.exit(f"{error}. Nothing was saved. Try again after the limit resets.")

    result = RunResult(
        config=config,
        is_dummy=False,
        models=old.models if old else [CHAT_MODEL, EMBEDDING_MODEL],
        rescored_from=options.rescore,
        started_at=started_at,
        git_sha=os.environ["GIT_SHA"],
        dataset=dataset.name,
        dataset_sha256=dataset_hash(dataset),
        metrics=compute_metrics(results),
        cases=results,
    )
    print_summary(result)
    print(f"\nSaved to evals/results/{save_result(result, EVALS / 'results').name}")


if __name__ == "__main__":
    main()
