"""The planner agent, built as a LangGraph graph.

    rewrite (only if there is a chat) -> plan -> search, query or calculate, once per step -> answer

A failed query or program goes back to its node, which sees the error and tries again.
"""

from collections.abc import Sequence
from typing import Any, Literal

import psycopg
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.agents.baseline import ANSWER_PROMPT, PASSAGES, AnswerDraft
from app.agents.context import PROMPTS, USERS, format_passages, format_result, read_schema
from app.agents.models import Answer, DocumentPage, ProgramRun, QueryRun, Role, Turn
from app.gateway.gateway import Gateway
from app.python.execute import Rows, execute_python, to_rows
from app.retrieval.chunks import Chunk
from app.retrieval.search import DocumentSearch, SearchOptions
from app.settings import Settings
from app.sql.execute import execute_readonly

# Every search, query and program counts as a step, and so does every retry.
MAX_STEPS = 8
MAX_ATTEMPTS = 3
# Programs get many more rows than fit in a prompt.
PROGRAM_ROWS = 10_000
SAMPLE_ROWS = 5

PLAN_PROMPT = PROMPTS / "plan_v2.md"
SQL_PROMPT = PROMPTS / "sql_v1.md"
PYTHON_PROMPT = PROMPTS / "python_v1.md"
REWRITE_PROMPT = PROMPTS / "rewrite_v1.md"


class Step(BaseModel):
    tool: Literal["query_database", "search_documents", "calculate"]
    task: str


class Plan(BaseModel):
    steps: list[Step] = Field(min_length=1, max_length=MAX_STEPS)


class Query(BaseModel):
    sql: str


class Program(BaseModel):
    code: str


class FullQuestion(BaseModel):
    question: str


class State(BaseModel):
    """Everything the graph knows about one question. Each node returns the fields it changed."""

    question: str
    role: Role
    history: list[Turn] = []
    todo: list[Step] = []
    steps_taken: int = 0
    passages: list[Chunk] = []
    queries: list[QueryRun] = []
    # The rows of every query that worked, for the Python programs.
    results: list[Rows] = []
    programs: list[ProgramRun] = []
    draft: AnswerDraft | None = None
    cost_usd: float = 0
    cached_calls: int = 0


class PlannedAgent:
    def __init__(
        self,
        settings: Settings,
        gateway: Gateway,
        search: DocumentSearch,
        options: SearchOptions | None = None,
    ) -> None:
        self._settings = settings
        self._gateway = gateway
        self._search = search
        self._options = options or SearchOptions()
        self._schema = read_schema()
        self._plan_prompt = PLAN_PROMPT.read_text()
        self._sql_prompt = SQL_PROMPT.read_text()
        self._python_prompt = PYTHON_PROMPT.read_text()
        self._rewrite_prompt = REWRITE_PROMPT.read_text()
        # The same answer prompt as the baseline, so a comparison shows what the planner adds.
        self._answer_prompt = ANSWER_PROMPT.read_text()

        graph = StateGraph(State)
        graph.add_node("rewrite", self._rewrite)
        graph.add_node("plan", self._plan)
        graph.add_node("search_documents", self._search_documents)
        graph.add_node("query_database", self._query_database)
        graph.add_node("calculate", self._calculate)
        graph.add_node("answer", self._answer)
        graph.add_conditional_edges(START, _first_node, ["rewrite", "plan"])
        graph.add_edge("rewrite", "plan")
        tools = ["search_documents", "query_database", "calculate"]
        for node in ("plan", *tools):
            graph.add_conditional_edges(node, _next_node, [*tools, "answer"])
        graph.add_edge("answer", END)
        self._graph = graph.compile()

    async def answer(self, question: str, role: Role, history: list[Turn] | None = None) -> Answer:
        state = State.model_validate(
            await self._graph.ainvoke(State(question=question, role=role, history=history or []))
        )
        assert state.draft is not None  # noqa: S101 (the graph always ends in the answer node)
        # Show the last query that worked, or the last one that failed if none did.
        shown = [run for run in state.queries if run.error is None] or state.queries
        pages = [DocumentPage(id=chunk.document_id, page=chunk.page) for chunk in state.passages]
        return Answer(
            behaviour=state.draft.behaviour,
            text=state.draft.text,
            sql=shown[-1].sql if shown else None,
            queries=state.queries,
            programs=state.programs,
            rewritten_question=state.question if state.question != question else None,
            citations=state.draft.citations,
            retrieved=pages,
            cost_usd=state.cost_usd,
            cached_calls=state.cached_calls,
        )

    async def _rewrite(self, state: State) -> dict[str, Any]:
        chat = "\n\n".join(f"Question: {t.question}\nAnswer: {t.answer}" for t in state.history)
        reply = await self._gateway.generate(
            "rewrite",
            self._rewrite_prompt,
            f"Chat so far:\n{chat}\n\nNew question: {state.question}",
            FullQuestion,
        )
        return {
            "question": reply.output.question,
            **_add_cost(state, reply.cost_usd, reply.cached),
        }

    async def _plan(self, state: State) -> dict[str, Any]:
        reply = await self._gateway.generate(
            "plan",
            self._plan_prompt,
            f"Database schema:\n{self._schema}\n\n{_describe_request(state)}",
            Plan,
        )
        return {"todo": reply.output.steps, **_add_cost(state, reply.cost_usd, reply.cached)}

    async def _search_documents(self, state: State) -> dict[str, Any]:
        found, cost = await self._search.search(state.todo[0].task, PASSAGES, self._options)
        return {
            "todo": state.todo[1:],
            "steps_taken": state.steps_taken + 1,
            "passages": state.passages + [c for c in found if c not in state.passages],
            **_add_cost(state, cost),
        }

    async def _query_database(self, state: State) -> dict[str, Any]:
        reply = await self._gateway.generate(
            "sql",
            self._sql_prompt,
            f"Database schema:\n{self._schema}\n\n{_describe_request(state)}\n"
            f"Task: {state.todo[0].task}\n\n{_describe_evidence(state)}",
            Query,
        )
        # The first query that works gives the variable rows_1, the next one rows_2, and so on.
        name = f"rows_{len(state.results) + 1}"
        run, rows = await self._run(reply.output.sql, _next_attempt(state.queries), name)
        return {
            "todo": _remaining_steps(state, run),
            "steps_taken": state.steps_taken + 1,
            "queries": [*state.queries, run],
            "results": state.results + ([rows] if run.error is None else []),
            **_add_cost(state, reply.cost_usd, reply.cached),
        }

    async def _calculate(self, state: State) -> dict[str, Any]:
        reply = await self._gateway.generate(
            "python",
            self._python_prompt,
            f"{_describe_request(state)}\nTask: {state.todo[0].task}\n\n"
            f"{_describe_evidence(state, for_program=True)}",
            Program,
        )
        code = reply.output.code
        data = {f"rows_{number}": rows for number, rows in enumerate(state.results, start=1)}
        result = await execute_python(self._settings, code, data)
        run = ProgramRun(
            code=code,
            attempt=_next_attempt(state.programs),
            output=result.output,
            error=result.error,
        )
        return {
            "todo": _remaining_steps(state, run),
            "steps_taken": state.steps_taken + 1,
            "programs": [*state.programs, run],
            **_add_cost(state, reply.cost_usd, reply.cached),
        }

    async def _answer(self, state: State) -> dict[str, Any]:
        reply = await self._gateway.generate(
            "answer",
            self._answer_prompt,
            f"{_describe_request(state)}\n\n{_describe_evidence(state)}",
            AnswerDraft,
        )
        return {"draft": reply.output, **_add_cost(state, reply.cost_usd, reply.cached)}

    async def _run(self, sql: str, attempt: int, name: str) -> tuple[QueryRun, Rows]:
        try:
            result = await execute_readonly(self._settings, sql, PROGRAM_ROWS)
            rows = to_rows(result.columns, result.rows)
            # A sample keeps the model from copying numbers into its program.
            sample = f"{name}[:{SAMPLE_ROWS}] == {rows[:SAMPLE_ROWS]}\nlen({name}) == {len(rows)}"
            if result.truncated:
                sample += f"\nThe query found more than {PROGRAM_ROWS} rows. The rest is missing."
            text = format_result(result)
            return QueryRun(sql=sql, attempt=attempt, result=text, sample=sample), rows
        except psycopg.Error as error:
            # PostgreSQL gives every refused query a code. No code here means we never reached it.
            if isinstance(error, psycopg.OperationalError) and error.sqlstate is None:
                raise
            return QueryRun(sql=sql, attempt=attempt, error=str(error)), []


def _first_node(state: State) -> str:
    return "rewrite" if state.history else "plan"


def _next_node(state: State) -> str:
    if not state.todo or state.steps_taken >= MAX_STEPS:
        return "answer"
    return state.todo[0].tool


def _next_attempt(runs: Sequence[QueryRun | ProgramRun]) -> int:
    """1 for a new query or program, or one more than the failed one that we are repairing."""
    if not runs:
        return 1
    last = runs[-1]
    repairing = last.error is not None and last.attempt < MAX_ATTEMPTS
    return last.attempt + 1 if repairing else 1


def _remaining_steps(state: State, run: QueryRun | ProgramRun) -> list[Step]:
    """A failed step stays on the list, so the graph comes back to it."""
    finished = run.error is None or run.attempt == MAX_ATTEMPTS
    return state.todo[1:] if finished else state.todo


def _describe_request(state: State) -> str:
    return f"User: {USERS[state.role]}\nQuestion: {state.question}"


def _describe_evidence(state: State, for_program: bool = False) -> str:
    parts = [format_passages(state.passages)] if state.passages else []
    for run in state.queries:
        outcome = f"The query failed: {run.error}" if run.error else run.result
        if for_program and run.sample:
            outcome = run.sample
        parts.append(f"Query:\n{run.sql}\n\nQuery result:\n{outcome}")
    for program in state.programs:
        outcome = f"The program failed: {program.error}" if program.error else program.output
        parts.append(f"Python program:\n{program.code}\n\nProgram output:\n{outcome}")
    return "\n\n".join(parts) or "No evidence yet."


def _add_cost(state: State, cost_usd: float, cached: bool = False) -> dict[str, Any]:
    return {
        "cost_usd": state.cost_usd + cost_usd,
        "cached_calls": state.cached_calls + cached,
    }
