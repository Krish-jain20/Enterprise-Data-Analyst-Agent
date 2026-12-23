"""Tests for the part of the checker that is plain code."""

import pytest

from app.agents.checker import find_problem
from app.agents.models import Claim

EVIDENCE = {
    "Q1": "Query result:\nmonth | refunds\n2018-03-01 | 1295\n2018-02-01 | 247",
    "Q2": "rate\n0.06733333",
    "D1": "Items delivered before 1 March 2018 keep the 7-day window.",
    "D2": "seller 4a3ca9315b744ce9f8e9374361493884",
}


@pytest.mark.parametrize(
    ("text", "proof", "problem"),
    [
        ("Refunds rose from 247 to 1,295 in March 2018.", ["Q1"], None),
        ("Refunds rose to 1,296.", ["Q1"], "The number 1,296 is not in its proof."),
        # The number is real, but the claim points to the wrong evidence.
        ("Refunds rose to 1,295.", ["D1"], "The number 1,295 is not in its proof."),
        ("The rate was 6.7%.", ["Q2"], None),
        ("The rate was 0.0673.", ["Q2"], None),
        ("The rate was 6.8%.", ["Q2"], "The number 6.8 is not in its proof."),
        ("The old window was 7 days.", ["D1"], None),
        # The question names the number, so the answer may repeat it.
        ("These are the top 5.", ["Q2"], None),
        # Digits inside an id are not numbers.
        ("The seller is 4a3ca9315b744ce9f8e9374361493884.", ["D2"], None),
        ("There are 9374361 sellers.", ["D2"], "The number 9374361 is not in its proof."),
        ("It was the weather.", [], "It has no proof."),
        ("It was the weather.", ["D9"], "There is no evidence with the label D9."),
    ],
)
def test_numbers_must_be_in_the_proof(text: str, proof: list[str], problem: str | None) -> None:
    assert find_problem(Claim(text=text, proof=proof), EVIDENCE, "What are the top 5?") == problem
