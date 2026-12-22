"""Creates the API. Run with: uvicorn --factory app.main:create_app"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health
from app.connections import Connections
from app.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Tests pass their own settings. Otherwise they come from the environment."""
    app_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.connections = Connections(app_settings)
        yield
        await app.state.connections.close()

    app = FastAPI(title="Enterprise Data Analyst Agent", lifespan=lifespan)
    app.include_router(health.router)
    return app
