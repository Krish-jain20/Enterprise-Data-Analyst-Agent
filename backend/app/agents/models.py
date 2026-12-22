"""The shapes that go into and come out of the agents."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Behaviour = Literal["answer", "ask", "abstain"]
Role = Literal["admin", "analyst_north", "analyst_south"]


class DocumentPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    page: int


class Answer(BaseModel):
    behaviour: Behaviour
    text: str
    sql: str | None = None
    citations: list[DocumentPage] = []
    # The pages that search returned, whether or not the answer used them.
    retrieved: list[DocumentPage] = []
    # What the model calls cost at list price. The free tier charges nothing.
    cost_usd: float
    # Model calls answered from the cache. If this is not 0, the timing means nothing.
    cached_calls: int = 0
