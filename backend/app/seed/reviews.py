"""Writes the synthetic monthly business reviews. Their numbers come from the database."""

from calendar import month_name
from datetime import date
from typing import Any, LiteralString

from psycopg import Connection

from app.seed.causes import Cause
from app.seed.documents import Document, DocumentInfo

FIRST_MONTH = date(2017, 5, 1)
LAST_MONTH = date(2018, 8, 1)


def _next_month(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)


def _name(month: date) -> str:
    return f"{month_name[month.month]} {month.year}"


def write_reviews(
    connection: Connection, causes: list[Cause], documents: list[Document]
) -> list[Document]:
    titles = {d.info.id: f"{d.info.title}, version {d.info.version}" for d in documents}
    reviews = []
    month = FIRST_MONTH
    while month <= LAST_MONTH:
        reviews.append(_write_review(connection, month, causes, titles))
        month = _next_month(month)
    return reviews


def _write_review(
    connection: Connection, month: date, causes: list[Cause], titles: dict[str, str]
) -> Document:
    end = _next_month(month)
    orders, revenue = _fetch_one(
        connection,
        """
        SELECT count(DISTINCT o.order_id),
               sum(i.price) FILTER (WHERE o.order_status NOT IN ('canceled', 'unavailable'))
        FROM orders o LEFT JOIN order_items i USING (order_id)
        WHERE o.order_purchase_timestamp >= %s AND o.order_purchase_timestamp < %s
        """,
        [month, end],
    )
    refunds, refund_amount = _fetch_one(
        connection,
        "SELECT count(*), coalesce(sum(refund_amount), 0) FROM refunds"
        " WHERE requested_at >= %s AND requested_at < %s",
        [month, end],
    )
    regions = connection.execute(
        """
        SELECT s.region, count(*) FROM refunds
        JOIN orders USING (order_id) JOIN customers c USING (customer_id)
        JOIN states s ON s.state = c.customer_state
        WHERE requested_at >= %s AND requested_at < %s
        GROUP BY s.region ORDER BY s.region
        """,
        [month, end],
    ).fetchall()

    notes = [
        _describe_change(connection, cause, month, titles)
        for cause in causes
        if cause.delivered_from.replace(day=1) == month
    ]
    region_rows = "\n".join(f"| {region.title()} | {count:,} |" for region, count in regions)
    body = f"""
## 1. Main numbers

| Metric | {_name(month)} |
|---|---|
| Orders | {orders:,} |
| Revenue (BRL) | {revenue or 0:,.2f} |
| Refund requests | {refunds:,} |
| Refund amount (BRL) | {refund_amount:,.2f} |

Definitions are in the Metric Glossary, version 2.

<!-- page -->

## 2. Refund requests by customer region

| Region | Refund requests |
|---|---|
{region_rows}

## 3. Notes

{" ".join(notes) or "No unusual change in refunds was reported this month."}
"""
    info = DocumentInfo(
        id=f"monthly-review-{month:%Y-%m}",
        title=f"Monthly Business Review: {_name(month)}",
        type="monthly_review",
        version=1,
        effective_from=end,
        superseded_on=None,
        region="all",
    )
    return Document(info=info, body=body)


def _describe_change(
    connection: Connection, cause: Cause, month: date, titles: dict[str, str]
) -> str:
    before = _count_refunds(connection, cause, date.fromordinal(month.toordinal() - 1))
    now = _count_refunds(connection, cause, month)
    if cause.categories:
        subject = "category " + " and ".join(name.replace("_", " ") for name in cause.categories)
    elif cause.states:
        rows = connection.execute(
            "SELECT name FROM states WHERE state = ANY(%s) ORDER BY name", [cause.states]
        )
        subject = f"customers in {' and '.join(name for (name,) in rows)}"
    else:
        subject = "all items"
    change = "rose" if now > before else "fell" if now < before else "stayed the same"
    explanation = (
        f"See: {titles[cause.explained_by]}."
        if cause.explained_by
        else "The team has not identified a cause."
    )
    return (
        f"Refund requests for {subject} {change}, from {before:,} last month"
        f" to {now:,} this month. {explanation}"
    )


def _count_refunds(connection: Connection, cause: Cause, day: date) -> int:
    start = day.replace(day=1)
    count: int = _fetch_one(
        connection,
        """
        SELECT count(*) FROM refunds r
        JOIN order_items i USING (order_id, order_item_id)
        JOIN products p USING (product_id)
        LEFT JOIN category_translation t USING (product_category_name)
        JOIN orders o USING (order_id)
        JOIN customers c USING (customer_id)
        WHERE r.requested_at >= %(start)s AND r.requested_at < %(end)s
          AND (%(categories)s::text[] = '{}'
               OR t.product_category_name_english = ANY(%(categories)s))
          AND (%(states)s::text[] = '{}' OR c.customer_state = ANY(%(states)s))
        """,
        {
            "start": start,
            "end": _next_month(start),
            "categories": cause.categories,
            "states": cause.states,
        },
    )[0]
    return count


def _fetch_one(
    connection: Connection, query: LiteralString, values: list[Any] | dict[str, Any]
) -> tuple[Any, ...]:
    row = connection.execute(query, values).fetchone()
    assert row is not None  # noqa: S101 (every query here returns exactly one row)
    return row
