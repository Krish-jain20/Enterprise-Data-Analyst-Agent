"""The shape of a test question."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.agents.models import Answer, Behaviour, DocumentPage, Role

Value = int | float | str | None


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
    # Every document must be cited. A list holds pages that prove the same thing.
    documents: list[DocumentPage | list[DocumentPage]]


# A system under test takes the question and the user's role.
System = Callable[[str, Role], Awaitable[Answer]]


def read_cases(path: Path) -> list[Case]:
    return [Case.model_validate_json(line) for line in path.read_text().splitlines()]
