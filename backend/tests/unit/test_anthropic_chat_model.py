"""Unit tests for the Anthropic adapter (R2.4-2.12); MockTransport only, no network."""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.llm.anthropic_chat import (
    API_PATH,
    API_VERSION_HEADER,
    AnthropicChatModel,
)

pytestmark = pytest.mark.anyio

SENTINEL = "sentinel-key-not-real"
TIMEOUT = 7.5


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        self.now += 0.01
        return self.now


class _Harness:
    def __init__(
        self,
        responses: list[httpx.Response | Exception],
        key: str = SENTINEL,
    ) -> None:
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []
        self._responses = responses

        def handler(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            item = self._responses[min(len(self.requests), len(self._responses)) - 1]
            if isinstance(item, Exception):
                raise item
            return item

        async def sleep(seconds: float) -> None:
            self.sleeps.append(seconds)

        self.model = AnthropicChatModel(
            api_key=SecretStr(key),
            model_id="test-model",
            base_url="https://api.example.test",
            timeout_seconds=TIMEOUT,
            transport=httpx.MockTransport(handler),
            sleep=sleep,
            clock=_Clock(),
        )


def _ok(*texts: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "content": [{"type": "text", "text": t, "citations": None} for t in texts]
        },
    )


def _status(code: int, retry_after: str | None = None) -> httpx.Response:
    headers = {} if retry_after is None else {"retry-after": retry_after}
    return httpx.Response(code, headers=headers, json={"type": "error"})


async def _fail(h: _Harness) -> RecromancerError:
    with pytest.raises(RecromancerError) as info:
        await h.model.complete("sys", "usr", 100)
    assert info.value.code == ErrorCode.DEPENDENCY_UNAVAILABLE
    return info.value


async def test_success_concatenates_text_blocks_in_order() -> None:
    h = _Harness([_ok("Hello, ", "world")])
    assert await h.model.complete("sys", "usr", 100) == "Hello, world"
    assert len(h.requests) == 1
    assert h.sleeps == []


async def test_request_shape_matches_verified_facts() -> None:
    h = _Harness([_ok("x")])
    await h.model.complete("the system", "the user", 321)
    request = h.requests[0]
    assert request.method == "POST"
    assert request.url.path == API_PATH == "/v1/messages"
    assert request.headers["authorization"] == f"Bearer {SENTINEL}"
    assert request.headers["anthropic-version"] == API_VERSION_HEADER == "2026-10-21"
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.content) == {
        "model": "test-model",
        "max_tokens": 321,
        "system": "the system",
        "messages": [{"role": "user", "content": "the user"}],
    }
    assert h.model.model_id == "test-model"


async def test_429_then_success_sleeps_default() -> None:
    h = _Harness([_status(429), _ok("fine")])
    assert await h.model.complete("s", "u", 10) == "fine"
    assert len(h.requests) == 2
    assert h.sleeps == [1.0]


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("30", 5.0),
        ("2", 2.0),
        ("0", 0.0),
        ("abc", 1.0),
        (None, 1.0),
        ("-3", 1.0),
        ("nan", 1.0),
        ("inf", 1.0),
        ("-inf", 1.0),
    ],
)
async def test_retry_after_delay(header: str | None, expected: float) -> None:
    h = _Harness([_status(429, header), _ok("fine")])
    await h.model.complete("s", "u", 10)
    assert h.sleeps == [expected]


async def test_503_then_503_fails_after_retry() -> None:
    h = _Harness([_status(503), _status(503)])
    error = await _fail(h)
    assert "status 503 after retry" in error.args[-1]
    assert len(h.requests) == 2
    assert h.sleeps == [1.0]


async def test_429_then_400_fails_after_retry() -> None:
    h = _Harness([_status(429), _status(400)])
    error = await _fail(h)
    assert "status 400 after retry" in error.args[-1]
    assert len(h.requests) == 2


async def test_400_first_attempt_no_retry_no_sleep() -> None:
    h = _Harness([_status(400), _ok("never")])
    error = await _fail(h)
    assert "status 400" in error.args[-1]
    assert "after retry" not in error.args[-1]
    assert len(h.requests) == 1
    assert h.sleeps == []


async def test_529_overloaded_retries_once() -> None:
    h = _Harness([_status(529), _ok("ok")])
    assert await h.model.complete("s", "u", 10) == "ok"
    assert len(h.requests) == 2


async def test_timeout_is_not_retried_and_names_class_only() -> None:
    h = _Harness([httpx.ReadTimeout("secret detail"), _ok("never")])
    error = await _fail(h)
    assert "ReadTimeout" in error.args[-1]
    assert "secret detail" not in error.args[-1]
    assert len(h.requests) == 1
    assert h.sleeps == []


async def test_other_http_error_maps_without_retry() -> None:
    h = _Harness([httpx.RemoteProtocolError("boom"), _ok("never")])
    error = await _fail(h)
    assert "RemoteProtocolError" in error.args[-1]
    assert len(h.requests) == 1


async def test_connect_error_on_second_attempt_names_class() -> None:
    h = _Harness([_status(500), httpx.ConnectError("nope")])
    error = await _fail(h)
    assert "ConnectError on attempt 2" in error.args[-1]
    assert len(h.requests) == 2


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, json=["a"]),
        httpx.Response(200, json={"content": "text"}),
        httpx.Response(200, json={"nope": 1}),
    ],
)
async def test_malformed_body_raises(response: httpx.Response) -> None:
    h = _Harness([response])
    await _fail(h)
    assert len(h.requests) == 1


@pytest.mark.parametrize("texts", [("",), ("  ", "\n"), ()])
async def test_empty_text_raises(texts: tuple[str, ...]) -> None:
    h = _Harness([_ok(*texts)])
    await _fail(h)


@pytest.mark.parametrize("key", ["", "   "])
async def test_blank_key_raises_before_any_http(key: str) -> None:
    h = _Harness([_ok("never")], key=key)
    await _fail(h)
    assert h.requests == []
    assert h.sleeps == []


@pytest.mark.parametrize(
    ("system", "user", "max_tokens"),
    [
        ("", "u", 10),
        ("  ", "u", 10),
        ("s", "", 10),
        ("s", "\n", 10),
        ("s", "u", 0),
        ("s", "u", -1),
    ],
)
async def test_invalid_arguments_raise_validation_error(
    system: str, user: str, max_tokens: int
) -> None:
    h = _Harness([_ok("never")])
    with pytest.raises(RecromancerError) as info:
        await h.model.complete(system, user, max_tokens)
    assert info.value.code == ErrorCode.VALIDATION_ERROR
    assert h.requests == []
    assert h.sleeps == []


async def test_invalid_arguments_checked_before_blank_key() -> None:
    h = _Harness([_ok("never")], key="")
    with pytest.raises(RecromancerError) as info:
        await h.model.complete("", "u", 10)
    assert info.value.code == ErrorCode.VALIDATION_ERROR


async def test_risk5_each_attempt_applies_its_own_timeout() -> None:
    h = _Harness([_status(429), _ok("fine")])
    await h.model.complete("s", "u", 10)
    assert len(h.requests) == 2
    for request in h.requests:
        timeout = request.extensions["timeout"]
        assert timeout == {
            "connect": TIMEOUT,
            "read": TIMEOUT,
            "write": TIMEOUT,
            "pool": TIMEOUT,
        }


async def test_risk6_handler_returns_different_responses_on_successive_calls() -> None:
    calls: list[int] = []
    responses: list[Callable[[], httpx.Response]] = [
        lambda: _status(500),
        lambda: _ok("second"),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return responses[len(calls) - 1]()

    async def sleep(_: float) -> None:
        return None

    model = AnthropicChatModel(
        api_key=SecretStr(SENTINEL),
        model_id="m",
        base_url="https://api.example.test",
        timeout_seconds=1.0,
        transport=httpx.MockTransport(handler),
        sleep=sleep,
    )
    assert await model.complete("s", "u", 5) == "second"
    assert len(calls) == 2


async def test_key_never_in_error_or_repr() -> None:
    h = _Harness([_status(401)])
    error = await _fail(h)
    assert SENTINEL not in str(error)
    assert SENTINEL not in repr(h.model._api_key)


# --- failure_kind (task 3.1) ------------------------------------------------------


@pytest.mark.parametrize(
    ("responses", "kind"),
    [
        ([httpx.ReadTimeout("secret detail")], "timeout"),
        ([httpx.ConnectTimeout("secret detail")], "timeout"),
        ([httpx.ConnectError("secret detail")], "network"),
        ([httpx.RemoteProtocolError("secret detail")], "network"),
        ([_status(400)], "http_400"),
        ([_status(401)], "http_401"),
        ([_status(503), _status(503)], "http_503"),
        ([_status(429), _status(400)], "http_400"),
        ([_status(500), httpx.ConnectError("x")], "network"),
        ([httpx.Response(200, content=b"not json")], "bad_response"),
        ([httpx.Response(200, json=["x"])], "bad_response"),
        ([httpx.Response(200, json={"content": "x"})], "bad_response"),
        ([_ok("")], "bad_response"),
    ],
)
async def test_failure_kind_per_cause(
    responses: list[httpx.Response | Exception], kind: str
) -> None:
    error = await _fail(_Harness(responses))
    assert error.failure_kind == kind
    assert SENTINEL not in kind and "secret" not in kind


async def test_blank_key_has_no_failure_kind() -> None:
    error = await _fail(_Harness([_ok("never")], key=""))
    assert error.failure_kind is None
