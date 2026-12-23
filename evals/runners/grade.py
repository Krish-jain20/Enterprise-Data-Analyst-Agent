"""Grades one answer with code. Nothing here calls an LLM."""

import re
from collections.abc import Sequence
from typing import Any, Literal

import psycopg
from pydantic import BaseModel

from app.agents.models import Answer, DocumentPage
from evals.runners.cases import Case, Value

SQL_TIMEOUT = "10s"
MAX_ROWS = 1000

Verdict = Literal["pass", "fail", "not_graded_yet"]


class Grade(BaseModel):
    """None means the check does not apply to this question."""

    behaviour: bool
    facts: bool | None
    documents: bool | None
    # Reported on its own and not part of the verdict: a correct answer can come from
    # a query whose result has a different shape from ours.
    sql: bool | None
    verdict: Verdict


def grade(case: Case, answer: Answer, connection: psycopg.Connection) -> Grade:
    behaviour = answer.behaviour == case.expected_behaviour
    facts = documents = sql = None
    if case.expected_behaviour == "answer":
        if case.expected_facts:
            facts = all(has_fact(answer.text, fact) for fact in case.expected_facts)
        if case.documents:
            documents = all(is_cited(answer, document) for document in case.documents)
        # Several questions need several queries, so comparing one of them says nothing.
        if case.expected_rows is not None and case.type != "multi_part":
            sql = answer.sql is not None and _gives_rows(connection, answer.sql, case.expected_rows)

    verdict: Verdict
    if not behaviour or facts is False or documents is False:
        verdict = "fail"
    elif case.needs_judge:
        verdict = "not_graded_yet"
    else:
        verdict = "pass"
    return Grade(behaviour=behaviour, facts=facts, documents=documents, sql=sql, verdict=verdict)


def is_cited(answer: Answer, document: DocumentPage | list[DocumentPage]) -> bool:
    options = document if isinstance(document, list) else [document]
    return any(option in answer.citations for option in options)


def has_fact(text: str, fact: int | float | list[str]) -> bool:
    if isinstance(fact, list):
        words = f" {_plain_words(text)} "
        return any(f" {_plain_words(option)} " in words for option in fact)

    numbers = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]
    if isinstance(fact, int):
        return fact in numbers
    # A rate may be written as 0.067 or as 6.7%.
    numbers += [100 * n for n in numbers if n < 1]
    # Accept extra decimals, or rounding that changes the value by at most 0.5%.
    return any(_rounds_to(n, fact) or abs(n - fact) <= 0.005 * abs(fact) for n in numbers)


def _plain_words(text: str) -> str:
    """Make "Bed, bath and table" and "bed_bath_table" look the same."""
    words = re.sub(r"[^a-z0-9]+", " ", text.lower()).split()
    return " ".join(word for word in words if word != "and")


def _rounds_to(number: float, expected: float) -> bool:
    """True if number equals expected, at the precision expected is written with."""
    decimals = len(str(expected).partition(".")[2]) if isinstance(expected, float) else 0
    return abs(number - expected) <= 0.5 * 10.0**-decimals + 1e-9


def run_query(connection: psycopg.Connection, query: str) -> list[tuple[Any, ...]]:
    """Run one query that cannot change anything, and stop it if it is slow."""
    with connection.transaction(force_rollback=True), connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute(f"SET LOCAL statement_timeout = '{SQL_TIMEOUT}'")
        # prepare=True makes PostgreSQL refuse text that holds more than one statement.
        cursor.execute(query.encode(), prepare=True)
        return cursor.fetchmany(MAX_ROWS)


def _gives_rows(connection: psycopg.Connection, query: str, expected: list[list[Value]]) -> bool:
    try:
        rows = run_query(connection, query)
    except psycopg.Error:
        return False
    return rows_match(rows, expected)


def rows_match(rows: Sequence[Sequence[Any]], expected: list[list[Value]]) -> bool:
    """Same rows in any order. Extra columns and a different column order are fine."""
    if len(rows) != len(expected):
        return False
    unused = list(rows)
    for expected_row in expected:
        match = next((row for row in unused if _contains(row, expected_row)), None)
        if match is None:
            return False
        unused.remove(match)
    return True


def _contains(row: Sequence[Any], expected_row: list[Value]) -> bool:
    unused = list(row)
    for expected in expected_row:
        for index, value in enumerate(unused):
            if _same_value(value, expected):
                del unused[index]
                break
        else:
            return False
    return True


def _same_value(value: Any, expected: Value) -> bool:
    if isinstance(expected, int | float):
        try:
            return _rounds_to(float(value), expected)
        except (TypeError, ValueError):
            return False
    return value is None if expected is None else str(value) == expected
