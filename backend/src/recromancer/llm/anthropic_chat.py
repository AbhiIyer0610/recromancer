"""Anthropic Messages API adapter for the ``ChatModel`` port.

Imports ``domain.errors``, ``httpx``, ``pydantic``, ``anyio``, ``structlog`` and
the standard library only. The key is read with ``get_secret_value()`` in one
place (the header dict). Logs carry ``attempt``, ``status`` or
``exception_class``, ``elapsed_ms`` and ``model_id``; never prompts, response
text or the key.
"""

from __future__ import annotations

import math
import time
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

import anyio
import httpx
import structlog
from pydantic import SecretStr

from recromancer.domain.errors import ErrorCode, RecromancerError

API_PATH = "/v1/messages"
API_VERSION_HEADER = "2026-10-21"

_DEFAULT_RETRY_DELAY = 1.0
_MAX_RETRY_DELAY = 5.0

_log = structlog.get_logger()


class _MonotonicClock(Protocol):
    def monotonic(self) -> float: ...


class _SystemClock:
    def monotonic(self) -> float:
        return time.monotonic()


def _retry_delay(header: str | None) -> float:
    if header is None:
        return _DEFAULT_RETRY_DELAY
    try:
        delay = float(header)
    except ValueError:
        return _DEFAULT_RETRY_DELAY
    if not math.isfinite(delay) or delay < 0:
        return _DEFAULT_RETRY_DELAY
    return min(delay, _MAX_RETRY_DELAY)


def _unavailable(message: str, failure_kind: str | None = None) -> RecromancerError:
    error = RecromancerError(ErrorCode.DEPENDENCY_UNAVAILABLE, message)
    error.failure_kind = failure_kind
    return error


def _extract_text(response: httpx.Response) -> str:
    try:
        data: Any = response.json()
    except ValueError:
        raise _unavailable("malformed response body", "bad_response") from None
    if not isinstance(data, dict):
        raise _unavailable("malformed response body", "bad_response")
    content = data.get("content")
    if not isinstance(content, list):
        raise _unavailable("malformed response content", "bad_response")
    parts: list[str] = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            text = block.get("text")
            if isinstance(text, str):
                parts.append(text)
    joined = "".join(parts)
    if not joined.strip():
        raise _unavailable("empty response text", "bad_response")
    return joined


class AnthropicChatModel:
    """`ChatModel` over the Anthropic Messages API with one bounded retry."""

    def __init__(
        self,
        *,
        api_key: SecretStr,
        model_id: str,
        base_url: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = anyio.sleep,
        clock: _MonotonicClock | None = None,
    ) -> None:
        self._api_key = api_key
        self._model_id = model_id
        self._timeout_seconds = timeout_seconds
        self._sleep = sleep
        self._clock: _MonotonicClock = clock if clock is not None else _SystemClock()
        self._client = httpx.AsyncClient(base_url=base_url, transport=transport)

    @property
    def model_id(self) -> str:
        return self._model_id

    async def complete(self, system: str, user: str, max_tokens: int) -> str:
        if max_tokens < 1 or not system.strip() or not user.strip():
            raise RecromancerError(
                ErrorCode.VALIDATION_ERROR, "invalid complete() arguments"
            )
        key = self._api_key.get_secret_value()
        if not key.strip():
            raise _unavailable("anthropic api key is not set")
        body = {
            "model": self._model_id,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {
            "Authorization": f"Bearer {key}",
            "anthropic-version": API_VERSION_HEADER,
            "content-type": "application/json",
        }
        for attempt in (1, 2):
            started = self._clock.monotonic()
            try:
                response = await self._client.post(
                    API_PATH, json=body, headers=headers, timeout=self._timeout_seconds
                )
            except httpx.HTTPError as exc:
                name = type(exc).__name__
                _log.warning(
                    "chat_attempt",
                    attempt=attempt,
                    exception_class=name,
                    elapsed_ms=self._elapsed_ms(started),
                    model_id=self._model_id,
                )
                kind = (
                    "timeout" if isinstance(exc, httpx.TimeoutException) else "network"
                )
                raise _unavailable(f"{name} on attempt {attempt}", kind) from None
            code = response.status_code
            _log.info(
                "chat_attempt",
                attempt=attempt,
                status=code,
                elapsed_ms=self._elapsed_ms(started),
                model_id=self._model_id,
            )
            if code == 200:
                return _extract_text(response)
            if attempt == 2:
                raise _unavailable(f"status {code} after retry", f"http_{code}")
            if code == 429 or code >= 500:
                await self._sleep(_retry_delay(response.headers.get("retry-after")))
                continue
            raise _unavailable(f"status {code}", f"http_{code}")
        raise _unavailable("unreachable")  # pragma: no cover

    def _elapsed_ms(self, started: float) -> int:
        return max(0, round((self._clock.monotonic() - started) * 1000))
