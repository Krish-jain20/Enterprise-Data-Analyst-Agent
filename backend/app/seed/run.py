"""Seeds the database in one transaction, then the search index. Run: python -m app.seed.run"""

import asyncio
import os
import sys
from pathlib import Path

from app.gateway.gateway import Gateway, GatewayError, has_api_key
from app.retrieval.chunks import read_chunks
from app.retrieval.search import DocumentSearch
from app.seed.causes import read_rules
from app.seed.documents import read_documents, save_documents
from app.seed.load import SeedError, create_tables, load_olist
from app.seed.readonly_role import create_readonly_role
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
from app.sql.connection import connect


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

        create_readonly_role(connection, settings)

        print("Creating synthetic documents...")
        documents += write_reviews(connection, rules.causes, documents)
        save_documents(documents, data_dir / "documents")
        write_report(connection, data_dir / "DATA_REPORT.md", olist_counts, checks, documents)

    print(f"Loaded {sum(olist_counts.values()):,} Olist rows from {len(olist_counts)} files.")
    print(f"Created {len(refunds):,} synthetic refunds and {len(documents)} synthetic PDFs.")
    print(f"All {len(checks)} planted causes show in the data. See data/DATA_REPORT.md.")
    return checks


async def index_documents(settings: Settings, folder: Path) -> int:
    """Put every PDF page into the search index. Returns the number of chunks."""
    chunks = read_chunks(folder)
    gateway = Gateway(settings.redis_url)
    search = DocumentSearch(settings.qdrant_url, gateway)
    try:
        await search.rebuild(chunks)
    finally:
        await search.close()
        await gateway.close()
    return len(chunks)


def main() -> None:
    settings, data_dir = Settings.from_env(), Path(os.environ["DATA_DIR"])
    try:
        seed(settings, data_dir)
        if not has_api_key():
            print("SKIPPED document search: GEMINI_API_KEY is not set in .env. See the README.")
            return
        count = asyncio.run(index_documents(settings, data_dir / "documents"))
        print(f"Indexed {count} document chunks for search.")
    except (SeedError, GatewayError) as error:
        sys.exit(f"Seeding stopped: {error}")


if __name__ == "__main__":
    main()
