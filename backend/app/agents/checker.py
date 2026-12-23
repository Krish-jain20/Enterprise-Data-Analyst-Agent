"""Checks that the evidence supports each claim.

Code checks the numbers, and a model checks the words.
"""

import re

from pydantic import BaseModel

from app.agents.context import PROMPTS
from app.agents.models import Claim
from app.gateway.gateway import Gateway

CHECK_PROMPT = PROMPTS / "check_v1.md"

# A whole number or a decimal. Digits inside a word or an id, such as "4a3ca9", do not count.
NUMBER = re.compile(r"(?<![\w.,])\d[\d,]*(?:\.\d+)?(?!\w)")


class ClaimReview(BaseModel):
    number: int
    supported: bool
    problem: str


class Review(BaseModel):
    claims: list[ClaimReview]


def find_problem(claim: Claim, evidence: dict[str, str], question: str) -> str | None:
    """The checks that code can do: the proof exists and contains every number in the claim."""
    if not claim.proof:
        return "It has no proof."
    unknown = [label for label in claim.proof if label not in evidence]
    if unknown:
        return f"There is no evidence with the label {unknown[0]}."
    # Numbers from the question are fine. The user already knows them.
    known = question + "\n" + "\n".join(evidence[label] for label in claim.proof)
    known_numbers = [_value(text) for text in NUMBER.findall(known)]
    for text in NUMBER.findall(claim.text):
        if not any(_is_same(text, number) for number in known_numbers):
            return f"The number {text} is not in its proof."
    return None


async def review_claims(
    gateway: Gateway, question: str, claims: list[Claim], evidence: dict[str, str]
) -> tuple[list[str | None], float, bool]:
    """Ask a model about each claim. Returns the problems, the cost, and whether it was cached."""
    listed = "\n\n".join(
        f"Claim {number}: {claim.text}\nProof of claim {number}:\n"
        + "\n\n".join(evidence[label] for label in claim.proof)
        for number, claim in enumerate(claims, start=1)
    )
    reply = await gateway.generate(
        "check", CHECK_PROMPT.read_text(), f"Question: {question}\n\n{listed}", Review
    )
    reviews = {review.number: review for review in reply.output.claims}
    problems: list[str | None] = []
    for number in range(1, len(claims) + 1):
        review = reviews.get(number)
        if review is None:
            problems.append("The checker did not review it.")
        else:
            problems.append(None if review.supported else review.problem or "Not supported.")
    return problems, reply.cost_usd, reply.cached


def _value(text: str) -> float:
    return float(text.replace(",", ""))


def _is_same(claimed: str, number: float) -> bool:
    """Accept rounding, and a rate written as a percentage or the other way round."""
    decimals = len(claimed.partition(".")[2])
    allowed = 0.5 * 10.0**-decimals + 1e-9
    value = _value(claimed)
    return any(abs(value - option) <= allowed for option in _forms(number))


def _forms(number: float) -> list[float]:
    # Only a number below 1 can be a rate, so 5 is never read as 500%.
    return [number, 100 * number] if number < 1 else [number]
