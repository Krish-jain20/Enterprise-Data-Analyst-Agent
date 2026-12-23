"""Tests for the scoring tool. If grading is wrong, every score we publish is wrong."""

import asyncio
import json
import os
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from app.agents.models import Answer, Claim, DocumentPage, QueryRun, RejectedClaim, Role, Turn
from app.gateway.gateway import DailyLimitError
from app.settings import Settings
from app.sql.connection import connect
from evals.runners.cases import Case, read_cases
from evals.runners.grade import grade, has_fact, rows_match, run_query
from evals.runners.metrics import Score, compute_metrics, wilson_interval
from evals.runners.run import DATASET, DATASETS, RunResult, check_references, rescore, run_cases
from tests.test_seed import pdf_text

DOCUMENTS = Path(os.environ["DATA_DIR"]) / "documents"
POLICY = DocumentPage(id="refund-policy-v2", page=1)


@pytest.fixture
def db() -> Iterator[psycopg.Connection]:
    with connect(Settings.from_env()) as connection:
        yield connection


def make_case(**changes: object) -> Case:
    case = Case(
        id="test",
        split="dev",
        type="sql_document",
        smoke=False,
        role="admin",
        question="Why?",
        expected_behaviour="answer",
        expected_answer="2 refunds, because the window is 30 days.",
        expected_facts=[2, 30],
        needs_judge=False,
        reference_sql="SELECT 2",
        expected_rows=[[2]],
        documents=[POLICY],
    )
    return case.model_copy(update=changes)


def make_answer(**changes: object) -> Answer:
    answer = Answer(
        behaviour="answer",
        text="There were 2 refunds. The window is 30 days.",
        sql="SELECT 1 + 1",
        citations=[POLICY],
        cost_usd=0.5,
    )
    return answer.model_copy(update=changes)


# The test set


def test_the_test_set_has_the_planned_mix() -> None:
    cases = read_cases(DATASET)

    assert len({case.id for case in cases}) == len({case.question + case.role for case in cases})
    assert {case.split for case in cases} == {"dev"}
    assert Counter(case.type for case in cases) == {
        "easy_sql": 8,
        "hard_sql": 10,
        "document": 8,
        "sql_document": 10,
        "ambiguous": 5,
        "no_answer": 5,
        "conflicting_documents": 4,
    }
    assert {case.type for case in cases if case.smoke} == {case.type for case in cases}


ALL_CASES = [case for path in sorted(DATASETS.glob("*.jsonl")) for case in read_cases(path)]


def test_every_expected_document_page_exists() -> None:
    for case in ALL_CASES:
        pages = [d for item in case.documents for d in (item if isinstance(item, list) else [item])]
        for document in pages:
            text = pdf_text((DOCUMENTS / f"{document.id}.pdf").read_bytes())
            assert f"(Page {document.page})" in text, case.id


def test_every_expected_answer_passes_its_own_checks(db: psycopg.Connection) -> None:
    """Catches typos: our own written answer must contain the facts we ask for."""
    for case in ALL_CASES:
        answer = Answer(
            behaviour=case.expected_behaviour,
            text=case.expected_answer,
            citations=[d[0] if isinstance(d, list) else d for d in case.documents],
            cost_usd=0,
        )
        assert grade(case, answer, db).verdict != "fail", case.id


# Grading


def test_a_correct_answer_passes(db: psycopg.Connection) -> None:
    result = grade(make_case(), make_answer(), db)

    assert result.model_dump() == {
        "behaviour": True,
        "facts": True,
        "documents": True,
        "sql": True,
        "verdict": "pass",
    }


@pytest.mark.parametrize(
    "mistake",
    [
        {"behaviour": "abstain"},
        {"text": "There were 3 refunds. The window is 30 days."},
        {"citations": []},
        {"citations": [DocumentPage(id="refund-policy-v1", page=1)]},
    ],
)
def test_a_wrong_answer_fails(db: psycopg.Connection, mistake: dict[str, object]) -> None:
    assert grade(make_case(), make_answer(**mistake), db).verdict == "fail"


def test_any_page_that_proves_the_same_thing_is_accepted(db: psycopg.Connection) -> None:
    other = DocumentPage(id="customer-faq", page=1)
    case = make_case(documents=[[POLICY, other]])

    assert grade(case, make_answer(citations=[other]), db).documents is True
    assert grade(case, make_answer(citations=[]), db).documents is False


def test_one_query_is_not_graded_for_a_multi_part_question(db: psycopg.Connection) -> None:
    assert grade(make_case(type="multi_part"), make_answer(), db).sql is None


def test_free_text_is_never_passed_by_code_alone(db: psycopg.Connection) -> None:
    case = make_case(needs_judge=True)

    assert grade(case, make_answer(), db).verdict == "not_graded_yet"
    assert grade(case, make_answer(text="No idea."), db).verdict == "fail"


@pytest.mark.parametrize(
    ("text", "fact", "found"),
    [
        ("We had 45,101 orders.", 45101, True),
        ("We had about 45,000 orders.", 45101, False),
        ("We had 145,101 orders.", 45101, False),
        ("The rate was 14.76%.", 14.8, True),
        ("The rate was 15%.", 14.8, False),
        ("The rate was 0.0673.", 6.7, True),
        ("The rate was 0.0520.", 6.7, False),
        ("The rate was 0.15.", 15, False),
        ("Revenue was R$ 981,051.", 981051.06, True),
        ("Bed, Bath & Table", ["bed bath table"], True),
        ("bed_bath_table", ["bed bath table"], True),
        ("The depot was flooded.", ["flood", "flooded"], True),
        ("There is nothing here.", ["no"], False),
    ],
)
def test_facts(text: str, fact: int | float | list[str], found: bool) -> None:
    assert has_fact(text, fact) is found


def test_rows_match_ignores_order_and_extra_columns_but_not_values() -> None:
    expected: list[list[int | float | str | None]] = [["BA", 8.7], ["PE", 8.4]]

    assert rows_match([(Decimal("8.41"), "PE", 7), (Decimal("8.70"), "BA", 9)], expected)
    assert not rows_match([("BA", 8.7)], expected)
    assert not rows_match([("BA", 8.7), ("PE", 8.6)], expected)
    assert not rows_match([("BA", 8.7), ("BA", 8.7)], expected)


@pytest.mark.parametrize(
    "query", ["CREATE TABLE hacked (id int)", "SELECT 1; SELECT 2", "SELECT nonsense", ""]
)
def test_bad_sql_fails_the_check_and_changes_nothing(db: psycopg.Connection, query: str) -> None:
    assert grade(make_case(), make_answer(sql=query), db).sql is False
    # The connection still works, and the table was not created.
    assert run_query(db, "SELECT to_regclass('hacked')") == [(None,)]


# Running and scoring


def test_changed_data_is_noticed(db: psycopg.Connection) -> None:
    good, bad = make_case(id="good"), make_case(id="bad", expected_rows=[[3]])

    assert check_references([good, bad], db) == ["bad"]


def test_a_crash_counts_as_a_failure_and_the_run_continues(db: psycopg.Connection) -> None:
    async def system(question: str, role: Role, history: list[Turn]) -> Answer:
        if question == "crash":
            raise RuntimeError
        return make_answer()

    results = asyncio.run(run_cases([make_case(question="crash"), make_case()], system, db))

    assert [(r.error, r.grade.verdict) for r in results] == [
        ("RuntimeError", "fail"),
        (None, "pass"),
    ]


def test_the_daily_limit_stops_the_run(db: psycopg.Connection) -> None:
    async def system(question: str, role: Role, history: list[Turn]) -> Answer:
        raise DailyLimitError("used up")

    with pytest.raises(DailyLimitError):
        asyncio.run(run_cases([make_case()], system, db))


def test_rescoring_uses_the_new_question_and_the_old_answer(db: psycopg.Connection) -> None:
    async def system(question: str, role: Role, history: list[Turn]) -> Answer:
        return make_answer()

    strict = make_case(expected_facts=[["thirty days"]])
    results = asyncio.run(run_cases([strict], system, db))
    old = RunResult(
        config="test",
        is_dummy=False,
        models=["model"],
        started_at=datetime.now(UTC),
        git_sha="abc",
        dataset="test",
        dataset_sha256="abc",
        metrics=compute_metrics(results),
        cases=results,
    )

    new = rescore(old, [make_case(expected_facts=[["thirty days", "30 days"]])], db)

    assert old.cases[0].grade.verdict == "fail"
    assert new[0].grade.verdict == "pass"
    assert (new[0].answer, new[0].seconds) == (results[0].answer, results[0].seconds)


def test_metrics_count_correctly(db: psycopg.Connection) -> None:
    async def system(question: str, role: Role, history: list[Turn]) -> Answer:
        return make_answer(**json.loads(question))

    abstain, ask, answer = '{"behaviour": "abstain"}', '{"behaviour": "ask"}', "{}"
    cases = [
        make_case(expected_behaviour="abstain", question=abstain),
        make_case(expected_behaviour="abstain", question=answer),
        make_case(expected_behaviour="answer", question=abstain),
        make_case(expected_behaviour="ask", question=ask, needs_judge=True),
        make_case(expected_behaviour="answer", question=answer),
    ]

    metrics = compute_metrics(asyncio.run(run_cases(cases, system, db)))

    assert metrics.verdicts.model_dump() == {"passed": 2, "failed": 2, "not_graded_yet": 1}
    assert (metrics.correct.count, metrics.correct.total, metrics.correct.rate) == (2, 4, 0.5)
    assert (metrics.abstention_precision.count, metrics.abstention_precision.total) == (1, 2)
    assert (metrics.abstention_recall.count, metrics.abstention_recall.total) == (1, 2)
    assert (metrics.clarification_precision.count, metrics.clarification_recall.count) == (1, 1)
    assert (metrics.sql_execution.count, metrics.sql_execution.total) == (2, 2)
    assert metrics.total_cost_usd == 2.5
    assert metrics.seconds_p50 is not None


def test_refusals_and_rejected_claims_are_counted(db: psycopg.Connection) -> None:
    claim = Claim(text="2 refunds.", proof=["Q1"])
    rejected = RejectedClaim(text="It was the weather.", problem="It has no proof.")

    async def system(question: str, role: Role, history: list[Turn]) -> Answer:
        if question == "refuse":
            return make_answer(behaviour="abstain")
        return make_answer(claims=[claim, claim], rejected_claims=[rejected])

    cases = [
        make_case(),
        make_case(question="refuse"),
        make_case(question="refuse", expected_behaviour="abstain"),
    ]
    metrics = compute_metrics(asyncio.run(run_cases(cases, system, db)))

    assert metrics.wrongly_not_answered == Score.of(1, 2)
    assert metrics.claims_accepted == Score.of(2, 3)


def test_repaired_queries_are_counted(db: psycopg.Connection) -> None:
    broken = QueryRun(sql="SELECT x", attempt=1, error="no column x")
    still_broken = QueryRun(sql="SELECT y", attempt=2, error="no column y")
    repaired = QueryRun(sql="SELECT 1", attempt=2, result="1")
    fine = QueryRun(sql="SELECT 1", attempt=1, result="1")

    async def system(question: str, role: Role, history: list[Turn]) -> Answer:
        return make_answer(queries=[broken, repaired, fine, broken, still_broken])

    metrics = compute_metrics(asyncio.run(run_cases([make_case()], system, db)))

    assert metrics.queries_repaired is not None
    assert (metrics.queries_repaired.count, metrics.queries_repaired.total) == (1, 2)


def test_cached_runs_do_not_report_timing(db: psycopg.Connection) -> None:
    async def system(question: str, role: Role, history: list[Turn]) -> Answer:
        return make_answer(cached_calls=1)

    metrics = compute_metrics(asyncio.run(run_cases([make_case()], system, db)))

    assert (metrics.cached_calls, metrics.seconds_p50, metrics.seconds_p95) == (1, None, None)


def test_wilson_interval_matches_a_published_example() -> None:
    # Newcombe (1998), 81 of 263: 0.2553 to 0.3662.
    assert wilson_interval(81, 263) == (0.2553, 0.3662)
    assert wilson_interval(0, 0) is None
