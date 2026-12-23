"""The shapes that go into and come out of the agents."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Behaviour = Literal["answer", "ask", "abstain"]
Role = Literal["admin", "analyst_north", "analyst_south"]


class DocumentPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    page: int


class Turn(BaseModel):
    """An earlier question in the same chat, and our answer to it."""

    question: str
    answer: str


class QueryRun(BaseModel):
    """One query that a model wrote. It has either a result or an error."""

    sql: str
    # 1 for the first try, 2 and 3 for repairs of the same query.
    attempt: int
    # The first rows, as text.
    result: str | None = None
    # What the model sees when it writes a Python program: a few rows and the total number.
    sample: str | None = None
    error: str | None = None


class ProgramRun(BaseModel):
    """One Python program that a model wrote. It has either an output or an error."""

    code: str
    attempt: int
    output: str | None = None
    error: str | None = None


class Claim(BaseModel):
    """One sentence of an answer, with the labels of the evidence that proves it."""

    text: str
    proof: list[str]


class RejectedClaim(BaseModel):
    text: str
    problem: str


class Answer(BaseModel):
    behaviour: Behaviour
    text: str
    sql: str | None = None
    # Every query the planner ran, with the failed ones. The baseline leaves this empty.
    queries: list[QueryRun] = []
    programs: list[ProgramRun] = []
    # The full question we answered, if the user's own words needed the chat to make sense.
    rewritten_question: str | None = None
    # The sentences of the answer. The checker accepted all of them.
    claims: list[Claim] = []
    # Sentences the checker refused, also when a second try repaired them.
    rejected_claims: list[RejectedClaim] = []
    citations: list[DocumentPage] = []
    # The pages that search returned, whether or not the answer used them.
    retrieved: list[DocumentPage] = []
    # What the model calls cost at list price. The free tier charges nothing.
    cost_usd: float
    # Model calls answered from the cache. If this is not 0, the timing means nothing.
    cached_calls: int = 0
