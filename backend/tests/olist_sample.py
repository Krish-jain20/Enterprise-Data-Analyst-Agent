"""Writes a small made-up copy of the 9 Olist files, so tests do not need the real data."""

import csv
from datetime import datetime, timedelta
from pathlib import Path

ORDERS = 600
CATEGORIES = {"brinquedos": "toys", "esporte_lazer": "sports_leisure"}
STATES = ["SP", "BA", "PE"]


def write_olist_sample(folder: Path) -> dict[str, int]:
    """Return the number of rows written for each table."""
    folder.mkdir(parents=True)
    ids = range(ORDERS)
    # One order a day from January 2017, delivered 5 days later.
    bought = [datetime(2017, 1, 1, 9) + timedelta(days=i) for i in ids]
    done = [day + timedelta(days=5) for day in bought]

    tables: dict[str, tuple[str, str, list[list[object]]]] = {
        "customers": (
            "olist_customers_dataset.csv",
            "customer_id,customer_unique_id,customer_zip_code_prefix,customer_city,customer_state",
            [[f"c{i}", f"person{i}", "01001", "city", STATES[i % 3]] for i in ids],
        ),
        "sellers": (
            "olist_sellers_dataset.csv",
            "seller_id,seller_zip_code_prefix,seller_city,seller_state",
            [["s1", "01001", "city", "SP"]],
        ),
        "geolocation": (
            "olist_geolocation_dataset.csv",
            "geolocation_zip_code_prefix,geolocation_lat,geolocation_lng,"
            "geolocation_city,geolocation_state",
            [["01001", -23.5, -46.6, "city", "SP"]] * 2,
        ),
        "products": (
            "olist_products_dataset.csv",
            "product_id,product_category_name,product_name_lenght,product_description_lenght,"
            "product_photos_qty,product_weight_g,product_length_cm,product_height_cm,"
            "product_width_cm",
            [
                ["p0", "brinquedos", 10, 100, 1, 500, 10, 10, 10],
                ["p1", "esporte_lazer", 10, 100, 1, 500, 10, 10, 10],
                ["p2", "", "", "", "", "", "", "", ""],
            ],
        ),
        "category_translation": (
            "product_category_name_translation.csv",
            "product_category_name,product_category_name_english",
            [[portuguese, english] for portuguese, english in CATEGORIES.items()],
        ),
        "orders": (
            "olist_orders_dataset.csv",
            "order_id,customer_id,order_status,order_purchase_timestamp,order_approved_at,"
            "order_delivered_carrier_date,order_delivered_customer_date,"
            "order_estimated_delivery_date",
            [
                [f"o{i}", f"c{i}", "delivered", bought[i], bought[i], bought[i], done[i], done[i]]
                for i in ids
            ],
        ),
        "order_items": (
            "olist_order_items_dataset.csv",
            "order_id,order_item_id,product_id,seller_id,shipping_limit_date,price,freight_value",
            [[f"o{i}", 1, f"p{i % 3}", "s1", bought[i], "50.00", "10.00"] for i in ids],
        ),
        "order_payments": (
            "olist_order_payments_dataset.csv",
            "order_id,payment_sequential,payment_type,payment_installments,payment_value",
            [[f"o{i}", 1, "credit_card", 1, "60.00"] for i in ids],
        ),
        "order_reviews": (
            "olist_order_reviews_dataset.csv",
            "review_id,order_id,review_score,review_comment_title,review_comment_message,"
            "review_creation_date,review_answer_timestamp",
            # A comment with a line break, a comma and quotes, as in the real file.
            [["r1", "o0", 5, "", 'Good,\nvery "good"', done[0], done[0]]],
        ),
    }
    for name, header, rows in tables.values():
        # The real translation file starts with this invisible marker.
        encoding = "utf-8-sig" if "translation" in name else "utf-8"
        with (folder / name).open("w", encoding=encoding, newline="") as file:
            csv.writer(file, quoting=csv.QUOTE_ALL).writerows([header.split(","), *rows])
    return {table: len(rows) for table, (_, _, rows) in tables.items()}
