"""``POST /api/ask`` (requirements 6.1 to 6.11) over fakes, with no network."""

import json
import re
from datetime import UTC, datetime
from typing import Any, cast

import anyio
import pytest
from fastapi.testclient import TestClient

from recromancer.api.app import create_app
from recromancer.api.errors import ERROR_HTTP_STATUS
from recromancer.api.routes.ask import AskRequest, AskResponseBody
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import (
    Chunk,
    EmbeddedChunk,
    EvidenceItem,
    ItemWrite,
    SourceLocator,
)
from recromancer.service.ask import AskResult, AskService
from recromancer.service.prompting import ABSTENTION_MESSAGE
from tests.fakes import FakeChatModel, FakeClock, FakeEmbedder, FakeEvidenceStore
from tests.fakes_api import FakeProbe, counter_ids

pytestmark = pytest.mark.usefixtures("log_stream")

BUNDLE = "ledgerline"
QUESTION_SENTINEL = "QSENTINEL-7f3a"
KEY_SENTINEL = "sk-ant-KEYSENTINEL-91"
TEXT = "We removed the Redis cache because invalidation bugs caused stale balances."
TIMESTAMP_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
ITEM_TS = datetime(2025, 3, 4, 5, 6, 7, tzinfo=UTC)


def seed(store: FakeEvidenceStore, *, url: str | None, path: str | None) -> None:
    item = EvidenceItem(
        id="pr-0142-remove-redis-cache",
        kind="pull_request",
        author="priya",
        timestamp=ITEM_TS,
        title="Remove the Redis cache",
        body=TEXT,
        url=url,
        path=path,
        references=(),
        content_hash="h",
    )
    chunk = Chunk(
        chunk_id="pr-0142-remove-redis-cache#0",
        position=0,
        item_id=item.id,
        kind=item.kind,
        author=item.author,
        timestamp=item.timestamp,
        text=TEXT,
        locator=SourceLocator(item.id, 0, len(TEXT), url, path),
    )
    vector = anyio.run(FakeEmbedder().embed, [TEXT])[0]
    write = ItemWrite(
        bundle_id=BUNDLE,
        subject_handle="priya",
        item=item,
        signature="s",
        ingested_at=ITEM_TS,
        chunks=(EmbeddedChunk(chunk, tuple(vector), "fake-embed-v1"),),
    )
    anyio.run(store.replace_item, write)


def claims_json(quote: str) -> str:
    claim = {
        "statement": "The Redis cache was removed.",
        "chunk_id": "pr-0142-remove-redis-cache#0",
        "quote": quote,
    }
    return json.dumps({"claims": [claim]})


def make_client(
    script: list[str],
    *,
    url: str | None = None,
    path: str | None = "docs/pr-0142.md",
) -> tuple[TestClient, FakeChatModel]:
    store = FakeEvidenceStore()
    seed(store, url=url, path=path)
    chat = FakeChatModel(script)
    service = AskService(
        embedder=FakeEmbedder(),
        store=store,
        chat_model=chat,
        bundle_id=BUNDLE,
        k=8,
        similarity_floor=0.999,
        max_tokens=256,
        clock=FakeClock(step=0.001),
    )
    return client_for(service), chat


def client_for(service: Any) -> TestClient:
    app = create_app(
        readiness=FakeProbe(),
        clock=FakeClock(step=0.001),
        new_id=counter_ids(),
        ask_service=cast(AskService, service),
    )
    return TestClient(app)


class StubService:
    def __init__(self, error: Exception | None = None, result: AskResult | None = None):
        self.error = error
        self.result = result
        self.calls: list[tuple[str, str]] = []

    async def ask(self, question: str, *, request_id: str) -> AskResult:
        self.calls.append((question, request_id))
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


def post(client: TestClient, question: str = TEXT) -> Any:
    return client.post("/api/ask", json={"question": question})


# --- 6.1, 6.2, 6.6, 6.7, 6.8 -------------------------------------------------------


def test_answered_body_shape_and_citation_fields() -> None:
    client, chat = make_client([claims_json(TEXT[:40])])
    response = post(client)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert set(body) == {"status", "answer", "citations"}
    assert body["status"] == "answered"
    assert body["answer"] == "The Redis cache was removed. [1]"
    (citation,) = body["citations"]
    assert set(citation) == {
        "chunk_id",
        "item_id",
        "quote",
        "kind",
        "author",
        "timestamp",
        "path",
    }
    assert citation["path"] == "docs/pr-0142.md"
    assert citation["timestamp"] == "2025-03-04T05:06:07Z"
    assert TIMESTAMP_RE.fullmatch(citation["timestamp"])
    assert citation["quote"] == TEXT[:40]
    assert len(chat.calls) == 1
    AskResponseBody.model_validate(body)


def test_url_citation_omits_path_key() -> None:
    client, _ = make_client(
        [claims_json(TEXT[:40])], url="https://example.invalid/1", path=None
    )
    (citation,) = post(client).json()["citations"]
    assert citation["url"] == "https://example.invalid/1"
    assert "path" not in citation


def test_abstained_body() -> None:
    client, _ = make_client(['{"claims":[]}'])
    response = post(client)
    assert response.status_code == 200
    assert response.json() == {
        "status": "abstained",
        "answer": ABSTENTION_MESSAGE,
        "citations": [],
    }


def test_request_model_is_pydantic_and_forbids_extra() -> None:
    assert AskRequest.model_config["extra"] == "forbid"


def test_question_is_stripped_before_the_service() -> None:
    stub = StubService(result=AskResult("abstained", ABSTENTION_MESSAGE, ()))
    response = client_for(stub).post("/api/ask", json={"question": f"  \t{TEXT}\n "})
    assert response.status_code == 200
    assert stub.calls[0][0] == TEXT


def test_boundary_question_lengths_accepted() -> None:
    stub = StubService(result=AskResult("abstained", ABSTENTION_MESSAGE, ()))
    client = client_for(stub)
    assert post(client, "a").status_code == 200
    assert post(client, "a" * 1000).status_code == 200
    assert len(stub.calls) == 2


# --- 6.3 -------------------------------------------------------------------------


INVALID_BODIES: list[bytes] = [
    b"not json",
    b"\xff\xfe",
    b"[]",
    b'"text"',
    b"{}",
    json.dumps({"question": 5}).encode(),
    json.dumps({"question": None}).encode(),
    json.dumps({"question": ""}).encode(),
    json.dumps({"question": " \t\n "}).encode(),
    json.dumps({"question": QUESTION_SENTINEL, "extra": 1}).encode(),
    json.dumps({"question": QUESTION_SENTINEL + "a" * 1000}).encode(),
    json.dumps({"question": "a", QUESTION_SENTINEL: 1}).encode(),
]


@pytest.mark.parametrize("content", INVALID_BODIES)
def test_invalid_body_is_422_without_calling_service(content: bytes) -> None:
    stub = StubService(result=AskResult("abstained", ABSTENTION_MESSAGE, ()))
    response = client_for(stub).post(
        "/api/ask", content=content, headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert QUESTION_SENTINEL not in response.text
    assert stub.calls == []


# --- 6.4, 6.5, 6.11 ------------------------------------------------------------------


@pytest.mark.parametrize("code", list(ErrorCode))
def test_recromancer_error_maps_to_its_status(code: ErrorCode) -> None:
    stub = StubService(error=RecromancerError(code, "stage failed"))
    response = post(client_for(stub), QUESTION_SENTINEL)
    assert response.status_code == ERROR_HTTP_STATUS[code]
    body = response.json()
    assert body["code"] == code.value
    assert QUESTION_SENTINEL not in response.text
    assert body["request_id"] == response.headers["x-request-id"]


def test_success_response_carries_request_id_header() -> None:
    stub = StubService(result=AskResult("abstained", ABSTENTION_MESSAGE, ()))
    response = post(client_for(stub))
    assert response.headers["x-request-id"] == stub.calls[0][1]


def test_unexpected_exception_is_500_without_text() -> None:
    stub = StubService(error=RuntimeError(f"boom {QUESTION_SENTINEL} {KEY_SENTINEL}"))
    response = post(client_for(stub), QUESTION_SENTINEL)
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert body["request_id"] == response.headers["x-request-id"]
    assert "boom" not in response.text
    assert QUESTION_SENTINEL not in response.text
    assert KEY_SENTINEL not in response.text


def test_dependency_failure_from_real_service_is_503() -> None:
    client, _ = make_client(["not json at all"])
    response = post(client)
    assert response.status_code == 503
    assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"


def test_503_body_is_byte_identical_and_hides_failure_kind() -> None:
    client, _ = make_client(["not json at all"])
    response = post(client)
    request_id = response.headers["x-request-id"]
    expected = json.dumps(
        {
            "code": "DEPENDENCY_UNAVAILABLE",
            "message": "invalid_json",
            "request_id": request_id,
        },
        separators=(",", ":"),
    ).encode()
    assert response.status_code == 503
    assert response.content == expected
    assert b"failure_kind" not in response.content


def test_503_body_for_error_with_failure_kind_equals_body_without() -> None:
    bodies = []
    for kind in (None, "timeout"):
        error = RecromancerError(ErrorCode.DEPENDENCY_UNAVAILABLE, "TimeoutException")
        error.failure_kind = kind
        bodies.append(post(client_for(StubService(error=error))).content)
    assert bodies[0] == bodies[1]


# --- Risk 7 ----------------------------------------------------------------------


def test_route_absent_without_ask_service_gives_standard_404() -> None:
    app = create_app(
        readiness=FakeProbe(), clock=FakeClock(step=0.001), new_id=counter_ids()
    )
    response = TestClient(app).post("/api/ask", json={"question": "hello"})
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"code", "message", "request_id"}
    assert body["code"] == "NOT_FOUND"
    assert body["message"] == "Not found"
    assert body["request_id"] == response.headers["x-request-id"]
