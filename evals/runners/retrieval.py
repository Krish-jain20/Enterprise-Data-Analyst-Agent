"""Measures document search alone, one improvement at a time. Use `make eval-retrieval`."""

import argparse
import asyncio
import os
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from app.agents.models import DocumentPage
from app.gateway.gateway import CHAT_MODEL, EMBEDDING_MODEL, Gateway, has_api_key
from app.retrieval.search import DocumentSearch, SearchOptions
from app.settings import Settings
from evals.runners.cases import Case, read_cases
from evals.runners.metrics import Score
from evals.runners.run import DATASET, EVALS, dataset_hash, save_result

LIMIT = 5
# Keep under the free limits: 100 embeddings and 15 chat calls a minute.
SECONDS_PER_SEARCH = 0.7
SECONDS_PER_RERANK = 4.5

# Every step keeps the options of the steps before it.
STEPS = {
    "baseline": SearchOptions(),
    "+ titles": SearchOptions(titles=True),
    "+ hybrid": SearchOptions(titles=True, hybrid=True),
    "+ current only": SearchOptions(titles=True, hybrid=True, current_only=True),
    "+ whole pages": SearchOptions(titles=True, hybrid=True, current_only=True, whole_pages=True),
    "+ rerank": SearchOptions(
        titles=True, hybrid=True, current_only=True, whole_pages=True, rerank=True
    ),
}

# Everything except reranking, then the same with one part removed. A part that can be
# removed without a loss is not worth keeping.
ALL_BUT_RERANK = STEPS["+ whole pages"]
WITHOUT_ONE = {
    "all but rerank": ALL_BUT_RERANK,
    "- titles": ALL_BUT_RERANK.model_copy(update={"titles": False}),
    "- hybrid": ALL_BUT_RERANK.model_copy(update={"hybrid": False}),
    "- current only": ALL_BUT_RERANK.model_copy(update={"current_only": False}),
    "- whole pages": ALL_BUT_RERANK.model_copy(update={"whole_pages": False}),
}


class SearchResult(BaseModel):
    case_id: str
    found: list[DocumentPage]
    # Position of the first expected page, counting from 1. None when it was not found.
    rank: int | None
    expected: int
    expected_found: int
    seconds: float


class StepResult(BaseModel):
    name: str
    options: SearchOptions
    # Expected pages that are in the top 5.
    recall_at_5: Score
    # Results in the top 5 that are an expected page. A repeated page counts once.
    precision_at_5: Score
    # Average of 1/rank: 1.0 means the expected page always came first.
    mrr: float
    first_place: Score
    seconds_p50: float
    total_cost_usd: float
    cases: list[SearchResult]


class RetrievalResult(BaseModel):
    config: str
    models: list[str]
    started_at: datetime
    git_sha: str
    dataset: str
    dataset_sha256: str
    steps: list[StepResult]


def judge_search(case: Case, found: list[DocumentPage], seconds: float) -> SearchResult:
    expected = [item if isinstance(item, list) else [item] for item in case.documents]
    ranks = [n for n, page in enumerate(found, start=1) if any(page in item for item in expected)]
    return SearchResult(
        case_id=case.id,
        found=found,
        rank=ranks[0] if ranks else None,
        expected=len(expected),
        expected_found=sum(any(page in found for page in item) for item in expected),
        seconds=round(seconds, 3),
    )


def summarise(
    name: str, options: SearchOptions, cases: list[SearchResult], cost: float
) -> StepResult:
    return StepResult(
        name=name,
        options=options,
        recall_at_5=Score.of(sum(c.expected_found for c in cases), sum(c.expected for c in cases)),
        precision_at_5=Score.of(
            sum(c.expected_found for c in cases), sum(len(c.found) for c in cases)
        ),
        mrr=round(statistics.mean(1 / c.rank if c.rank else 0 for c in cases), 4),
        first_place=Score.of(sum(c.rank == 1 for c in cases), len(cases)),
        seconds_p50=statistics.median(c.seconds for c in cases),
        total_cost_usd=cost,
        cases=cases,
    )


async def measure(
    search: DocumentSearch, cases: list[Case], name: str, options: SearchOptions
) -> StepResult:
    results, total_cost = [], 0.0
    for case in cases:
        started = time.monotonic()
        chunks, cost = await search.search(case.question, LIMIT, options)
        seconds = time.monotonic() - started
        total_cost += cost
        pages = [DocumentPage(id=chunk.document_id, page=chunk.page) for chunk in chunks]
        results.append(judge_search(case, pages, seconds))
        pause = SECONDS_PER_RERANK if options.rerank else SECONDS_PER_SEARCH
        await asyncio.sleep(max(0, pause - seconds))
    return summarise(name, options, results, total_cost)


async def run(
    settings: Settings, cases: list[Case], steps: dict[str, SearchOptions]
) -> list[StepResult]:
    gateway = Gateway(settings.redis_url, use_cache=False)
    search = DocumentSearch(settings.qdrant_url, gateway)
    try:
        if not await search.is_ready():
            sys.exit("The documents are not indexed for this version. Run `make seed` first.")
        print(
            f"{'Step':<16}{'Recall@5':>10}{'Precision@5':>13}{'MRR':>7}{'First':>8}{'Seconds':>9}"
        )
        results = []
        for name, options in steps.items():
            step = await measure(search, cases, name, options)
            results.append(step)
            recall, precision, first = step.recall_at_5, step.precision_at_5, step.first_place
            print(
                f"{name:<16}{f'{recall.count}/{recall.total}':>10}"
                f"{f'{precision.count}/{precision.total}':>13}{step.mrr:>7.2f}"
                f"{f'{first.count}/{first.total}':>8}{step.seconds_p50:>9.2f}"
            )
        return results
    finally:
        await search.close()
        await gateway.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--without-one", action="store_true", help="remove one part at a time")
    without_one = parser.parse_args().without_one

    if not has_api_key():
        sys.exit("GEMINI_API_KEY is not set in .env. See the README.")
    cases = [case for case in read_cases(DATASET) if case.split == "dev" and case.documents]
    started_at = datetime.now(UTC)
    result = RetrievalResult(
        config="retrieval-without-one" if without_one else "retrieval",
        models=[EMBEDDING_MODEL] if without_one else [EMBEDDING_MODEL, CHAT_MODEL],
        started_at=started_at,
        git_sha=os.environ["GIT_SHA"],
        dataset=Path(DATASET).name,
        dataset_sha256=dataset_hash(),
        steps=asyncio.run(run(Settings.from_env(), cases, WITHOUT_ONE if without_one else STEPS)),
    )
    print(f"\nSaved to evals/results/{save_result(result, EVALS / 'results').name}")


if __name__ == "__main__":
    main()
