"""One EvidenceStore contract suite run against the fake and the Postgres store."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.resources import files
from typing import Any

import pytest
from psycopg_pool import ConnectionPool

from recromancer.db.evidence_store import PostgresEvidenceStore
from recromancer.db.postgres import PostgresMigrationStore
from recromancer.db.runner import discover, run
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import (
    Chunk,
    EmbeddedChunk,
    EvidenceItem,
    ItemWrite,
    SourceLocator,
    StoredChunk,
)
from recromancer.service.ports import EvidenceStore
from tests.fakes import FakeEvidenceStore, cosine_similarity
from tests.fakes_api import FakeClock

pytestmark = pytest.mark.anyio

DIMENSIONS = 384
BUNDLE = "bundle-a"
ITEM = "item-1"
T0 = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
T1 = datetime(2026, 2, 3, 4, 5, 6, tzinfo=UTC)


@dataclass
class Backend:
    kind: str
    store: EvidenceStore
    other_workspace: Callable[[], EvidenceStore]
    break_next_write: Callable[[], None]


def _vector(seed: int) -> tuple[float, ...]:
    return tuple(
        0.001 + ((seed * 31 + i * 7) % 997) / 1000.0 for i in range(DIMENSIONS)
    )


def _item(item_id: str = ITEM, title: str = "title") -> EvidenceItem:
    return EvidenceItem(
        id=item_id,
        kind="commit",
        author="priya-raman",
        timestamp=T0,
        title=title,
        body="body text",
        url="https://example.invalid/ledgerline/x",
        path=None,
        references=("ref-1", "ref-2"),
        content_hash="a" * 64,
    )


def _chunk(item: EvidenceItem, position: int, chunk_id: str | None = None) -> Chunk:
    start = position * 10
    return Chunk(
        chunk_id=chunk_id or f"{item.id}#{position:04d}",
        position=position,
        item_id=item.id,
        kind=item.kind,
        author=item.author,
        timestamp=item.timestamp,
        text=f"chunk text {position}",
        locator=SourceLocator(
            item_id=item.id,
            start_offset=start,
            end_offset=start + 10,
            url=item.url,
            path=item.path,
        ),
    )


def _write(
    count: int,
    *,
    bundle: str = BUNDLE,
    item_id: str = ITEM,
    signature: str = "sig-1",
    title: str = "title",
    ingested_at: datetime = T1,
    seed: int = 1,
) -> ItemWrite:
    item = _item(item_id, title)
    return ItemWrite(
        bundle_id=bundle,
        subject_handle="priya-raman",
        item=item,
        signature=signature,
        ingested_at=ingested_at,
        chunks=tuple(
            EmbeddedChunk(_chunk(item, i), _vector(seed + i), "model-x")
            for i in range(count)
        ),
    )


async def _assert_matches(
    store: EvidenceStore, write: ItemWrite, bundle: str | None = None
) -> None:
    bundle_id = bundle or write.bundle_id
    assert (await store.signatures(bundle_id))[write.item.id] == write.signature
    stored = await store.get_item(bundle_id, write.item.id)
    assert stored is not None
    assert stored.item == write.item
    assert stored.subject_handle == write.subject_handle
    assert stored.signature == write.signature
    assert stored.ingested_at == write.ingested_at
    assert stored.ingested_at.utcoffset() == UTC.utcoffset(None)
    assert stored.item.timestamp.utcoffset() == UTC.utcoffset(None)
    chunks = await store.get_chunks(bundle_id, write.item.id)
    assert [c.chunk for c in chunks] == [e.chunk for e in write.chunks]
    assert [c.embedding_model for c in chunks] == [e.model_id for e in write.chunks]
    for got, want in zip(chunks, write.chunks, strict=True):
        assert got.bundle_id == bundle_id
        assert got.vector == pytest.approx(want.vector, rel=1e-6)


@pytest.fixture(params=["fake", "postgres"])
def backend(request: pytest.FixtureRequest) -> Iterator[Backend]:
    if request.param == "fake":
        shared: dict[str, Any] = {"items": {}, "chunks": {}}
        fake = FakeEvidenceStore(shared=shared)

        def inject_failure() -> None:
            fake._fail_on_item_ids = frozenset({ITEM})

        def other_fake() -> EvidenceStore:
            return FakeEvidenceStore(workspace_id="other", shared=shared)

        yield Backend("fake", fake, other_fake, inject_failure)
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
        yield Backend(
            "postgres",
            PostgresEvidenceStore(pool),
            lambda: PostgresEvidenceStore(pool, workspace_id="other"),
            lambda: None,
        )
    finally:
        pool.close()


async def test_empty_bundle_has_no_signatures(backend: Backend) -> None:
    assert await backend.store.signatures(BUNDLE) == {}
    assert await backend.store.get_item(BUNDLE, ITEM) is None
    assert await backend.store.get_chunks(BUNDLE, ITEM) == ()


async def test_replace_then_reads_agree(backend: Backend) -> None:
    write = _write(3)
    await backend.store.replace_item(write)
    await _assert_matches(backend.store, write)
    assert await backend.store.signatures(BUNDLE) == {ITEM: "sig-1"}


async def test_replacing_with_fewer_chunks_keeps_only_new_chunks(
    backend: Backend,
) -> None:
    await backend.store.replace_item(_write(3))
    smaller = _write(1, signature="sig-2", title="new title", seed=50)
    await backend.store.replace_item(smaller)
    chunks: tuple[StoredChunk, ...] = await backend.store.get_chunks(BUNDLE, ITEM)
    assert [c.chunk.chunk_id for c in chunks] == [f"{ITEM}#0000"]
    await _assert_matches(backend.store, smaller)


async def test_wrong_vector_length_raises_and_keeps_old_state(
    backend: Backend,
) -> None:
    old = _write(2)
    await backend.store.replace_item(old)
    bad_item = _item(title="changed")
    bad = ItemWrite(
        bundle_id=BUNDLE,
        subject_handle="priya-raman",
        item=bad_item,
        signature="sig-bad",
        ingested_at=T1,
        chunks=(EmbeddedChunk(_chunk(bad_item, 0), (1.0, 2.0), "model-x"),),
    )
    with pytest.raises(RecromancerError):
        await backend.store.replace_item(bad)
    await _assert_matches(backend.store, old)


async def test_failure_after_delete_keeps_old_state(backend: Backend) -> None:
    old = _write(2)
    await backend.store.replace_item(old)
    item = _item(title="changed")
    # Postgres: a duplicate chunk id makes the database reject the batch after
    # the upsert and the delete. Fake: the injected item failure.
    bad = ItemWrite(
        bundle_id=BUNDLE,
        subject_handle="priya-raman",
        item=item,
        signature="sig-bad",
        ingested_at=T1,
        chunks=(
            EmbeddedChunk(_chunk(item, 0, "dup"), _vector(7), "model-x"),
            EmbeddedChunk(_chunk(item, 1, "dup"), _vector(8), "model-x"),
        ),
    )
    backend.break_next_write()
    with pytest.raises(RecromancerError) as info:
        await backend.store.replace_item(bad)
    assert info.value.code is ErrorCode.DEPENDENCY_UNAVAILABLE
    await _assert_matches(backend.store, old)


async def test_same_item_id_in_two_bundles_does_not_interfere(
    backend: Backend,
) -> None:
    first = _write(2, bundle="bundle-a", signature="sig-a", seed=1)
    second = _write(1, bundle="bundle-b", signature="sig-b", title="other", seed=90)
    await backend.store.replace_item(first)
    await backend.store.replace_item(second)
    await _assert_matches(backend.store, first)
    await _assert_matches(backend.store, second)
    replaced = _write(3, bundle="bundle-b", signature="sig-b2", seed=120)
    await backend.store.replace_item(replaced)
    await _assert_matches(backend.store, first)
    await _assert_matches(backend.store, replaced)


async def test_other_workspace_sees_nothing(backend: Backend) -> None:
    other = backend.other_workspace()
    write = _write(2)
    await backend.store.replace_item(write)
    assert await other.signatures(BUNDLE) == {}
    assert await other.get_item(BUNDLE, ITEM) is None
    assert await other.get_chunks(BUNDLE, ITEM) == ()
    await _assert_matches(backend.store, write)


# --- search (grounded-chat task 1.3) -------------------------------------------------

MODEL = "model-x"


def _axis(index: int, weight: float = 1.0) -> tuple[float, ...]:
    """Unit-ish vector: `weight` on `index`, 1.0 on component 0 when index != 0."""
    values = [0.0] * DIMENSIONS
    values[index] = weight
    if index != 0:
        values[0] = 1.0
    return tuple(values)


def _write_one(
    item_id: str,
    vector: tuple[float, ...],
    *,
    bundle: str = BUNDLE,
    model: str = MODEL,
    title: str | None = None,
    text: str | None = None,
) -> ItemWrite:
    item = _item(item_id, title or f"title of {item_id}")
    chunk = _chunk(item, 0)
    if text is not None:
        chunk = Chunk(
            chunk_id=chunk.chunk_id,
            position=chunk.position,
            item_id=chunk.item_id,
            kind=chunk.kind,
            author=chunk.author,
            timestamp=chunk.timestamp,
            text=text,
            locator=chunk.locator,
        )
    return ItemWrite(
        bundle_id=bundle,
        subject_handle="priya-raman",
        item=item,
        signature="sig",
        ingested_at=T1,
        chunks=(EmbeddedChunk(chunk, vector, model),),
    )


async def test_search_returns_joined_fields(backend: Backend) -> None:
    write = _write_one("item-a", _axis(0), title="Joined title")
    await backend.store.replace_item(write)
    results = await backend.store.search(_axis(0), 8, BUNDLE, MODEL)
    assert len(results) == 1
    got = results[0]
    assert got.chunk == write.chunks[0].chunk
    assert got.bundle_id == BUNDLE
    assert got.embedding_model == MODEL
    assert got.title == "Joined title"
    assert got.similarity == pytest.approx(1.0, abs=1e-6)
    assert -1.0 <= got.similarity <= 1.0


async def test_search_orders_by_similarity_then_chunk_id_and_limits(
    backend: Backend,
) -> None:
    # Three identical vectors force ties; ids are written out of order.
    for item_id in ("item-c", "item-a", "item-b"):
        await backend.store.replace_item(_write_one(item_id, _axis(0)))
    await backend.store.replace_item(_write_one("item-d", _axis(1)))
    await backend.store.replace_item(_write_one("item-e", _axis(2, 5.0)))
    full = await backend.store.search(_axis(0), 50, BUNDLE, MODEL)
    assert [s.chunk.item_id for s in full[:3]] == ["item-a", "item-b", "item-c"]
    keys = [(-s.similarity, s.chunk.chunk_id) for s in full]
    assert keys == sorted(keys)
    assert len(full) == 5
    for k in (1, 2, 4):
        limited = await backend.store.search(_axis(0), k, BUNDLE, MODEL)
        assert len(limited) == k
        assert limited == full[:k]


async def test_search_filters_by_bundle_and_model(backend: Backend) -> None:
    await backend.store.replace_item(_write_one("item-a", _axis(0)))
    await backend.store.replace_item(_write_one("item-b", _axis(0), bundle="bundle-b"))
    await backend.store.replace_item(_write_one("item-c", _axis(0), model="model-y"))
    found = await backend.store.search(_axis(0), 8, BUNDLE, MODEL)
    assert [s.chunk.item_id for s in found] == ["item-a"]
    found_b = await backend.store.search(_axis(0), 8, "bundle-b", MODEL)
    assert [s.chunk.item_id for s in found_b] == ["item-b"]
    found_y = await backend.store.search(_axis(0), 8, BUNDLE, "model-y")
    assert [s.chunk.item_id for s in found_y] == ["item-c"]


@pytest.mark.parametrize("bad_k", [True, False, 0, -1, 51, 1.0, "8", None], ids=repr)
async def test_search_rejects_invalid_k(backend: Backend, bad_k: Any) -> None:
    await backend.store.replace_item(_write_one("item-a", _axis(0)))
    with pytest.raises(RecromancerError) as info:
        await backend.store.search(_axis(0), bad_k, BUNDLE, MODEL)
    assert info.value.code is ErrorCode.VALIDATION_ERROR
    assert "k" in info.value.message


@pytest.mark.parametrize(
    ("vector", "field"),
    [
        ((1.0,) * (DIMENSIONS - 1), "dimensions"),
        ((1.0,) * (DIMENSIONS + 1), "dimensions"),
        ((float("nan"),) + (1.0,) * (DIMENSIONS - 1), "finite"),
        ((float("inf"),) + (1.0,) * (DIMENSIONS - 1), "finite"),
        ((-float("inf"),) + (1.0,) * (DIMENSIONS - 1), "finite"),
        ((0.0,) * DIMENSIONS, "non-zero"),
    ],
    ids=["short", "long", "nan", "inf", "-inf", "zero"],
)
async def test_search_rejects_invalid_vector(
    backend: Backend, vector: tuple[float, ...], field: str
) -> None:
    await backend.store.replace_item(_write_one("item-a", _axis(0)))
    with pytest.raises(RecromancerError) as info:
        await backend.store.search(vector, 8, BUNDLE, MODEL)
    # A validation error (not DEPENDENCY_UNAVAILABLE) proves no query was run.
    assert info.value.code is ErrorCode.VALIDATION_ERROR
    assert field in info.value.message


async def test_search_with_no_matches_returns_empty_list(backend: Backend) -> None:
    assert await backend.store.search(_axis(0), 8, BUNDLE, MODEL) == []
    await backend.store.replace_item(_write_one("item-a", _axis(0)))
    assert await backend.store.search(_axis(0), 8, "no-such-bundle", MODEL) == []
    assert await backend.store.search(_axis(0), 8, BUNDLE, "no-such-model") == []


async def test_search_similarity_matches_brute_force_cosine(backend: Backend) -> None:
    vectors = {f"item-{i}": _vector(i * 13 + 1) for i in range(6)}
    for item_id, vec in vectors.items():
        await backend.store.replace_item(_write_one(item_id, vec))
    query = _vector(5)
    results = await backend.store.search(query, 50, BUNDLE, MODEL)
    assert len(results) == len(vectors)
    for scored in results:
        expected = cosine_similarity(query, vectors[scored.chunk.item_id])
        assert scored.similarity == pytest.approx(expected, abs=1e-6)


async def test_search_never_returns_out_of_scope_chunks(backend: Backend) -> None:
    other = backend.other_workspace()
    query = _axis(0)
    await backend.store.replace_item(_write_one("in-scope", query))
    # Each out-of-scope chunk has similarity 1.0 to the query.
    await other.replace_item(_write_one("other-ws", query))
    await backend.store.replace_item(_write_one("other-bundle", query, bundle="b-2"))
    await backend.store.replace_item(_write_one("other-model", query, model="m-2"))
    results = await backend.store.search(query, 50, BUNDLE, MODEL)
    assert [s.chunk.item_id for s in results] == ["in-scope"]
    assert [s.chunk.item_id for s in await other.search(query, 50, BUNDLE, MODEL)] == [
        "other-ws"
    ]


async def test_search_errors_do_not_leak_vector_or_text(backend: Backend) -> None:
    secret_text = "SECRET-CHUNK-TEXT-9271"
    await backend.store.replace_item(_write_one("item-a", _axis(0), text=secret_text))
    bad = (0.123456789,) * (DIMENSIONS - 1)
    with pytest.raises(RecromancerError) as info:
        await backend.store.search(bad, 8, BUNDLE, MODEL)
    assert "0.123456" not in info.value.message
    assert secret_text not in info.value.message


# --- search_hybrid (hybrid-retrieval task 1.4) ---------------------------------------
# These cases run on the fake and, with a database URL, on Postgres.
# Only unambiguous lexical inputs are used: the query word is either present verbatim
# or wholly absent, and no assertion compares a lexical score across stores (3.8).

QUERY_TEXT = "idempotency"
LEXICAL_HIT = "the idempotency key header"
LEXICAL_MISS = "nothing relevant here"
SECOND_MISS = "zzz qqq"


@pytest.fixture
def hybrid_backend(backend: Backend) -> Backend:
    return backend


async def _seed_three(store: EvidenceStore) -> None:
    # Vector similarity to _axis(0): item-b 1.0, item-a ~0.707, item-c ~0.196.
    await store.replace_item(_write_one("item-a", _axis(1), text=LEXICAL_HIT))
    await store.replace_item(_write_one("item-b", _axis(0), text=LEXICAL_MISS))
    await store.replace_item(_write_one("item-c", _axis(2, 5.0), text=SECOND_MISS))


async def test_hybrid_returns_fields_and_fused_order(hybrid_backend: Backend) -> None:
    store = hybrid_backend.store
    await _seed_three(store)
    result = await store.search_hybrid(_axis(0), QUERY_TEXT, 8, BUNDLE, MODEL, 20, 0.3)
    # item-a is in all three lists, item-b only first in the vector list.
    assert [s.chunk.item_id for s in result.chunks] == ["item-a", "item-b", "item-c"]
    first = result.chunks[0]
    assert first.bundle_id == BUNDLE
    assert first.embedding_model == MODEL
    assert first.title == "title of item-a"
    assert first.chunk.text == LEXICAL_HIT
    assert first.similarity == pytest.approx(
        cosine_similarity(_axis(0), _axis(1)), abs=1e-6
    )
    assert all(-1.0 <= s.similarity <= 1.0 for s in result.chunks)
    assert result.best_vector_similarity == pytest.approx(1.0, abs=1e-6)
    for k in (1, 2):
        limited = await store.search_hybrid(
            _axis(0), QUERY_TEXT, k, BUNDLE, MODEL, 20, 0.3
        )
        assert len(limited.chunks) == k
        assert limited.chunks == result.chunks[:k]


async def test_hybrid_lexical_only_hit_carries_true_cosine_similarity(
    hybrid_backend: Backend,
) -> None:
    store = hybrid_backend.store
    await _seed_three(store)
    # list_size 1: the vector list is only item-b, so item-a is a Lexical_Only_Hit.
    result = await store.search_hybrid(_axis(0), QUERY_TEXT, 8, BUNDLE, MODEL, 1, 0.3)
    by_item = {s.chunk.item_id: s for s in result.chunks}
    assert set(by_item) == {"item-a", "item-b"}
    assert by_item["item-a"].similarity == pytest.approx(
        cosine_similarity(_axis(0), _axis(1)), abs=1e-6
    )
    assert by_item["item-b"].similarity == pytest.approx(1.0, abs=1e-6)
    assert result.best_vector_similarity == pytest.approx(1.0, abs=1e-6)


async def test_hybrid_best_vector_similarity_is_of_the_bounded_vector_list(
    hybrid_backend: Backend,
) -> None:
    store = hybrid_backend.store
    await _seed_three(store)
    # Query axis(1): item-a is the best vector match and a lexical hit too.
    result = await store.search_hybrid(_axis(1), QUERY_TEXT, 1, BUNDLE, MODEL, 1, 0.3)
    assert [s.chunk.item_id for s in result.chunks] == ["item-a"]
    assert result.best_vector_similarity == pytest.approx(1.0, abs=1e-6)


async def test_hybrid_never_returns_out_of_scope_chunks(
    hybrid_backend: Backend,
) -> None:
    store = hybrid_backend.store
    other = hybrid_backend.other_workspace()
    query = _axis(0)
    await store.replace_item(_write_one("in-scope", query, text=QUERY_TEXT))
    # Each out-of-scope chunk has the query's text and the query's vector.
    await other.replace_item(_write_one("other-ws", query, text=QUERY_TEXT))
    await store.replace_item(
        _write_one("other-bundle", query, bundle="b-2", text=QUERY_TEXT)
    )
    await store.replace_item(
        _write_one("other-model", query, model="m-2", text=QUERY_TEXT)
    )
    result = await store.search_hybrid(query, QUERY_TEXT, 50, BUNDLE, MODEL, 200, 0.3)
    assert [s.chunk.item_id for s in result.chunks] == ["in-scope"]
    other_result = await other.search_hybrid(
        query, QUERY_TEXT, 50, BUNDLE, MODEL, 200, 0.3
    )
    assert [s.chunk.item_id for s in other_result.chunks] == ["other-ws"]


async def test_hybrid_with_no_matches_returns_empty_result(
    hybrid_backend: Backend,
) -> None:
    store = hybrid_backend.store
    empty = await store.search_hybrid(_axis(0), QUERY_TEXT, 8, BUNDLE, MODEL, 20, 0.3)
    assert empty.chunks == ()
    assert empty.best_vector_similarity is None
    await store.replace_item(_write_one("item-a", _axis(0), text=LEXICAL_HIT))
    for bundle, model in (("no-such-bundle", MODEL), (BUNDLE, "no-such-model")):
        result = await store.search_hybrid(
            _axis(0), QUERY_TEXT, 8, bundle, model, 20, 0.3
        )
        assert result.chunks == ()
        assert result.best_vector_similarity is None


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"k": True}, "k"),
        ({"k": 0}, "k"),
        ({"k": 51}, "k"),
        ({"list_size": 0}, "list_size"),
        ({"list_size": 201}, "list_size"),
        ({"list_size": True}, "list_size"),
        ({"trigram_threshold": -0.1}, "trigram_threshold"),
        ({"trigram_threshold": 1.1}, "trigram_threshold"),
        ({"trigram_threshold": float("nan")}, "trigram_threshold"),
        ({"trigram_threshold": True}, "trigram_threshold"),
        ({"query_text": ""}, "query_text"),
        ({"query_text": "  \t "}, "query_text"),
        ({"vector": (1.0,) * (DIMENSIONS - 1)}, "dimensions"),
        ({"vector": (0.0,) * DIMENSIONS}, "non-zero"),
    ],
    ids=repr,
)
async def test_hybrid_rejects_invalid_input(
    hybrid_backend: Backend, overrides: dict[str, Any], field: str
) -> None:
    await hybrid_backend.store.replace_item(_write_one("item-a", _axis(0)))
    args: dict[str, Any] = {
        "vector": _axis(0),
        "query_text": QUERY_TEXT,
        "k": 8,
        "bundle_id": BUNDLE,
        "embedding_model": MODEL,
        "list_size": 20,
        "trigram_threshold": 0.3,
    }
    args.update(overrides)
    with pytest.raises(RecromancerError) as info:
        await hybrid_backend.store.search_hybrid(**args)
    # VALIDATION_ERROR (not DEPENDENCY_UNAVAILABLE) proves no query was run.
    assert info.value.code is ErrorCode.VALIDATION_ERROR
    assert field in info.value.message


async def test_hybrid_errors_do_not_leak_vector_or_text(
    hybrid_backend: Backend,
) -> None:
    secret_text = "SECRET-CHUNK-TEXT-9271"
    secret_query = "SECRET-QUERY-TEXT-5512"
    await hybrid_backend.store.replace_item(
        _write_one("item-a", _axis(0), text=secret_text)
    )
    bad = (0.123456789,) * (DIMENSIONS - 1)
    with pytest.raises(RecromancerError) as info:
        await hybrid_backend.store.search_hybrid(
            bad, secret_query, 8, BUNDLE, MODEL, 20, 0.3
        )
    for forbidden in ("0.123456", secret_text, secret_query):
        assert forbidden not in info.value.message
