"""Every model call goes through here: timeout, simple retries, cost log and cache.

Health tracking and a fallback model arrive in milestone 12.
"""

import asyncio
import hashlib
import json
import logging
import os
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal

import litellm
from pydantic import BaseModel
from redis.asyncio import Redis

CHAT_MODEL = "gemini/gemini-3.5-flash-lite"
EMBEDDING_MODEL = "gemini/gemini-embedding-001"
EMBEDDING_SIZE = 768
TIMEOUT_SECONDS = 60
RETRY_WAITS_SECONDS = (2, 8, 20)
# How often we ask when the reply does not have the right shape.
REPLY_ATTEMPTS = 2
# Problems on the provider's side that often go away. Anything else fails at once.
TEMPORARY_ERRORS = (
    litellm.exceptions.APIConnectionError,
    litellm.exceptions.InternalServerError,
    litellm.exceptions.RateLimitError,
    litellm.exceptions.ServiceUnavailableError,
    litellm.exceptions.Timeout,
)

# LiteLLM prints help links on every error. We raise our own errors instead.
litellm.suppress_debug_info = True

logger = logging.getLogger(__name__)


class GatewayError(Exception):
    """A model call failed. The message never contains the prompt or the key."""


class DailyLimitError(GatewayError):
    """The provider refuses all calls until tomorrow, so waiting a few seconds is useless."""


class Reply[Output: BaseModel](BaseModel):
    output: Output
    cost_usd: float
    cached: bool


class Gateway:
    def __init__(self, redis_url: str, use_cache: bool = True) -> None:
        self._redis = Redis.from_url(redis_url)
        self._use_cache = use_cache

    async def generate[Output: BaseModel](
        self, purpose: str, instructions: str, message: str, output_type: type[Output]
    ) -> Reply[Output]:
        """Ask the chat model for an answer in the shape of output_type."""
        request = {
            "model": CHAT_MODEL,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": message},
            ],
        }
        key = _cache_key(request, output_type.model_json_schema())
        if saved := await self._read_cache(key):
            _log(purpose, CHAT_MODEL, cached=True)
            output = output_type.model_validate_json(saved["content"])
            return Reply(output=output, cost_usd=saved["cost_usd"], cached=True)

        cost = 0.0
        for attempt in range(1, REPLY_ATTEMPTS + 1):
            content, call_cost = await self._chat(purpose, request, output_type)
            cost += call_cost
            try:
                output = output_type.model_validate_json(content)
            except ValueError:
                logger.warning("%s: invalid answer, attempt %s", purpose, attempt)
                continue
            await self._write_cache(key, {"content": content, "cost_usd": cost})
            return Reply(output=output, cost_usd=cost, cached=False)
        raise GatewayError(f"{purpose}: the model returned an invalid answer")

    async def _chat(
        self, purpose: str, request: dict[str, Any], output_type: type[BaseModel]
    ) -> tuple[str, float]:
        """Return the text of the reply and its cost."""
        started = time.monotonic()
        response = await _call(
            purpose,
            lambda: litellm.acompletion(
                **request, response_format=output_type, timeout=TIMEOUT_SECONDS
            ),
        )
        cost = _cost(response)
        _log(
            purpose,
            CHAT_MODEL,
            cached=False,
            seconds=time.monotonic() - started,
            tokens_in=response.usage.prompt_tokens,
            tokens_out=response.usage.completion_tokens,
            cost_usd=cost,
        )
        return response.choices[0].message.content or "", cost

    async def embed(
        self, texts: list[str], task: Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    ) -> tuple[list[list[float]], float]:
        """Return one vector per text, and the cost of the vectors that were not cached.

        Document vectors always use the cache, because the same text gives the same vector.
        Question vectors follow use_cache, so that a run without cache measures real search time.
        """
        keys = [_cache_key(EMBEDDING_MODEL, EMBEDDING_SIZE, task, text) for text in texts]
        always = task == "RETRIEVAL_DOCUMENT"
        vectors = [await self._read_cache(key, always) for key in keys]
        new = [index for index, vector in enumerate(vectors) if vector is None]
        if not new:
            _log("embed", EMBEDDING_MODEL, cached=True)
            return vectors, 0.0

        started = time.monotonic()
        response = await _call(
            "embed",
            lambda: litellm.aembedding(
                model=EMBEDDING_MODEL,
                input=[texts[index] for index in new],
                dimensions=EMBEDDING_SIZE,
                task_type=task,
                timeout=TIMEOUT_SECONDS,
            ),
        )
        for index, item in zip(new, response.data, strict=True):
            vectors[index] = item["embedding"]
            await self._write_cache(keys[index], item["embedding"])
        cost = _cost(response)
        _log(
            "embed",
            EMBEDDING_MODEL,
            cached=False,
            seconds=time.monotonic() - started,
            texts=len(new),
            cost_usd=cost,
        )
        return vectors, cost

    async def close(self) -> None:
        await self._redis.aclose()

    async def _read_cache(self, key: str, always: bool = False) -> Any:
        if not (self._use_cache or always):
            return None
        saved = await self._redis.get(key)
        return None if saved is None else json.loads(saved)

    async def _write_cache(self, key: str, value: Any) -> None:
        await self._redis.set(key, json.dumps(value))


def has_api_key() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


async def _call(purpose: str, call: Callable[[], Awaitable[Any]]) -> Any:
    """Make the call, and try again after a wait if the provider has a temporary problem."""
    for wait in (*RETRY_WAITS_SECONDS, None):
        try:
            return await call()
        except Exception as error:
            # Gemini names the limit in its message, for example GenerateRequestsPerDay...
            if isinstance(error, litellm.exceptions.RateLimitError) and "PerDay" in str(error):
                raise DailyLimitError(f"{purpose}: the daily limit is used up") from None
            if wait is None or not isinstance(error, TEMPORARY_ERRORS):
                raise GatewayError(f"{purpose}: {type(error).__name__}") from None
            logger.warning("%s: %s, trying again in %ss", purpose, type(error).__name__, wait)
            await asyncio.sleep(wait)


def _cache_key(*parts: Any) -> str:
    return "llm:" + hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _cost(response: Any) -> float:
    cost = response._hidden_params.get("response_cost")
    if cost is None:
        raise GatewayError("LiteLLM has no price for this model, so its cost cannot be logged")
    return float(cost)


def _log(purpose: str, model: str, **details: object) -> None:
    """Log sizes and costs only. Prompts can hold personal data."""
    logger.info("model call: %s", json.dumps({"purpose": purpose, "model": model, **details}))
