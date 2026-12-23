"""Tests for the planner graph: the plan, query repair and the step limit."""

import asyncio
from typing import Any

import psycopg
import pytest
from pydantic import BaseModel, ValidationError

from app.agents.baseline import AnswerDraft
from app.agents.models import Answer, DocumentPage, Turn
from app.agents.planner import MAX_STEPS, FullQuestion, Plan, PlannedAgent, Program, Query, Step
from app.gateway.gateway import Reply
from app.retrieval.search import DocumentSearch
from app.settings import Settings
from tests.test_baseline import FakeGateway, make_chunk, seeded  # noqa: F401 (a fixture)
from tests.test_seed import settings  # noqa: F401 (a fixture)

GOOD = "SELECT count(*) AS states FROM states"
BAD = "SELECT nonsense"
SEARCH = Step(tool="search_documents", task="refund")
QUERY = Step(tool="query_database", task="count the states")
CALCULATE = Step(tool="calculate", task="double the number of states")
DOUBLE = "print(rows_1[0]['states'] * 2)"


class ScriptedGateway(FakeGateway):
    """Returns the given plan, then the given queries and programs in order."""

    def __init__(
        self, steps: list[Step], queries: list[str], programs: list[str] | None = None
    ) -> None:
        super().__init__()
        self.plan = Plan(steps=steps)
        self.queries = list(queries)
        self.programs = list(programs or [])
        self.purposes: list[str] = []

    async def generate[Output: BaseModel](
        self, purpose: str, instructions: str, message: str, output_type: type[Output]
    ) -> Reply[Output]:
        self.purposes.append(purpose)
        self.messages.append(message)
        output: Any = self.plan
        if output_type is Query:
            output = Query(sql=self.queries.pop(0))
        elif output_type is Program:
            output = Program(code=self.programs.pop(0))
        elif output_type is FullQuestion:
            output = FullQuestion(question="Why did refunds rise in the south?")
        elif output_type is AnswerDraft:
            pages = [DocumentPage(id="refunds", page=2)]
            output = AnswerDraft(behaviour="answer", text="27 states.", citations=pages)
        return Reply(output=output, cost_usd=0.5, cached=False)


def ask(
    settings: Settings,  # noqa: F811
    gateway: ScriptedGateway,
    history: list[Turn] | None = None,
) -> Answer:
    async def run() -> Answer:
        search = DocumentSearch(settings.qdrant_url, gateway, collection="test_planner")
        await search.rebuild([make_chunk("lost", "a parcel"), make_chunk("refunds", "a refund")])
        try:
            agent = PlannedAgent(settings, gateway, search)
            return await agent.answer("Why?", "analyst_north", history)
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


def test_a_program_uses_the_query_results(seeded: Settings) -> None:  # noqa: F811
    gateway = ScriptedGateway([QUERY, CALCULATE], [GOOD], [DOUBLE])

    answer = ask(seeded, gateway)

    assert gateway.purposes == ["plan", "sql", "python", "answer"]
    assert answer.programs[0].output == "54"
    assert "Program output:\n54" in gateway.messages[-1]


def test_exact_decimals_are_numbers_in_a_program(seeded: Settings) -> None:  # noqa: F811
    query = "SELECT 2.50 AS price, date '2018-03-01' AS day"
    program = "print(rows_1[0]['price'] * 2, rows_1[0]['day'])"

    answer = ask(seeded, ScriptedGateway([QUERY, CALCULATE], [query], [program]))

    assert answer.programs[0].output == "5.0 2018-03-01"


def test_a_program_gets_every_row_but_the_model_sees_a_sample(
    seeded: Settings,  # noqa: F811
) -> None:
    query = "SELECT n FROM generate_series(1, 1000) AS n ORDER BY n"
    program = "print(sum(row['n'] for row in rows_1))"
    gateway = ScriptedGateway([QUERY, CALCULATE], [query], [program])

    answer = ask(seeded, gateway)

    assert answer.programs[0].output == "500500"
    seen = gateway.messages[2]
    assert "rows_1[:5] == [{'n': 1}, {'n': 2}, {'n': 3}, {'n': 4}, {'n': 5}]" in seen
    assert "len(rows_1) == 1000" in seen
    assert "6" not in seen.partition("Query result")[2]


def test_a_broken_program_is_repaired(seeded: Settings) -> None:  # noqa: F811
    gateway = ScriptedGateway([QUERY, CALCULATE], [GOOD], ["print(1 / 0)", DOUBLE])

    answer = ask(seeded, gateway)

    assert [(run.attempt, run.output) for run in answer.programs] == [(1, None), (2, "54")]
    assert "ZeroDivisionError" in gateway.messages[3]


def test_a_follow_up_is_rewritten_with_the_chat(seeded: Settings) -> None:  # noqa: F811
    gateway = ScriptedGateway([QUERY], [GOOD])
    history = [Turn(question="Why did refunds rise in the north?", answer="A new policy.")]

    answer = ask(seeded, gateway, history)

    assert gateway.purposes == ["rewrite", "plan", "sql", "answer"]
    assert "refunds rise in the north" in gateway.messages[0]
    # Every later step sees the full question.
    assert all("Why did refunds rise in the south?" in m for m in gateway.messages[1:])
    assert answer.rewritten_question == "Why did refunds rise in the south?"


def test_a_first_question_is_not_rewritten(seeded: Settings) -> None:  # noqa: F811
    gateway = ScriptedGateway([QUERY], [GOOD])

    assert ask(seeded, gateway).rewritten_question is None
    assert "rewrite" not in gateway.purposes
