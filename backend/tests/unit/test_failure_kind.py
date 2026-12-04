"""``failure_kind`` on DEPENDENCY_UNAVAILABLE asks (requirements 5.8, 8.1, 8.2, 8.4)."""

import io
import re

import pytest

from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.service.ask import FAILURE_KINDS
from tests.fakes import FakeChatModel, FakeEmbedder
from tests.unit.test_ask_service import (
    TEXT_A,
    ListStore,
    RaisingChat,
    RaisingEmbedder,
    RaisingStore,
    claims_json,
    log_records,
    make_service,
    scored,
)

pytestmark = pytest.mark.anyio

SENTINEL = "ZZSENTINELZZ"
HTTP_KIND = re.compile(r"http_[0-9]{3}")


def _dependency(kind: str | None = None, message: str = "down") -> RecromancerError:
    error = RecromancerError(ErrorCode.DEPENDENCY_UNAVAILABLE, message)
    error.failure_kind = kind
    return error


async def _ask_with_model_text(text: str) -> RecromancerError:
    store = ListStore([scored("a", TEXT_A, 1.0)])
    service = make_service(store=store, chat=FakeChatModel([text]))
    with pytest.raises(RecromancerError) as info:
        await service.ask("q", request_id="r")
    return info.value


@pytest.mark.parametrize(
    ("raw", "kind"),
    [
        ("x" * 20_001, "too_long"),
        (f"not json {SENTINEL}", "invalid_json"),
        ("[1]", "not_object"),
        ('{"other": 1}', "missing_claims"),
    ],
)
async def test_parser_kinds(raw: str, kind: str) -> None:
    error = await _ask_with_model_text(raw)
    assert error.code is ErrorCode.DEPENDENCY_UNAVAILABLE
    assert error.failure_kind == kind


def _service_failing(stage: str, error: Exception):  # type: ignore[no-untyped-def]
    good = ListStore([scored("a", TEXT_A, 1.0)])
    if stage == "embed":
        return make_service(
            store=good, chat=FakeChatModel(["{}"]), embedder=RaisingEmbedder(error)
        )
    if stage == "search":
        return make_service(store=RaisingStore(error), chat=FakeChatModel(["{}"]))
    return make_service(store=good, chat=RaisingChat(error))


@pytest.mark.parametrize(
    ("stage", "raised_kind", "expected"),
    [
        ("embed", None, "embed_failed"),
        ("search", None, "store_failed"),
        ("model", None, "model_failed"),
        ("model", "timeout", "timeout"),
        ("model", "network", "network"),
        ("model", "http_503", "http_503"),
        ("model", "http_400", "http_400"),
        ("model", "bad_response", "bad_response"),
        ("model", f"free text {SENTINEL}", "model_failed"),
        ("model", "http_5xx", "model_failed"),
        ("embed", f"free text {SENTINEL}", "embed_failed"),
    ],
)
async def test_collaborator_kinds_with_log(
    stage: str, raised_kind: str | None, expected: str, log_stream: io.StringIO
) -> None:
    service = _service_failing(stage, _dependency(raised_kind, f"msg {SENTINEL}"))
    with pytest.raises(RecromancerError) as info:
        await service.ask(f"question {SENTINEL}", request_id="r")
    assert info.value.failure_kind == expected
    [record] = log_records(log_stream)
    assert record["status"] == "error" and record["failure_kind"] == expected
    assert SENTINEL not in log_stream.getvalue()


@pytest.mark.parametrize(
    ("stage", "expected"),
    [("embed", "embed_failed"), ("search", "store_failed"), ("model", "model_failed")],
)
async def test_non_dependency_errors_get_stage_kind(stage: str, expected: str) -> None:
    error = RecromancerError(ErrorCode.VALIDATION_ERROR, f"x {SENTINEL}")
    with pytest.raises(RecromancerError) as info:
        await _service_failing(stage, error).ask("q", request_id="r")
    assert info.value.failure_kind == expected
    assert SENTINEL not in str(info.value.failure_kind)


async def test_kinds_are_always_in_the_closed_set() -> None:
    for text in ["x" * 20_001, "bad", "[]", "{}"]:
        error = await _ask_with_model_text(text)
        kind = error.failure_kind
        assert kind in FAILURE_KINDS or (kind and HTTP_KIND.fullmatch(kind))


async def test_sentinels_in_question_evidence_and_model_output_never_leak(
    log_stream: io.StringIO,
) -> None:
    store = ListStore([scored("a", f"{TEXT_A} {SENTINEL}", 1.0)])
    chat = FakeChatModel([f"garbage {SENTINEL} {claims_json(('s', 'a', SENTINEL))}"])
    service = make_service(store=store, chat=chat)
    with pytest.raises(RecromancerError) as info:
        await service.ask(f"question {SENTINEL}", request_id="r")
    assert info.value.failure_kind == "invalid_json"
    assert SENTINEL not in log_stream.getvalue()
    assert SENTINEL not in (info.value.failure_kind or "")
    assert SENTINEL not in info.value.message


async def test_successful_asks_have_no_failure_kind(log_stream: io.StringIO) -> None:
    store = ListStore([scored("a", TEXT_A, 1.0)])
    await make_service(
        store=store, chat=FakeChatModel(['{"claims":[]}']), embedder=FakeEmbedder()
    ).ask("q", request_id="r")
    [record] = log_records(log_stream)
    assert "failure_kind" not in record
