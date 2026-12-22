"""Tests for each search improvement. They use a real Qdrant and a fake model."""

import asyncio
from datetime import date
from typing import Any, Literal

import pytest
from pydantic import BaseModel

from app.agents.models import DocumentPage
from app.gateway.gateway import EMBEDDING_SIZE, Gateway, Reply
from app.retrieval.chunks import Chunk
from app.retrieval.search import DocumentSearch, PageOrder, SearchOptions
from app.retrieval.words import split_words
from app.settings import Settings
from evals.runners.retrieval import judge_search, summarise
from tests.test_evals import POLICY, make_case


class FakeGateway(Gateway):
    """Understands only the idea "refund", and that each "x" makes a text less relevant."""

    def __init__(self, order: list[int] | None = None) -> None:
        self.order = order or []

    async def generate[Output: BaseModel](
        self, purpose: str, instructions: str, message: str, output_type: type[Output]
    ) -> Reply[Output]:
        output: Any = PageOrder(numbers=self.order)
        return Reply(output=output, cost_usd=0.5, cached=False)

    async def embed(
        self, texts: list[str], task: Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    ) -> tuple[list[list[float]], float]:
        padding = [0.0] * (EMBEDDING_SIZE - 2)
        vectors = [[float("refund" in t.lower()), 0.1 + t.count("x"), *padding] for t in texts]
        return vectors, 0.25


def make_chunk(document_id: str, text: str, **changes: Any) -> Chunk:
    chunk = Chunk(
        document_id=document_id,
        title="Note",
        version=1,
        superseded_on=None,
        region="all",
        page=1,
        text=text,
        page_text=text,
    )
    return chunk.model_copy(update=changes)


def search(
    chunks: list[Chunk], question: str, options: SearchOptions, order: list[int] | None = None
) -> list[Chunk]:
    async def run() -> list[Chunk]:
        engine = DocumentSearch(
            Settings.from_env().qdrant_url, FakeGateway(order), collection="test_search"
        )
        await engine.rebuild(chunks)
        assert await engine.is_ready()
        found, _ = await engine.search(question, 5, options)
        await engine.close()
        return found

    return asyncio.run(run())


def test_titles_help_when_the_text_does_not_name_its_topic() -> None:
    chunks = [
        make_chunk("other", "Within 30 days."),
        make_chunk("policy", "Within 30 days.", title="Refund Policy"),
    ]

    found = search(chunks, "refund", SearchOptions(titles=True))

    assert found[0].document_id == "policy"


def test_hybrid_search_finds_an_exact_word() -> None:
    chunks = [make_chunk(f"filler{n}", "Something else.") for n in range(5)]
    chunks.append(make_chunk("bahia", "The depot in Bahia flooded."))

    found = search(chunks, "What happened in Bahia?", SearchOptions(hybrid=True))

    assert found[0].document_id == "bahia"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How long is the refund window?", {"v2"}),
        ("How long was the old refund window?", {"v1", "v2"}),
    ],
)
def test_replaced_documents_only_appear_for_questions_about_the_past(
    question: str, expected: set[str]
) -> None:
    chunks = [
        make_chunk("v1", "The refund window is 7 days.", superseded_on=date(2018, 3, 1)),
        make_chunk("v2", "The refund window is 30 days."),
    ]

    for hybrid in (False, True):
        found = search(chunks, question, SearchOptions(current_only=True, hybrid=hybrid))
        assert {chunk.document_id for chunk in found} == expected


def test_whole_pages_replace_chunks_and_appear_once() -> None:
    page = "Refund part one. Refund part two."
    chunks = [
        make_chunk("policy", "Refund part one.", page_text=page),
        make_chunk("policy", "Refund part two.", page_text=page),
    ]

    found = search(chunks, "refund", SearchOptions(whole_pages=True))

    assert [chunk.text for chunk in found] == [page]


def test_reranking_uses_the_models_order_and_survives_bad_numbers() -> None:
    chunks = [make_chunk("a", "refund"), make_chunk("b", "refund x"), make_chunk("c", "refund xx")]
    before = search(chunks, "refund", SearchOptions())

    after = search(chunks, "refund", SearchOptions(rerank=True), order=[2, 99, 2, -1])

    assert [chunk.document_id for chunk in before] == ["a", "b", "c"]
    assert [chunk.document_id for chunk in after] == ["c", "a", "b"]


def test_words_are_split_without_punctuation() -> None:
    assert split_words("Refunds: 1 March, 2018!") == ["refunds", "1", "march", "2018"]


def test_search_scores() -> None:
    other = DocumentPage(id="customer-faq", page=1)
    case = make_case(documents=[POLICY])
    results = [
        judge_search(case, [POLICY, POLICY, other], 1),
        judge_search(case, [other, POLICY], 2),
        judge_search(case, [other], 3),
    ]

    step = summarise("test", SearchOptions(), results, cost=0)

    assert [result.rank for result in results] == [1, 2, None]
    assert (step.recall_at_5.count, step.recall_at_5.total) == (2, 3)
    assert (step.precision_at_5.count, step.precision_at_5.total) == (2, 6)
    assert step.mrr == 0.5
    assert (step.first_place.count, step.seconds_p50) == (1, 2)
