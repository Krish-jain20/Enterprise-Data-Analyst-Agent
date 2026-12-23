"""Turns graded answers into the scores we report. Every score keeps its counts."""

import math
from collections.abc import Iterable
from typing import Self

from pydantic import BaseModel

from app.agents.models import Answer, Behaviour
from evals.runners.cases import Case
from evals.runners.grade import Grade


class CaseResult(BaseModel):
    case: Case
    # None when the system crashed or timed out. The error says why, and the case fails.
    answer: Answer | None
    error: str | None
    grade: Grade
    seconds: float


class Score(BaseModel):
    """For example 41 out of 50. `rate` is None when there was nothing to count."""

    count: int
    total: int
    rate: float | None

    @classmethod
    def of(cls, count: int, total: int) -> Self:
        return cls(count=count, total=total, rate=round(count / total, 4) if total else None)


class Verdicts(BaseModel):
    passed: int
    failed: int
    not_graded_yet: int


class Metrics(BaseModel):
    verdicts: Verdicts
    # Passed out of the cases that got a verdict, with a 95% Wilson interval.
    correct: Score
    correct_95_interval: tuple[float, float] | None
    verdicts_by_type: dict[str, Verdicts]
    behaviour: Score
    facts: Score
    documents: Score
    sql_execution: Score
    abstention_precision: Score
    abstention_recall: Score
    clarification_precision: Score
    clarification_recall: Score
    errors: Score
    # Queries that failed at first and worked after a repair. None in files from before the planner.
    queries_repaired: Score | None = None
    # Questions with an answer where the system asked or refused.
    wrongly_not_answered: Score | None = None
    # Claims the checker accepted, out of all it saw. The checker is partly a model, and
    # it is not compared with human grades yet (milestone 9).
    claims_accepted: Score | None = None
    # None when the cache answered some calls, because then the timing means nothing.
    seconds_p50: float | None
    seconds_p95: float | None
    cached_calls: int
    # At list price. The free tier charges nothing.
    total_cost_usd: float


def compute_metrics(results: list[CaseResult]) -> Metrics:
    verdicts = _verdicts(results)
    graded = verdicts.passed + verdicts.failed
    seconds = sorted(result.seconds for result in results)
    cached_calls = sum(r.answer.cached_calls for r in results if r.answer)
    types = dict.fromkeys(result.case.type for result in results)
    return Metrics(
        verdicts=verdicts,
        correct=Score.of(verdicts.passed, graded),
        correct_95_interval=wilson_interval(verdicts.passed, graded),
        verdicts_by_type={t: _verdicts([r for r in results if r.case.type == t]) for t in types},
        behaviour=_share(r.grade.behaviour for r in results),
        facts=_share(r.grade.facts for r in results),
        documents=_share(r.grade.documents for r in results),
        sql_execution=_share(r.grade.sql for r in results),
        abstention_precision=_precision(results, "abstain"),
        abstention_recall=_recall(results, "abstain"),
        clarification_precision=_precision(results, "ask"),
        clarification_recall=_recall(results, "ask"),
        errors=_share(r.error is not None for r in results),
        queries_repaired=_queries_repaired(results),
        wrongly_not_answered=_share(
            r.answer is not None and r.answer.behaviour != "answer"
            for r in results
            if r.case.expected_behaviour == "answer"
        ),
        claims_accepted=_claims_accepted(results),
        seconds_p50=None if cached_calls else _percentile(seconds, 50),
        seconds_p95=None if cached_calls else _percentile(seconds, 95),
        cached_calls=cached_calls,
        total_cost_usd=sum(r.answer.cost_usd for r in results if r.answer),
    )


def wilson_interval(count: int, total: int) -> tuple[float, float] | None:
    """The range that likely holds the true rate. It stays sensible for small samples."""
    if total == 0:
        return None
    z = 1.96
    rate = count / total
    centre = rate + z**2 / (2 * total)
    margin = z * math.sqrt(rate * (1 - rate) / total + z**2 / (4 * total**2))
    scale = 1 + z**2 / total
    return round((centre - margin) / scale, 4), round((centre + margin) / scale, 4)


def _verdicts(results: list[CaseResult]) -> Verdicts:
    verdicts = [result.grade.verdict for result in results]
    return Verdicts(
        passed=verdicts.count("pass"),
        failed=verdicts.count("fail"),
        not_graded_yet=verdicts.count("not_graded_yet"),
    )


def _share(checks: Iterable[bool | None]) -> Score:
    """How many checks passed, leaving out the ones that do not apply."""
    applicable = [check for check in checks if check is not None]
    return Score.of(sum(applicable), len(applicable))


def _precision(results: list[CaseResult], behaviour: Behaviour) -> Score:
    """When the system did this, how often was it right to?"""
    did = [r for r in results if r.answer and r.answer.behaviour == behaviour]
    return _share(r.case.expected_behaviour == behaviour for r in did)


def _recall(results: list[CaseResult], behaviour: Behaviour) -> Score:
    """When the system should have done this, how often did it?"""
    should = [r for r in results if r.case.expected_behaviour == behaviour]
    return _share(r.answer is not None and r.answer.behaviour == behaviour for r in should)


def _percentile(ordered: list[float], percent: int) -> float:
    return ordered[math.ceil(len(ordered) * percent / 100) - 1]


def _queries_repaired(results: list[CaseResult]) -> Score:
    runs = [run for result in results if result.answer for run in result.answer.queries]
    broken = sum(run.attempt == 1 and run.error is not None for run in runs)
    repaired = sum(run.attempt > 1 and run.error is None for run in runs)
    return Score.of(repaired, broken)


def _claims_accepted(results: list[CaseResult]) -> Score:
    answers = [result.answer for result in results if result.answer]
    accepted = sum(len(answer.claims) for answer in answers)
    return Score.of(accepted, accepted + sum(len(answer.rejected_claims) for answer in answers))
