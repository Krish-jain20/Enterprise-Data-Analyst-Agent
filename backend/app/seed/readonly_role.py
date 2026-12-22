"""Creates the database user that runs AI-written SQL. It can read, and nothing else."""

from psycopg import Connection, sql

from app.settings import Settings
from app.sql.connection import READONLY_ROLE


def create_readonly_role(connection: Connection, settings: Settings) -> None:
    role = sql.Identifier(READONLY_ROLE)
    exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [READONLY_ROLE])
    if exists.fetchone() is None:
        connection.execute(sql.SQL("CREATE ROLE {}").format(role))
    password = sql.Literal(settings.postgres_readonly_password.get_secret_value())
    connection.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(role, password))
    # The tables were just recreated, so this must run on every seed.
    connection.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(role))
