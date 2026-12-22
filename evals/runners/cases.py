"""The shape of a test question and of an answer."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

Behaviour = Literal["answer", "ask", "abstain"]
Role = Literal["admin", "analyst_north", "analyst_south"]
Value = int | float | str | None


class DocumentPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    page: int


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    split: Literal["dev", "held_out"]
    type: Literal[
        "easy_sql",
        "hard_sql",
        "document",
        "sql_document",
        "ambiguous",
        "no_answer",
        "conflicting_documents",
    ]
    # Part of the small fast subset that `make eval-smoke` runs.
    smoke: bool
    role: Role
    question: str
    expected_behaviour: Behaviour
    expected_answer: str
    # Every fact must be in the answer. A list holds different ways to write the same fact.
    expected_facts: list[int | float | list[str]]
    # Code cannot fully grade this one, so a pass also needs the LLM judge.
    needs_judge: bool
    reference_sql: str | None
    expected_rows: list[list[Value]] | None
    documents: list[DocumentPage]


class Answer(BaseModel):
    """What the system under test returns for one question."""

    behaviour: Behaviour
    text: str
    sql: str | None = None
    citations: list[DocumentPage] = []
    cost_usd: float


# A system under test takes the question and the user's role.
System = Callable[[str, Role], Awaitable[Answer]]


def read_cases(path: Path) -> list[Case]:
    return [Case.model_validate_json(line) for line in path.read_text().splitlines()]
