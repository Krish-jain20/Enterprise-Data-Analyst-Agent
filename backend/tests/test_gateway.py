"""Gateway tests. The model is faked, so they need no API key and cost nothing."""

import asyncio
import logging
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import litellm
import pytest
from pydantic import BaseModel

from app.gateway import gateway as gateway_module
from app.gateway.gateway import DailyLimitError, Gateway, GatewayError
from app.settings import Settings


class City(BaseModel):
    name: str


class FakeModel:
    """Stands in for LiteLLM and counts how often it is called."""

    def __init__(self, content: str = '{"name": "Recife"}') -> None:
        self.content = content
        self.calls = 0

    async def acompletion(self, **request: Any) -> Any:
        self.calls += 1
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
            _hidden_params={"response_cost": 0.25},
        )

    async def aembedding(self, input: list[str], **request: Any) -> Any:
        self.calls += len(input)
        return SimpleNamespace(
            data=[{"embedding": [float(len(text)), 0.0]} for text in input],
            _hidden_params={"response_cost": 0.25},
        )


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> FakeModel:
    fake = FakeModel()
    monkeypatch.setattr(litellm, "acompletion", fake.acompletion)
    monkeypatch.setattr(litellm, "aembedding", fake.aembedding)
    return fake


async def ask_twice(question: str, use_cache: bool) -> list[tuple[str, float, bool]]:
    gateway = Gateway(Settings.from_env().redis_url, use_cache)
    replies = [await gateway.generate("test", "Be brief.", question, City) for _ in range(2)]
    await gateway.close()
    return [(reply.output.name, reply.cost_usd, reply.cached) for reply in replies]


def test_a_repeated_question_comes_from_the_cache(model: FakeModel) -> None:
    replies = asyncio.run(ask_twice(f"{uuid4()}", use_cache=True))

    # The cost stays visible, so cached runs do not look free.
    assert replies == [("Recife", 0.25, False), ("Recife", 0.25, True)]
    assert model.calls == 1


def test_the_cache_can_be_skipped(model: FakeModel) -> None:
    asyncio.run(ask_twice(f"{uuid4()}", use_cache=False))

    assert model.calls == 2


def test_only_new_texts_are_embedded(model: FakeModel) -> None:
    first, second = f"{uuid4()}", f"{uuid4()} longer"

    async def run() -> tuple[list[list[float]], float]:
        gateway = Gateway(Settings.from_env().redis_url)
        await gateway.embed([first], "RETRIEVAL_DOCUMENT")
        result = await gateway.embed([second, first], "RETRIEVAL_DOCUMENT")
        await gateway.close()
        return result

    vectors, _ = asyncio.run(run())

    assert vectors == [[float(len(second)), 0.0], [float(len(first)), 0.0]]
    assert model.calls == 2


def test_an_invalid_reply_is_asked_for_once_more(
    model: FakeModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    contents = ["not json", '{"name": "Recife"}']

    async def invalid_once(**request: Any) -> Any:
        model.content = contents.pop(0)
        return await model.acompletion(**request)

    monkeypatch.setattr(litellm, "acompletion", invalid_once)

    async def run() -> tuple[str, float]:
        gateway = Gateway(Settings.from_env().redis_url, use_cache=False)
        reply = await gateway.generate("test", "Be brief.", f"{uuid4()}", City)
        await gateway.close()
        return reply.output.name, reply.cost_usd

    # Both calls are paid for, so both count.
    assert asyncio.run(run()) == ("Recife", 0.5)


def test_an_invalid_reply_fails_and_is_not_saved(model: FakeModel) -> None:
    question = f"{uuid4()}"
    model.content = "not json"
    with pytest.raises(GatewayError, match="invalid answer"):
        asyncio.run(ask_twice(question, use_cache=True))
    assert model.calls == 2

    model.content = '{"name": "Recife"}'
    assert asyncio.run(ask_twice(question, use_cache=True))[0] == ("Recife", 0.25, False)


def test_the_log_has_the_cost_but_never_the_question(
    model: FakeModel, caplog: pytest.LogCaptureFixture
) -> None:
    question = f"{uuid4()}"
    with caplog.at_level(logging.INFO, logger="app.gateway.gateway"):
        asyncio.run(ask_twice(question, use_cache=False))

    assert '"cost_usd": 0.25' in caplog.text
    assert question not in caplog.text


def test_a_provider_error_does_not_leak_its_details(
    model: FakeModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(**request: Any) -> Any:
        raise RuntimeError("url?key=do-not-show-me")

    monkeypatch.setattr(litellm, "acompletion", broken)

    with pytest.raises(GatewayError) as error:
        asyncio.run(ask_twice(f"{uuid4()}", use_cache=False))
    assert str(error.value) == "test: RuntimeError"


def test_a_temporary_error_is_tried_again(
    model: FakeModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    failures = [litellm.exceptions.ServiceUnavailableError("busy", "gemini", "model")] * 2

    async def busy_twice(**request: Any) -> Any:
        if failures:
            raise failures.pop()
        return await model.acompletion(**request)

    monkeypatch.setattr(litellm, "acompletion", busy_twice)
    monkeypatch.setattr(gateway_module, "RETRY_WAITS_SECONDS", (0, 0))

    replies = asyncio.run(ask_twice(f"{uuid4()}", use_cache=False))

    assert [reply[0] for reply in replies] == ["Recife", "Recife"]


def test_it_gives_up_after_the_last_retry(
    model: FakeModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    async def always_busy(**request: Any) -> Any:
        calls.append(1)
        raise litellm.exceptions.RateLimitError("slow down", "gemini", "model")

    monkeypatch.setattr(litellm, "acompletion", always_busy)
    monkeypatch.setattr(gateway_module, "RETRY_WAITS_SECONDS", (0, 0))

    with pytest.raises(GatewayError, match="test: RateLimitError"):
        asyncio.run(ask_twice(f"{uuid4()}", use_cache=False))
    assert len(calls) == 3


def test_the_daily_limit_is_not_tried_again(
    model: FakeModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    async def used_up(**request: Any) -> Any:
        calls.append(1)
        raise litellm.exceptions.RateLimitError(
            "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier", "gemini", "model"
        )

    monkeypatch.setattr(litellm, "acompletion", used_up)

    with pytest.raises(DailyLimitError):
        asyncio.run(ask_twice(f"{uuid4()}", use_cache=False))
    assert len(calls) == 1
