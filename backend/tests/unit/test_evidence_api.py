"""``GET /api/evidence/{item_id}`` (requirements 7.1 to 7.6) over the fake store."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import anyio
import pytest
from fastapi.testclient import TestClient

from recromancer.api.app import create_app
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import (
    Chunk,
    EmbeddedChunk,
    EvidenceItem,
    ItemWrite,
    SourceLocator,
)
from tests.fakes import FakeClock, FakeEmbedder, FakeEvidenceStore
from tests.fakes_api import FakeProbe, counter_ids

pytestmark = pytest.mark.usefixtures("log_stream")

BUNDLE = "ledgerline"
OTHER_BUNDLE = "other-bundle"
ITEM_ID = "pr-0142-remove-redis-cache"
TS = datetime(2025, 3, 4, 5, 6, 7, tzinfo=UTC)
TEXTS = ("First chunk of the pull request.", "Second chunk of the pull request.")


def write_item(
    bundle_id: str,
    item_id: str,
    *,
    url: str | None = None,
    path: str | None = "docs/a.md",
    texts: Sequence[str] = TEXTS,
    references: tuple[str, ...] = ("issue-0233-duplicate-settlement-webhook",),
) -> ItemWrite:
    item = EvidenceItem(
        id=item_id,
        kind="pull_request",
        author="priya",
        timestamp=TS,
        title="Remove the Redis cache",
        body=" ".join(texts),
        url=url,
        path=path,
        references=references,
        content_hash="h",
    )
    chunks: list[EmbeddedChunk] = []
    offset = 0
    for position, text in enumerate(texts):
        chunk = Chunk(
            chunk_id=f"{item_id}#{position}",
            position=position,
            item_id=item_id,
            kind=item.kind,
            author=item.author,
            timestamp=TS,
            text=text,
            locator=SourceLocator(item_id, offset, offset + len(text), url, path),
        )
        offset += len(text) + 1
        vector = anyio.run(FakeEmbedder().embed, [text])[0]
        chunks.append(EmbeddedChunk(chunk, tuple(vector), "fake-embed-v1"))
    return ItemWrite(
        bundle_id=bundle_id,
        subject_handle="priya",
        item=item,
        signature="s",
        ingested_at=TS,
        chunks=tuple(chunks),
    )


class CountingStore(FakeEvidenceStore):
    def __init__(self, error: RecromancerError | None = None) -> None:
        super().__init__()
        self.error = error
        self.calls = 0

    async def get_item(self, bundle_id: str, item_id: str) -> Any:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return await super().get_item(bundle_id, item_id)

    async def get_chunks(self, bundle_id: str, item_id: str) -> Any:
        self.calls += 1
        return await super().get_chunks(bundle_id, item_id)


def make_client(store: FakeEvidenceStore) -> TestClient:
    app = create_app(
        readiness=FakeProbe(),
        clock=FakeClock(step=0.001),
        new_id=counter_ids(),
        evidence_store=store,
        chat_bundle_id=BUNDLE,
    )
    return TestClient(app)


def test_item_with_two_chunks_in_position_order() -> None:
    store = CountingStore()
    anyio.run(store.replace_item, write_item(BUNDLE, ITEM_ID))
    response = make_client(store).get(f"/api/evidence/{ITEM_ID}")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert set(body) == {
        "item_id",
        "kind",
        "author",
        "timestamp",
        "title",
        "body",
        "path",
        "references",
        "chunks",
    }
    assert body["timestamp"] == "2025-03-04T05:06:07Z"
    assert body["path"] == "docs/a.md"
    assert "url" not in body
    assert body["references"] == ["issue-0233-duplicate-settlement-webhook"]
    assert [c["position"] for c in body["chunks"]] == [0, 1]
    assert [c["text"] for c in body["chunks"]] == list(TEXTS)
    assert set(body["chunks"][0]) == {
        "chunk_id",
        "position",
        "start_offset",
        "end_offset",
        "text",
    }


def test_url_item_omits_path_and_empty_references() -> None:
    store = CountingStore()
    write = write_item(
        BUNDLE, ITEM_ID, url="https://example.invalid/pr", path=None, references=()
    )
    anyio.run(store.replace_item, write)
    body = make_client(store).get(f"/api/evidence/{ITEM_ID}").json()
    assert body["url"] == "https://example.invalid/pr"
    assert "path" not in body
    assert body["references"] == []


def test_missing_item_is_404_with_request_id() -> None:
    response = make_client(CountingStore()).get("/api/evidence/no-such-item")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "NOT_FOUND"
    assert body["request_id"] == response.headers["x-request-id"]


def test_item_from_another_bundle_is_404() -> None:
    store = CountingStore()
    anyio.run(store.replace_item, write_item(OTHER_BUNDLE, "other-item-0001"))
    response = make_client(store).get("/api/evidence/other-item-0001")
    assert response.status_code == 404
    assert response.json()["message"] == "Not found"
    assert "other-bundle" not in response.text


@pytest.mark.parametrize(
    "item_id",
    ["ab", "UPPER-case", "-leading", "a" * 65, "bad id", "semi;colon", "caf%C3%A9"],
)
def test_invalid_item_id_is_422_without_store_call(item_id: str) -> None:
    store = CountingStore()
    response = make_client(store).get(f"/api/evidence/{item_id}")
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert item_id not in response.text
    assert store.calls == 0


def test_store_dependency_failure_is_503() -> None:
    store = CountingStore(
        RecromancerError(ErrorCode.DEPENDENCY_UNAVAILABLE, "store unavailable")
    )
    response = make_client(store).get(f"/api/evidence/{ITEM_ID}")
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "DEPENDENCY_UNAVAILABLE"
    assert body["request_id"] == response.headers["x-request-id"]


def test_route_absent_without_store_gives_standard_404() -> None:
    app = create_app(
        readiness=FakeProbe(), clock=FakeClock(step=0.001), new_id=counter_ids()
    )
    response = TestClient(app).get(f"/api/evidence/{ITEM_ID}")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
