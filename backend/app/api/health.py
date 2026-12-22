"""GET /health: is the API running, and can it reach each database?"""

import asyncio
import logging
from collections.abc import Awaitable
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

from app.connections import Connections

CHECK_TIMEOUT_SECONDS = 2

logger = logging.getLogger(__name__)
router = APIRouter()

DatabaseStatus = Literal["up", "down"]


class Databases(BaseModel):
    postgres: DatabaseStatus
    qdrant: DatabaseStatus
    redis: DatabaseStatus


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    databases: Databases


async def run_check(name: str, check: Awaitable[None]) -> DatabaseStatus:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await check
    except Exception as error:  # Any failure at all means we cannot use this database.
        # Log only the error type: the full message can contain connection details.
        logger.warning("%s is not reachable (%s)", name, type(error).__name__)
        return "down"
    return "up"


@router.get("/health", responses={503: {"model": Health}})
async def health(request: Request, response: Response) -> Health:
    connections: Connections = request.app.state.connections
    postgres, qdrant, redis = await asyncio.gather(
        run_check("postgres", connections.check_postgres()),
        run_check("qdrant", connections.check_qdrant()),
        run_check("redis", connections.check_redis()),
    )
    databases = Databases(postgres=postgres, qdrant=qdrant, redis=redis)

    if "down" in (postgres, qdrant, redis):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Health(status="degraded", databases=databases)
    return Health(status="ok", databases=databases)
