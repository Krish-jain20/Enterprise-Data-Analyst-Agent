"""The database connections that the whole app shares."""

import httpx2
from redis.asyncio import Redis
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.settings import Settings


class Connections:
    """Opened once when the app starts. Nothing connects until the first check or query."""

    def __init__(self, settings: Settings) -> None:
        self._postgres = create_async_engine(
            URL.create(
                "postgresql+psycopg",
                username=settings.postgres_user,
                password=settings.postgres_password.get_secret_value(),
                host=settings.postgres_host,
                port=settings.postgres_port,
                database=settings.postgres_db,
            )
        )
        self._qdrant = httpx2.AsyncClient(base_url=settings.qdrant_url)
        self._redis = Redis.from_url(settings.redis_url)

    async def check_postgres(self) -> None:
        async with self._postgres.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def check_qdrant(self) -> None:
        response = await self._qdrant.get("/readyz")
        response.raise_for_status()

    async def check_redis(self) -> None:
        await self._redis.ping()

    async def close(self) -> None:
        await self._postgres.dispose()
        await self._qdrant.aclose()
        await self._redis.aclose()
