"""Writes DATA_REPORT.md: what was loaded, its quirks, and proof of the planted causes."""

from pathlib import Path

from psycopg import Connection

from app.seed.documents import Document
from app.seed.load import FILES
from app.seed.refunds import COMPARISON_DAYS, MIN_Z_SCORE, CauseCheck

# Each query returns one number.
QUIRKS = {
    "Orders with no items": """
        SELECT count(*) FROM orders o
        WHERE NOT EXISTS (SELECT 1 FROM order_items i WHERE i.order_id = o.order_id)""",
    "Orders marked delivered with no delivery date": """
        SELECT count(*) FROM orders
        WHERE order_status = 'delivered' AND order_delivered_customer_date IS NULL""",
    "Review rows that repeat an earlier review ID": """
        SELECT count(*) - count(DISTINCT review_id) FROM order_reviews""",
    "Products with no category": """
        SELECT count(*) FROM products WHERE product_category_name IS NULL""",
    "Categories with no English name": """
        SELECT count(DISTINCT product_category_name) FROM products
        LEFT JOIN category_translation t USING (product_category_name)
        WHERE product_category_name IS NOT NULL AND t.product_category_name_english IS NULL""",
    "Orders before January 2017 (patchy months)": """
        SELECT count(*) FROM orders WHERE order_purchase_timestamp < '2017-01-01'""",
    "Orders after August 2018 (patchy months)": """
        SELECT count(*) FROM orders WHERE order_purchase_timestamp >= '2018-09-01'""",
}


def write_report(
    connection: Connection,
    path: Path,
    olist_counts: dict[str, int],
    checks: list[CauseCheck],
    documents: list[Document],
) -> None:
    loaded = [[FILES[table], table, f"{count:,}"] for table, count in olist_counts.items()]
    quirks = [
        [name, f"{connection.execute(query).fetchall()[0][0]:,}"] for name, query in QUIRKS.items()
    ]
    regions = connection.execute("""
        SELECT s.region, count(*)::text FROM orders
        JOIN customers c USING (customer_id) JOIN states s ON s.state = c.customer_state
        GROUP BY s.region ORDER BY s.region""").fetchall()
    months = connection.execute("""
        SELECT to_char(requested_at, 'YYYY-MM'), count(*)::text, sum(refund_amount)::text
        FROM refunds GROUP BY 1 ORDER BY 1""").fetchall()
    causes = [
        [
            check.cause.id,
            check.cause.effect,
            _rate(check.refunds_before, check.items_before),
            _rate(check.refunds_during, check.items_during),
            check.cause.explained_by or "nothing (planted)",
        ]
        for check in checks
    ]

    path.write_text(f"""# Data report

`make seed` writes this file. Do not edit it by hand.

## Olist data (real, anonymised)

Every row in each file was loaded.

{_table(["File", "Table", "Rows"], loaded)}

Source: [Olist on Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).

## Orders by customer region

{_table(["Region", "Orders"], regions)}

North is Brazil's North, Northeast and Central-West. South is the Southeast and South.

## Quirks in the Olist data

These rows are kept as they are.

{_table(["Quirk", "Count"], quirks)}

## Refunds (SYNTHETIC)

Olist has no refunds. These were generated with a fixed random seed.

{_table(["Requested in", "Refunds", "Amount (BRL)"], months)}

## Planted changes (SYNTHETIC)

Refunded items out of delivered items: the {COMPARISON_DAYS} days before each change, then
during it. Seeding fails unless each change is bigger than chance would explain
(two-proportion z-score of at least {MIN_Z_SCORE:g} in the expected direction).

{_table(["Change", "Effect", "Before", "During", "Explained by"], causes)}

## Documents (SYNTHETIC)

{len(documents)} PDFs, of which {sum(d.info.superseded_on is not None for d in documents)} \
are outdated versions. Details are in `data/documents/index.json`.
""")


def _rate(refunds: int, items: int) -> str:
    return f"{refunds}/{items} ({refunds / items:.1%})" if items else "no items"


def _table(header: list[str], rows: list[list[str]] | list[tuple[str, ...]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)
