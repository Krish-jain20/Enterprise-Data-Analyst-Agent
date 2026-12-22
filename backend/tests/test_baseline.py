"""Tests for the read-only database user, document search and the baseline."""

import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal

import psycopg
import pytest
from pydantic import BaseModel

from app.agents.baseline import AnswerDraft, Baseline, SqlDraft
from app.agents.models import Answer, DocumentPage
from app.gateway.gateway import EMBEDDING_SIZE, Gateway, Reply
from app.retrieval.chunks import CHUNK_CHARACTERS, Chunk, read_chunks, split_text
from app.retrieval.search import DocumentSearch
from app.seed.load import create_tables
from app.seed.readonly_role import create_readonly_role
from app.settings import Settings
from app.sql.connection import connect
from app.sql.execute import MAX_ROWS, execute_readonly
from tests.test_seed import DATA_DIR, settings  # noqa: F401 (a fixture)


@pytest.fixture
def seeded(settings: Settings) -> Iterator[Settings]:  # noqa: F811
    """The test database with empty tables and the read-only user."""
    with connect(settings) as connection:
        create_tables(connection)
        create_readonly_role(connection, settings)
    yield settings


class FakeGateway(Gateway):
    """Gives fixed replies, and one direction in vector space per keyword."""

    def __init__(self, sql: str | None = "SELECT count(*) AS states FROM states") -> None:
        self.sql = sql
        self.messages: list[str] = []

    async def generate[Output: BaseModel](
        self, purpose: str, instructions: str, message: str, output_type: type[Output]
    ) -> Reply[Output]:
        self.messages.append(message)
        draft: Any = SqlDraft(sql=self.sql)
        if output_type is AnswerDraft:
            pages = [DocumentPage(id="refunds", page=2)]
            draft = AnswerDraft(behaviour="answer", text="27 states.", citations=pages)
        return Reply(output=draft, cost_usd=0.5, cached=False)

    async def embed(
        self, texts: list[str], task: Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    ) -> tuple[list[list[float]], float]:
        words = ["refund", "parcel"]
        padding = [0.0] * (EMBEDDING_SIZE - 3)
        vectors = [[*(float(w in t) for w in words), 0.1, *padding] for t in texts]
        return vectors, 0.25


def make_chunk(document_id: str, text: str) -> Chunk:
    return Chunk(
        document_id=document_id,
        title="T",
        version=1,
        superseded_on=None,
        region="all",
        page=2,
        text=text,
        page_text=text,
    )


def ask(settings: Settings, gateway: FakeGateway) -> Answer:  # noqa: F811
    async def run() -> Answer:
        search = DocumentSearch(settings.qdrant_url, gateway, collection="test_documents")
        await search.rebuild([make_chunk("lost", "a parcel"), make_chunk("refunds", "a refund")])
        answer = await Baseline(settings, gateway, search).answer("What is a refund?", "admin")
        await search.close()
        return answer

    return asyncio.run(run())


# The read-only database user


def test_the_readonly_user_can_read(seeded: Settings) -> None:
    result = asyncio.run(execute_readonly(seeded, "SELECT count(*) AS states FROM states"))

    assert (result.columns, result.rows, result.truncated) == (["states"], [(27,)], False)


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM states",
        "INSERT INTO category_translation VALUES ('a', 'b')",
        "DROP TABLE states",
        "CREATE TABLE hacked (id int)",
        "SELECT 1; DROP TABLE states",
        "COPY (SELECT 1) TO PROGRAM 'touch /tmp/hacked'",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT rolpassword FROM pg_authid",
        "SET default_transaction_read_only = off",
    ],
)
def test_the_readonly_user_cannot_do_anything_else(seeded: Settings, query: str) -> None:
    with pytest.raises(psycopg.Error):
        asyncio.run(execute_readonly(seeded, query))


def test_the_limits_do_not_depend_on_the_readonly_setting_alone(seeded: Settings) -> None:
    """Even in a transaction that allows writes, the user has no permission to write."""
    user = seeded.model_copy(
        update={
            "postgres_user": "analyst_readonly",
            "postgres_password": seeded.postgres_readonly_password,
        }
    )
    with connect(user) as connection, pytest.raises(psycopg.errors.InsufficientPrivilege):
        connection.execute("DELETE FROM states")


def test_long_results_are_cut(seeded: Settings) -> None:
    result = asyncio.run(execute_readonly(seeded, "SELECT * FROM generate_series(1, 5000)"))

    assert len(result.rows) == MAX_ROWS
    assert result.truncated


# Chunks


def test_chunks_cover_all_text_and_overlap() -> None:
    text = "".join(chr(65 + i % 26) for i in range(1450))
    pieces = split_text(text)

    assert [len(piece) for piece in pieces] == [600, 600, 450]
    assert all(len(piece) <= CHUNK_CHARACTERS for piece in pieces)
    assert pieces[0][-100:] == pieces[1][:100]
    assert split_text("") == []


def test_every_pdf_page_becomes_a_chunk() -> None:
    chunks = read_chunks(Path(DATA_DIR) / "documents")

    assert len({chunk.document_id for chunk in chunks}) == 38
    window = [c for c in chunks if c.document_id == "refund-policy-v2" and "30 days" in c.text]
    assert {chunk.page for chunk in window} == {1}


# The baseline


def test_the_baseline_uses_search_and_sql_then_answers(seeded: Settings) -> None:
    gateway = FakeGateway()

    answer = ask(seeded, gateway)

    assert answer == Answer(
        behaviour="answer",
        text="27 states.",
        sql="SELECT count(*) AS states FROM states",
        citations=[DocumentPage(id="refunds", page=2)],
        retrieved=[DocumentPage(id="refunds", page=2), DocumentPage(id="lost", page=2)],
        cost_usd=1.25,
    )
    sql_message, answer_message = gateway.messages
    assert "CREATE TABLE refunds" in sql_message
    assert "DROP TABLE" not in sql_message
    assert "states\n27" in answer_message


def test_a_failed_query_is_reported_to_the_model(seeded: Settings) -> None:
    gateway = FakeGateway(sql="SELECT nonsense")

    ask(seeded, gateway)

    assert 'The query failed: column "nonsense" does not exist' in gateway.messages[1]


def test_no_query_is_fine(seeded: Settings) -> None:
    gateway = FakeGateway(sql=None)

    assert ask(seeded, gateway).sql is None
    assert "No query was needed." in gateway.messages[1]
