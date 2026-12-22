"""Loads the 9 Olist CSV files into PostgreSQL."""

import csv
from pathlib import Path

from psycopg import Connection, sql

SCHEMA = Path(__file__).with_name("schema.sql")

# Parents come before the tables that point to them.
FILES = {
    "category_translation": "product_category_name_translation.csv",
    "customers": "olist_customers_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "products": "olist_products_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
}


class SeedError(Exception):
    """Seeding stopped, with a message the user can act on."""


def create_tables(connection: Connection) -> None:
    connection.execute(SCHEMA.read_bytes())


def load_olist(connection: Connection, raw_dir: Path) -> dict[str, int]:
    """Load every file and return the number of rows in each table."""
    missing = [name for name in FILES.values() if not (raw_dir / name).is_file()]
    if missing:
        raise SeedError(
            f"Missing from data/raw/: {', '.join(missing)}.\n"
            "Download https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce "
            "and unzip the CSV files into data/raw/."
        )
    return {table: _load_file(connection, table, raw_dir / name) for table, name in FILES.items()}


def _load_file(connection: Connection, table: str, path: Path) -> int:
    # utf-8-sig drops the invisible marker that one of the files starts with.
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file)
        # Olist misspells "length" in two column names.
        header = [name.replace("lenght", "length") for name in next(rows)]
        rows_in_file = sum(1 for _ in rows)

        columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name::text FROM information_schema.columns"
                " WHERE table_schema = current_schema() AND table_name = %s"
                " ORDER BY ordinal_position",
                [table],
            )
        ]
        if header != columns:
            raise SeedError(f"{path.name} has columns {header}, expected {columns}.")

        file.seek(0)
        # FORCE_NULL turns quoted empty values into NULL as well.
        copy = sql.SQL("COPY {} FROM STDIN (FORMAT csv, HEADER, FORCE_NULL *)")
        with connection.cursor() as cursor:
            with cursor.copy(copy.format(sql.Identifier(table))) as stream:
                while chunk := file.read(1 << 20):
                    stream.write(chunk)
            rows_loaded = cursor.rowcount

    if rows_loaded != rows_in_file:
        raise SeedError(f"{path.name} has {rows_in_file} rows, but {rows_loaded} were loaded.")
    return rows_loaded
