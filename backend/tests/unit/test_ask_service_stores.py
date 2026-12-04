"""Requirement 4.8 examples run through AskService on both real stores.

The same four examples as in `test_ask_service.py`, but against the in-memory
`FakeEvidenceStore` and `PostgresEvidenceStore` (isolated schema, skipped when no
database URL is configured). Chunks are seeded with explicit vectors and the query
embedder returns a fixed vector, so every similarity condition holds by construction.
"""

import json
import re
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from importlib.resources import files

import pytest
from psycopg_pool import ConnectionPool

from recromancer.db.evidence_store import PostgresEvidenceStore
from recromancer.db.postgres import PostgresMigrationStore
from recromancer.db.runner import discover, run
from recromancer.domain.evidence import (
    Chunk,
    EmbeddedChunk,
    EvidenceItem,
    HybridResult,
    ItemWrite,
    ScoredChunk,
    SourceLocator,
    StoredChunk,
    StoredItem,
)
from recromancer.grounding.verifier import normalise_whitespace
from recromancer.service.ask import AskResult, AskService
from recromancer.service.ports import EvidenceStore
from recromancer.service.prompting import ABSTENTION_MESSAGE
from tests.fakes import FakeChatModel, FakeClock, FakeEmbedder, FakeEvidenceStore

pytestmark = pytest.mark.anyio

DIMENSIONS = 384
BUNDLE = "ledgerline"
FLOOR = 0.5
QUESTION = "Idempotency-Key header settlement"
TEXT_LEX = "Idempotency-Key header is required on every settlement request."
TEXT_HIGH = "The cache layer was removed because invalidation caused stale reads."
TEXT_MID = "Webhook deliveries were retried after the queue migration finished."
TS = datetime(2026, 1, 1, tzinfo=UTC)


def axis(*components: tuple[int, float]) -> tuple[float, ...]:
    values = [0.0] * DIMENSIONS
    for index, weight in components:
        values[index] = weight
    return tuple(values)


QUERY = axis((0, 1.0))


class FixedEmbedder(FakeEmbedder):
    """Embeds every text as the fixed `QUERY` vector."""

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls += 1
        return [list(QUERY) for _ in texts]


class CountingStore:
    """Delegates to a real store and counts the two search calls."""

    def __init__(self, inner: EvidenceStore) -> None:
        self.inner = inner
        self.search_calls = 0
        self.hybrid_calls = 0

    async def signatures(self, bundle_id: str) -> dict[str, str]:
        return await self.inner.signatures(bundle_id)

    async def replace_item(self, write: ItemWrite) -> None:
        await self.inner.replace_item(write)

    async def get_item(self, bundle_id: str, item_id: str) -> StoredItem | None:
        return await self.inner.get_item(bundle_id, item_id)

    async def get_chunks(self, bundle_id: str, item_id: str) -> tuple[StoredChunk, ...]:
        return await self.inner.get_chunks(bundle_id, item_id)

    async def search(
        self, vector: Sequence[float], k: int, bundle_id: str, embedding_model: str
    ) -> list[ScoredChunk]:
        self.search_calls += 1
        return await self.inner.search(vector, k, bundle_id, embedding_model)

    async def search_hybrid(
        self,
        vector: Sequence[float],
        query_text: str,
        k: int,
        bundle_id: str,
        embedding_model: str,
        list_size: int,
        trigram_threshold: float,
    ) -> HybridResult:
        self.hybrid_calls += 1
        return await self.inner.search_hybrid(
            vector,
            query_text,
            k,
            bundle_id,
            embedding_model,
            list_size,
            trigram_threshold,
        )


@pytest.fixture(params=["fake", "postgres"])
def store(request: pytest.FixtureRequest) -> Iterator[EvidenceStore]:
    if request.param == "fake":
        yield FakeEvidenceStore()
        return
    url: str = request.getfixturevalue("postgres_url")
    schema: str = request.getfixturevalue("pg_schema")
    run(
        PostgresMigrationStore(url, schema=schema),
        discover(files("recromancer.db") / "migrations"),
        FakeClock(),
        lambda _message: None,
    )
    pool = ConnectionPool(
        url,
        min_size=1,
        max_size=2,
        open=True,
        kwargs={"options": f"-c search_path={schema},public"},
    )
    try:
        yield PostgresEvidenceStore(pool)
    finally:
        pool.close()


def chunk_id_of(name: str) -> str:
    return f"item-{name}#0000"


async def seed(
    store: EvidenceStore, name: str, text: str, vector: tuple[float, ...]
) -> None:
    item_id = f"item-{name}"
    url = f"https://example.invalid/{name}"
    item = EvidenceItem(
        id=item_id,
        kind="doc",
        author="priya",
        timestamp=TS,
        title=f"title {name}",
        body=text,
        url=url,
        path=None,
        references=(),
        content_hash="a" * 64,
    )
    chunk = Chunk(
        chunk_id=chunk_id_of(name),
        position=0,
        item_id=item_id,
        kind="doc",
        author="priya",
        timestamp=TS,
        text=text,
        locator=SourceLocator(item_id, 0, len(text), url, None),
    )
    await store.replace_item(
        ItemWrite(
            bundle_id=BUNDLE,
            subject_handle="priya",
            item=item,
            signature=f"sig-{name}",
            ingested_at=TS,
            chunks=(EmbeddedChunk(chunk, vector, "fake-embed-v1"),),
        )
    )


def service_for(
    store: EvidenceStore,
    chat: FakeChatModel,
    *,
    mode: str,
    floor: float = FLOOR,
    list_size: int = 20,
) -> AskService:
    assert mode in ("vector", "hybrid")
    return AskService(
        retrieval_mode="hybrid" if mode == "hybrid" else "vector",
        retrieval_list_size=list_size,
        trigram_threshold=0.3,
        embedder=FixedEmbedder(),
        store=store,
        chat_model=chat,
        bundle_id=BUNDLE,
        k=8,
        similarity_floor=floor,
        max_tokens=321,
        clock=FakeClock(),
    )


def claim_for(name: str, text: str) -> str:
    quote = normalise_whitespace(text)[:60]
    return json.dumps(
        {"claims": [{"statement": "s", "chunk_id": chunk_id_of(name), "quote": quote}]}
    )


def prompt_chunk_ids(chat: FakeChatModel) -> list[str]:
    return re.findall(r'chunk_id="([^"]+)"', chat.calls[0][1])


async def test_lexical_only_rescue_abstains_without_calling_model(
    store: EvidenceStore,
) -> None:
    await seed(store, "lex", TEXT_LEX, axis((1, 1.0)))
    await seed(store, "other", TEXT_HIGH, axis((2, 1.0)))
    direct = await store.search_hybrid(
        QUERY, QUESTION, 8, BUNDLE, "fake-embed-v1", 20, 0.3
    )
    assert chunk_id_of("lex") in [s.chunk.chunk_id for s in direct.chunks]
    assert direct.best_vector_similarity is not None
    assert direct.best_vector_similarity < FLOOR
    chat = FakeChatModel(["{}"])
    result = await service_for(store, chat, mode="hybrid").ask(QUESTION, request_id="r")
    assert result == AskResult("abstained", ABSTENTION_MESSAGE, ())
    assert chat.calls == []


async def test_best_similarity_equal_to_floor_passes_the_gate(
    store: EvidenceStore,
) -> None:
    await seed(store, "hit", TEXT_HIGH, axis((0, 1.0), (1, 1.0)))
    await seed(store, "other", TEXT_MID, axis((2, 1.0)))
    direct = await store.search_hybrid(
        QUERY, QUESTION, 8, BUNDLE, "fake-embed-v1", 20, 0.3
    )
    best = direct.best_vector_similarity
    assert best is not None and 0.0 < best < 1.0
    chat = FakeChatModel([claim_for("hit", TEXT_HIGH)])
    result = await service_for(store, chat, mode="hybrid", floor=best).ask(
        QUESTION, request_id="r"
    )
    assert result.status == "answered"
    assert len(chat.calls) == 1
    assert len(result.citations) == 1


async def test_lexical_only_hit_below_floor_stays_in_fused_order(
    store: EvidenceStore,
) -> None:
    await seed(store, "top", TEXT_HIGH, axis((0, 1.0)))
    await seed(store, "mid", TEXT_MID, axis((0, 1.0), (1, 1.0)))
    await seed(store, "lex", TEXT_LEX, axis((1, 1.0)))
    expected = await store.search_hybrid(
        QUERY, QUESTION, 8, BUNDLE, "fake-embed-v1", 2, 0.3
    )
    by_id = {s.chunk.chunk_id: s for s in expected.chunks}
    assert expected.best_vector_similarity is not None
    assert expected.best_vector_similarity >= FLOOR
    assert by_id[chunk_id_of("lex")].similarity < FLOOR
    chat = FakeChatModel(['{"claims":[]}'])
    await service_for(store, chat, mode="hybrid", list_size=2).ask(
        QUESTION, request_id="r"
    )
    assert prompt_chunk_ids(chat) == [s.chunk.chunk_id for s in expected.chunks]
    assert chunk_id_of("lex") in prompt_chunk_ids(chat)


async def test_vector_mode_equals_pre_spec_behaviour(store: EvidenceStore) -> None:
    await seed(store, "top", TEXT_HIGH, axis((0, 1.0)))
    await seed(store, "mid", TEXT_MID, axis((0, 1.0), (1, 1.0)))
    await seed(store, "lex", TEXT_LEX, axis((1, 1.0)))
    ranked = await store.search(QUERY, 8, BUNDLE, "fake-embed-v1")
    expected = [s.chunk.chunk_id for s in ranked if s.similarity >= FLOOR]
    assert expected and chunk_id_of("lex") not in expected
    counting = CountingStore(store)
    chat = FakeChatModel([claim_for("top", TEXT_HIGH)])
    result = await service_for(counting, chat, mode="vector").ask(
        QUESTION, request_id="r"
    )
    assert prompt_chunk_ids(chat) == expected
    assert result.status == "answered"
    assert counting.search_calls == 1 and counting.hybrid_calls == 0
