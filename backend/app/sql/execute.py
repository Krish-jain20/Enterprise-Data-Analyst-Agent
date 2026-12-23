"""Runs SQL that a model wrote, as a database user that can only read."""

from dataclasses import dataclass
from typing import Any

import psycopg

from app.settings import Settings
from app.sql.connection import READONLY_ROLE

STATEMENT_TIMEOUT = "10s"
MAX_ROWS = 200


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[tuple[Any, ...]]
    # True when the query had more rows than we return.
    truncated: bool


async def execute_readonly(settings: Settings, query: str, max_rows: int = MAX_ROWS) -> QueryResult:
    """Raises psycopg.Error if the query is wrong, too slow or not allowed."""
    connection = await psycopg.AsyncConnection.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=READONLY_ROLE,
        password=settings.postgres_readonly_password.get_secret_value(),
        dbname=settings.postgres_db,
        connect_timeout=10,
        options=f"-c statement_timeout={STATEMENT_TIMEOUT} -c default_transaction_read_only=on",
    )
    async with connection, connection.cursor() as cursor:
        # prepare=True makes PostgreSQL refuse text that holds more than one statement.
        await cursor.execute(query.encode(), prepare=True)
        if cursor.description is None:
            raise psycopg.ProgrammingError("the query returned no table")
        rows = await cursor.fetchmany(max_rows + 1)
        columns = [column.name for column in cursor.description]
        return QueryResult(columns, rows[:max_rows], truncated=len(rows) > max_rows)
