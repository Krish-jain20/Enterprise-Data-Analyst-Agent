"""Runs a program in the sandbox container. The program never runs in this container."""

import asyncio
import json
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from app.settings import Settings

# Programs may take 5 seconds, and they wait for each other.
TIMEOUT_SECONDS = 30

Rows = list[dict[str, Any]]


class ProgramResult(BaseModel):
    """What the program printed, or why it failed."""

    output: str | None
    error: str | None


async def execute_python(settings: Settings, code: str, data: dict[str, Rows]) -> ProgramResult:
    """Run the code. Every key in data is a variable that the program can use."""
    async with asyncio.timeout(TIMEOUT_SECONDS):
        reader, writer = await asyncio.open_unix_connection(settings.sandbox_socket)
        try:
            request = json.dumps({"code": code, "data": data})
            writer.write(request.encode())
            writer.write_eof()
            return ProgramResult.model_validate_json(await reader.read())
        finally:
            writer.close()


def to_rows(columns: list[str], rows: list[tuple[Any, ...]]) -> Rows:
    """Turn a query result into plain dictionaries that a program can use."""
    named = [dict(zip(columns, row, strict=True)) for row in rows]
    plain: Rows = json.loads(json.dumps(named, default=_to_json))
    return plain


def _to_json(value: object) -> float | str:
    """PostgreSQL returns exact decimals and dates, which JSON does not have."""
    return float(value) if isinstance(value, Decimal) else str(value)
