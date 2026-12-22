"""Seeding tests. They use a separate database and a small made-up copy of the Olist files."""

import json
import os
import re
import shutil
import zlib
from collections.abc import Iterator
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from app.seed.causes import RefundRules, read_rules
from app.seed.documents import LABEL, read_documents, render_pdf
from app.seed.load import SeedError, create_tables, load_olist
from app.seed.refunds import (
    DeliveredItem,
    check_causes,
    generate_refunds,
    read_delivered_items,
    save_refunds,
)
from app.seed.reviews import write_reviews
from app.seed.run import seed
from app.settings import Settings
from app.sql.connection import connect
from tests.olist_sample import write_olist_sample

DATA_DIR = Path(os.environ["DATA_DIR"])


@pytest.fixture
def rules() -> RefundRules:
    return read_rules(DATA_DIR / "seed" / "planted_causes.yaml")


@pytest.fixture
def settings() -> Iterator[Settings]:
    """A new empty database, so tests never touch the data loaded by `make seed`."""
    main = Settings.from_env()
    test = main.model_copy(update={"postgres_db": f"{main.postgres_db}_test"})
    name = sql.Identifier(test.postgres_db)
    with connect(main) as connection:
        connection.autocommit = True
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(name))
        connection.execute(sql.SQL("CREATE DATABASE {}").format(name))
        yield test
        connection.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(name))


@pytest.fixture
def db(settings: Settings) -> Iterator[psycopg.Connection]:
    with connect(settings) as connection:
        create_tables(connection)
        yield connection


def make_items(rules: RefundRules, per_day: int = 20) -> list[DeliveredItem]:
    """Plenty of deliveries for every planted cause, on every day from 2017 to October 2018."""
    kinds = [(category, "SP") for cause in rules.causes for category in cause.categories]
    kinds += [("garden_tools", state) for cause in rules.causes for state in cause.states]
    days = [datetime(2017, 1, 1) + timedelta(days=i) for i in range(660)]
    return [
        DeliveredItem(f"{day:%Y%m%d}-{category}-{state}-{n}", 1, Decimal(50), Decimal(10), day,
                      category, state)
        for day in days
        for category, state in kinds
        for n in range(per_day)
    ]  # fmt: skip


def pdf_text(pdf: bytes) -> str:
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.DOTALL)
    return b"".join(zlib.decompress(stream) for stream in streams).decode("latin-1")


def test_every_row_is_loaded(db: psycopg.Connection, tmp_path: Path) -> None:
    written = write_olist_sample(tmp_path / "raw")

    assert load_olist(db, tmp_path / "raw") == written

    review = db.execute("SELECT review_comment_title, review_comment_message FROM order_reviews")
    assert review.fetchone() == (None, 'Good,\nvery "good"')


def test_missing_files_are_named(db: psycopg.Connection, tmp_path: Path) -> None:
    write_olist_sample(tmp_path / "raw")
    (tmp_path / "raw" / "olist_orders_dataset.csv").unlink()

    with pytest.raises(SeedError, match=r"olist_orders_dataset\.csv"):
        load_olist(db, tmp_path / "raw")


def test_refunds_belong_to_real_items_and_are_labelled_synthetic(
    db: psycopg.Connection, tmp_path: Path, rules: RefundRules
) -> None:
    write_olist_sample(tmp_path / "raw")
    load_olist(db, tmp_path / "raw")
    refunds = generate_refunds(read_delivered_items(db), rules)
    save_refunds(db, refunds)

    saved = db.execute("""
        SELECT count(*), bool_and(is_synthetic) FROM refunds
        JOIN order_items USING (order_id, order_item_id)""").fetchone()
    assert len(refunds) > 0
    assert saved == (len(refunds), True)


def test_same_seed_gives_the_same_refunds(rules: RefundRules) -> None:
    items = make_items(rules, per_day=1)
    other_seed = rules.model_copy(update={"random_seed": rules.random_seed + 1})

    assert generate_refunds(items, rules) == generate_refunds(items, rules)
    assert generate_refunds(items, rules) != generate_refunds(items, other_seed)


def test_refunds_follow_the_refund_policy(rules: RefundRules) -> None:
    refunds = generate_refunds(make_items(rules), rules)

    old = [r for r in refunds if r.item.delivered_at.date() < rules.new_refund_window_from]
    new = [r for r in refunds if r.item.delivered_at.date() >= rules.new_refund_window_from]
    assert max(r.requested_at - r.item.delivered_at for r in old) < timedelta(days=7)
    assert timedelta(days=29) < max(r.requested_at - r.item.delivered_at for r in new)
    assert max(r.requested_at - r.item.delivered_at for r in new) < timedelta(days=30)
    # Freight is refunded too, unless the customer changed their mind.
    assert {r.amount for r in refunds if r.reason == "changed_mind"} == {Decimal(50)}
    assert {r.amount for r in refunds if r.reason != "changed_mind"} == {Decimal(60)}


def test_check_finds_planted_causes_and_notices_when_they_are_absent(rules: RefundRules) -> None:
    items = make_items(rules)
    without_causes = rules.model_copy(update={"causes": []})

    present = check_causes(items, generate_refunds(items, rules), rules)
    absent = check_causes(items, generate_refunds(items, without_causes), rules)

    assert [check.cause.id for check in present if not check.visible] == []
    assert [check.cause.id for check in absent if check.visible] == []


def test_failed_seed_keeps_the_old_data(settings: Settings, tmp_path: Path) -> None:
    """The sample is too small to show the planted causes, so seeding must stop and undo."""
    shutil.copytree(DATA_DIR / "seed", tmp_path / "seed")
    write_olist_sample(tmp_path / "raw")
    with connect(settings) as connection:
        connection.execute("CREATE TABLE orders AS SELECT 'old data' AS order_id")

    with pytest.raises(SeedError, match="do not show"):
        seed(settings, tmp_path)

    with connect(settings) as connection:
        assert connection.execute("SELECT * FROM orders").fetchall() == [("old data",)]


def test_documents_explain_only_what_they_should(rules: RefundRules) -> None:
    documents = {d.info.id: d for d in read_documents(DATA_DIR / "seed" / "documents")}

    for cause in rules.causes:
        if cause.explained_by:
            assert cause.explained_by in documents, cause.id

    everything = " ".join(d.info.title + d.body for d in documents.values()).lower()
    for clue in ["toy", "pernambuco", "computer", "accessor"]:
        assert clue not in everything


def test_every_pdf_page_is_labelled_and_repeatable() -> None:
    for document in read_documents(DATA_DIR / "seed" / "documents"):
        pdf = render_pdf(document)
        text = pdf_text(pdf)
        assert text.count(LABEL) == text.count("(Page ") >= 1, document.info.id
        assert pdf == render_pdf(document)


def test_monthly_reviews_say_when_a_cause_is_unknown(
    db: psycopg.Connection, tmp_path: Path, rules: RefundRules
) -> None:
    write_olist_sample(tmp_path / "raw")
    load_olist(db, tmp_path / "raw")
    save_refunds(db, generate_refunds(read_delivered_items(db), rules))
    documents = read_documents(DATA_DIR / "seed" / "documents")

    reviews = {r.info.id: r.body for r in write_reviews(db, rules.causes, documents)}

    assert len(reviews) == 16
    assert "| Orders | 31 |" in reviews["monthly-review-2017-10"]  # One order a day.
    assert "The team has not identified a cause." in reviews["monthly-review-2017-10"]
    assert "Wrong Size Chart" in reviews["monthly-review-2017-11"]


def test_committed_document_index_matches_the_pdfs() -> None:
    folder = DATA_DIR / "documents"
    index = json.loads((folder / "index.json").read_text())

    assert {entry["id"] for entry in index} == {path.stem for path in folder.glob("*.pdf")}
    assert 30 <= len(index) <= 40
