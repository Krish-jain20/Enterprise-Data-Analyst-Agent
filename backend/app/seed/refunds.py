"""Creates the synthetic refunds and checks that every planted cause is visible in them."""

import math
import random
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from psycopg import Connection

from app.seed.causes import Cause, RefundRules

SHARE_WITH_MAIN_REASON = 0.8
COMPARISON_DAYS = 90
# About 1 chance in 700 that random variation alone looks this large.
MIN_Z_SCORE = 3.0


@dataclass(frozen=True)
class DeliveredItem:
    order_id: str
    order_item_id: int
    price: Decimal
    freight: Decimal
    delivered_at: datetime
    category: str | None
    state: str


@dataclass(frozen=True)
class Refund:
    item: DeliveredItem
    requested_at: datetime
    reason: str
    amount: Decimal


@dataclass(frozen=True)
class CauseCheck:
    """Refunded items out of delivered items, before and during a planted cause."""

    cause: Cause
    refunds_before: int
    items_before: int
    refunds_during: int
    items_during: int
    visible: bool


def read_delivered_items(connection: Connection) -> list[DeliveredItem]:
    # COLLATE "C" keeps the same order on every computer, so the random draws match too.
    rows = connection.execute("""
        SELECT i.order_id, i.order_item_id, i.price, i.freight_value,
               o.order_delivered_customer_date, t.product_category_name_english,
               c.customer_state
        FROM order_items i
        JOIN orders o USING (order_id)
        JOIN customers c USING (customer_id)
        JOIN products p USING (product_id)
        LEFT JOIN category_translation t USING (product_category_name)
        WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
        ORDER BY i.order_id COLLATE "C", i.order_item_id
    """)
    return [DeliveredItem(*row) for row in rows]


def generate_refunds(items: Iterable[DeliveredItem], rules: RefundRules) -> list[Refund]:
    rng = random.Random(rules.random_seed)  # noqa: S311 (repeatable on purpose, not for security)
    refunds = []
    for item in items:
        delivered = item.delivered_at.date()
        rate, main_reason = rules.normal_refund_rate, None
        for cause in rules.causes:
            if cause.affects(item.category, item.state, delivered):
                rate, main_reason = cause.refund_rate, cause.main_reason

        if rng.random() >= rate:
            continue

        if main_reason and rng.random() < SHARE_WITH_MAIN_REASON:
            reason = main_reason
        else:
            reason = rng.choices(
                list(rules.normal_reasons), weights=list(rules.normal_reasons.values())
            )[0]
        wait = timedelta(seconds=rng.randrange(rules.window_days(delivered) * 24 * 60 * 60))
        # The refund policy keeps the freight when the customer changed their mind.
        amount = item.price if reason == "changed_mind" else item.price + item.freight
        refunds.append(Refund(item, item.delivered_at + wait, reason, amount))
    return refunds


def save_refunds(connection: Connection, refunds: list[Refund]) -> None:
    columns = "refund_id, order_id, order_item_id, requested_at, reason, refund_amount"
    with (
        connection.cursor() as cursor,
        cursor.copy(f"COPY refunds ({columns}) FROM STDIN") as stream,
    ):
        for number, refund in enumerate(refunds, start=1):
            stream.write_row(
                (
                    number,
                    refund.item.order_id,
                    refund.item.order_item_id,
                    refund.requested_at,
                    refund.reason,
                    refund.amount,
                )
            )


def check_causes(
    items: list[DeliveredItem], refunds: list[Refund], rules: RefundRules
) -> list[CauseCheck]:
    refunded = {(refund.item.order_id, refund.item.order_item_id) for refund in refunds}
    return [_check_cause(cause, items, refunded) for cause in rules.causes]


def _check_cause(
    cause: Cause, items: list[DeliveredItem], refunded: set[tuple[str, int]]
) -> CauseCheck:
    """Compare the affected items with the same kind of items in the 90 days before."""
    earlier = cause.model_copy(
        update={
            "delivered_from": cause.delivered_from - timedelta(days=COMPARISON_DAYS),
            "delivered_to": cause.delivered_from - timedelta(days=1),
        }
    )

    def count(period: Cause) -> tuple[int, int]:
        affected = [i for i in items if period.affects(i.category, i.state, i.delivered_at.date())]
        return sum((i.order_id, i.order_item_id) in refunded for i in affected), len(affected)

    refunds_before, items_before = count(earlier)
    refunds_during, items_during = count(cause)

    # Two-proportion z-test: is the change bigger than chance would explain?
    z = 0.0
    if items_before and items_during:
        pooled = (refunds_before + refunds_during) / (items_before + items_during)
        error = math.sqrt(pooled * (1 - pooled) * (1 / items_before + 1 / items_during))
        if error:
            z = (refunds_during / items_during - refunds_before / items_before) / error

    visible = z >= MIN_Z_SCORE if cause.effect == "rise" else z <= -MIN_Z_SCORE
    return CauseCheck(cause, refunds_before, items_before, refunds_during, items_during, visible)
