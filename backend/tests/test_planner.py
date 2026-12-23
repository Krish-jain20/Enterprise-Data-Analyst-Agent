"""Tests for the planner graph: the plan, query repair and the step limit."""

import asyncio
from typing import Any

import psycopg
import pytest
from pydantic import BaseModel, ValidationError

from app.agents.baseline import AnswerDraft
from app.agents.models import Answer, DocumentPage
from app.agents.planner import MAX_STEPS, Plan, PlannedAgent, Query, Step
from app.gateway.gateway import Reply
from app.retrieval.search import DocumentSearch
from app.settings import Settings
from tests.test_baseline import FakeGateway, make_chunk, seeded  # noqa: F401 (a fixture)
from tests.test_seed import settings  # noqa: F401 (a fixture)

GOOD = "SELECT count(*) AS states FROM states"
BAD = "SELECT nonsense"
SEARCH = Step(tool="search_documents", task="refund")
QUERY = Step(tool="query_database", task="count the states")


class ScriptedGateway(FakeGateway):
    """Returns the given plan, then the given queries in order."""

    def __init__(self, steps: list[Step], queries: list[str]) -> None:
        super().__init__()
        self.plan = Plan(steps=steps)
        self.queries = list(queries)
        self.purposes: list[str] = []

    async def generate[Output: BaseModel](
        self, purpose: str, instructions: str, message: str, output_type: type[Output]
    ) -> Reply[Output]:
        self.purposes.append(purpose)
        self.messages.append(message)
        output: Any = self.plan
        if output_type is Query:
            output = Query(sql=self.queries.pop(0))
        elif output_type is AnswerDraft:
            pages = [DocumentPage(id="refunds", page=2)]
            output = AnswerDraft(behaviour="answer", text="27 states.", citations=pages)
        return Reply(output=output, cost_usd=0.5, cached=False)


def ask(settings: Settings, gateway: ScriptedGateway) -> Answer:  # noqa: F811
    async def run() -> Answer:
        search = DocumentSearch(settings.qdrant_url, gateway, collection="test_planner")
        await search.rebuild([make_chunk("lost", "a parcel"), make_chunk("refunds", "a refund")])
        try:
            return await PlannedAgent(settings, gateway, search).answer("Why?", "analyst_north")
        finally:
            await search.close()

    return asyncio.run(run())


def test_the_plan_decides_which_tools_run(seeded: Settings) -> None:  # noqa: F811
    gateway = ScriptedGateway([SEARCH, QUERY], [GOOD])

    answer = ask(seeded, gateway)

    assert gateway.purposes == ["plan", "sql", "answer"]
    assert answer.sql == GOOD
    assert [page.id for page in answer.retrieved] == ["refunds", "lost"]
    assert answer.cost_usd == 1.75
    # The query writer sees its task, the passages and who is asking.
    assert "count the states" in gateway.messages[1]
    assert "a refund" in gateway.messages[1]
    assert "only see the north region" in gateway.messages[1]
    # The final answer sees all the evidence.
    assert "a refund" in gateway.messages[2]
    assert "states\n27" in gateway.messages[2]


def test_a_tool_that_is_not_in_the_plan_does_not_run(seeded: Settings) -> None:  # noqa: F811
    documents_only = ask(seeded, ScriptedGateway([SEARCH], []))
    assert documents_only.sql is None

    database_only = ask(seeded, ScriptedGateway([QUERY], [GOOD]))
    assert database_only.retrieved == []


def test_the_same_page_is_kept_once(seeded: Settings) -> None:  # noqa: F811
    answer = ask(seeded, ScriptedGateway([SEARCH, SEARCH], []))

    assert len(answer.retrieved) == 2


def test_a_broken_query_is_repaired(seeded: Settings) -> None:  # noqa: F811
    gateway = ScriptedGateway([QUERY], [BAD, GOOD])

    answer = ask(seeded, gateway)

    assert answer.sql == GOOD
    assert [(run.sql, run.attempt, run.error is None) for run in answer.queries] == [
        (BAD, 1, False),
        (GOOD, 2, True),
    ]
    # The second try sees the broken query and the reason it failed.
    assert BAD in gateway.messages[2]
    assert 'column "nonsense" does not exist' in gateway.messages[2]


def test_repair_stops_after_two_retries(seeded: Settings) -> None:  # noqa: F811
    gateway = ScriptedGateway([QUERY, SEARCH], [BAD] * 5)

    answer = ask(seeded, gateway)

    assert [run.attempt for run in answer.queries] == [1, 2, 3]
    assert answer.sql == BAD
    # The rest of the plan still runs, and the answer is told about the failure.
    assert answer.retrieved
    assert "The query failed" in gateway.messages[-1]


def test_each_query_step_gets_its_own_retries(seeded: Settings) -> None:  # noqa: F811
    answer = ask(seeded, ScriptedGateway([QUERY, QUERY], [BAD, GOOD, BAD, GOOD]))

    assert [run.attempt for run in answer.queries] == [1, 2, 1, 2]


def test_the_step_limit_counts_retries(seeded: Settings) -> None:  # noqa: F811
    gateway = ScriptedGateway([QUERY] * MAX_STEPS, [BAD] * 50)

    answer = ask(seeded, gateway)

    assert len(answer.queries) == MAX_STEPS == 8
    assert gateway.purposes[-1] == "answer"


def test_a_write_is_refused_like_any_broken_query(seeded: Settings) -> None:  # noqa: F811
    answer = ask(seeded, ScriptedGateway([QUERY], ["DELETE FROM states", GOOD]))

    assert answer.queries[0].error is not None
    assert "read-only" in answer.queries[0].error or "permission" in answer.queries[0].error


def test_a_database_that_is_down_is_not_a_broken_query(seeded: Settings) -> None:  # noqa: F811
    down = seeded.model_copy(update={"postgres_port": 1})

    with pytest.raises(psycopg.OperationalError):
        ask(down, ScriptedGateway([QUERY], [GOOD]))


@pytest.mark.parametrize(
    "plan",
    [
        {"steps": []},
        {"steps": [QUERY.model_dump()] * (MAX_STEPS + 1)},
        {"steps": [{"tool": "delete_everything", "task": "x"}]},
    ],
)
def test_an_invalid_plan_is_refused(plan: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate(plan)
