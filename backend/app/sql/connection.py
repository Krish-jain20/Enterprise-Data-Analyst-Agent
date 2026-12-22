"""Opens plain PostgreSQL connections, for scripts such as seeding and evaluation."""

import psycopg

from app.settings import Settings

# Runs all SQL that a model wrote. `make seed` creates it.
READONLY_ROLE = "analyst_readonly"


def connect(settings: Settings) -> psycopg.Connection:
    """Connect as the owner of the tables. Never use this for SQL that a model wrote."""
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        dbname=settings.postgres_db,
        connect_timeout=10,
    )


def connect_readonly(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=READONLY_ROLE,
        password=settings.postgres_readonly_password.get_secret_value(),
        dbname=settings.postgres_db,
        connect_timeout=10,
    )
