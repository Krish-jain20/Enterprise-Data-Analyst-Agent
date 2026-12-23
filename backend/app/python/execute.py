"""Runs a program in the sandbox container. The program never runs in this container."""

import asyncio
import json
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from app.settings import Settings

# Programs may take 5 seconds, and they wait for each other.
TIMEOUT_SECONDS = 30


class ProgramResult(BaseModel):
    """What the program printed, or why it failed."""

    output: str | None
    error: str | None


async def execute_python(
    settings: Settings, code: str, results: list[list[dict[str, Any]]]
) -> ProgramResult:
    """Run the code with a variable `results`: one list of rows for each earlier query."""
    async with asyncio.timeout(TIMEOUT_SECONDS):
        reader, writer = await asyncio.open_unix_connection(settings.sandbox_socket)
        try:
            request = json.dumps({"code": code, "results": results}, default=_to_json)
            writer.write(request.encode())
            writer.write_eof()
            return ProgramResult.model_validate_json(await reader.read())
        finally:
            writer.close()


def _to_json(value: object) -> float | str:
    """PostgreSQL returns exact decimals and dates, which JSON does not have."""
    return float(value) if isinstance(value, Decimal) else str(value)
