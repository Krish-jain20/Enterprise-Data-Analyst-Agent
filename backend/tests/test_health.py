"""Health check tests. They use the real databases that Docker Compose starts."""

import socket
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.main import create_app
from app.settings import Settings

# Nothing listens on port 1, so connections to it are refused.
UNREACHABLE: dict[str, dict[str, object]] = {
    "postgres": {"postgres_host": "127.0.0.1", "postgres_port": 1},
    "qdrant": {"qdrant_url": "http://127.0.0.1:1"},
    "redis": {"redis_url": "redis://127.0.0.1:1"},
}


@pytest.fixture
def settings() -> Settings:
    return Settings.from_env()


@pytest.fixture
def silent_port() -> Iterator[int]:
    """A port that accepts connections but never answers, like a frozen database."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield server.getsockname()[1]


def test_health_is_ok_when_every_database_is_reachable(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "databases": {"postgres": "up", "qdrant": "up", "redis": "up"},
    }


@pytest.mark.parametrize("broken", ["postgres", "qdrant", "redis"])
def test_health_names_the_database_that_is_down(settings: Settings, broken: str) -> None:
    broken_settings = settings.model_copy(update=UNREACHABLE[broken])

    with TestClient(create_app(broken_settings)) as client:
        response = client.get("/health")

    expected = {"postgres": "up", "qdrant": "up", "redis": "up"} | {broken: "down"}
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "databases": expected}


def test_health_does_not_hang_when_databases_never_answer(
    settings: Settings, silent_port: int
) -> None:
    frozen_settings = settings.model_copy(
        update={
            "postgres_host": "127.0.0.1",
            "postgres_port": silent_port,
            "qdrant_url": f"http://127.0.0.1:{silent_port}",
            "redis_url": f"redis://127.0.0.1:{silent_port}",
        }
    )

    with TestClient(create_app(frozen_settings)) as client:
        started = time.monotonic()
        response = client.get("/health")
        elapsed = time.monotonic() - started

    assert response.status_code == 503
    assert set(response.json()["databases"].values()) == {"down"}
    assert elapsed < 5


def test_failed_check_does_not_log_the_password(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "do-not-log-me"  # noqa: S105
    broken_settings = settings.model_copy(
        update={**UNREACHABLE["postgres"], "postgres_password": SecretStr(secret)}
    )

    with TestClient(create_app(broken_settings)) as client:
        response = client.get("/health")

    assert "postgres is not reachable" in caplog.text
    assert secret not in caplog.text
    assert secret not in response.text
