"""Seeds everything in one transaction. Run with: python -m app.seed.run"""

import os
import sys
from pathlib import Path

import psycopg

from app.seed.causes import read_rules
from app.seed.documents import read_documents, save_documents
from app.seed.load import SeedError, create_tables, load_olist
from app.seed.refunds import (
    CauseCheck,
    check_causes,
    generate_refunds,
    read_delivered_items,
    save_refunds,
)
from app.seed.report import write_report
from app.seed.reviews import write_reviews
from app.settings import Settings


def connect(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        dbname=settings.postgres_db,
        connect_timeout=10,
    )


def seed(settings: Settings, data_dir: Path) -> list[CauseCheck]:
    """If any step fails, the database keeps the data it had before."""
    rules = read_rules(data_dir / "seed" / "planted_causes.yaml")
    documents = read_documents(data_dir / "seed" / "documents")

    with connect(settings) as connection:
        print("Loading the Olist files...")
        create_tables(connection)
        olist_counts = load_olist(connection, data_dir / "raw")

        print("Creating synthetic refunds...")
        items = read_delivered_items(connection)
        refunds = generate_refunds(items, rules)
        save_refunds(connection, refunds)
        checks = check_causes(items, refunds, rules)
        hidden = [check.cause.id for check in checks if not check.visible]
        if hidden:
            raise SeedError(f"These planted causes do not show in the data: {', '.join(hidden)}.")

        print("Creating synthetic documents...")
        documents += write_reviews(connection, rules.causes, documents)
        save_documents(documents, data_dir / "documents")
        write_report(connection, data_dir / "DATA_REPORT.md", olist_counts, checks, documents)

    print(f"Loaded {sum(olist_counts.values()):,} Olist rows from {len(olist_counts)} files.")
    print(f"Created {len(refunds):,} synthetic refunds and {len(documents)} synthetic PDFs.")
    print(f"All {len(checks)} planted causes show in the data. See data/DATA_REPORT.md.")
    return checks


if __name__ == "__main__":
    try:
        seed(Settings.from_env(), Path(os.environ["DATA_DIR"]))
    except SeedError as error:
        sys.exit(f"Seeding stopped: {error}")
