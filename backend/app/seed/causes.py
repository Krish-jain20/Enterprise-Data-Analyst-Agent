"""Reads planted_causes.yaml: the changes we deliberately put in the synthetic refunds."""

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict


class Cause(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    description: str
    # Which delivered items it affects. An empty list means all of them.
    categories: list[str] = []
    states: list[str] = []
    # Delivery dates, both included.
    delivered_from: date
    delivered_to: date
    effect: Literal["rise", "fall"]
    refund_rate: float
    # Most refunds caused by this give this reason. None keeps the usual mix.
    main_reason: str | None = None
    # The document with the explanation, or None when nothing explains it.
    explained_by: str | None

    def affects(self, category: str | None, state: str, delivered: date) -> bool:
        return (
            (not self.categories or category in self.categories)
            and (not self.states or state in self.states)
            and self.delivered_from <= delivered <= self.delivered_to
        )


class RefundRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    random_seed: int
    normal_refund_rate: float
    normal_reasons: dict[str, float]
    refund_window_days: int
    new_refund_window_days: int
    new_refund_window_from: date
    causes: list[Cause]

    def window_days(self, delivered: date) -> int:
        if delivered >= self.new_refund_window_from:
            return self.new_refund_window_days
        return self.refund_window_days


def read_rules(path: Path) -> RefundRules:
    return RefundRules.model_validate(yaml.safe_load(path.read_text()))
