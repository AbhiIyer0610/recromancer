"""Postgres facts behind `search_hybrid`, in isolated schemas only.

Never writes `public`: the schema comes from the `pg_schema` fixture and pools use
`options=-c search_path=<schema>,public`.
"""

from __future__ import annotations

from collections.abc import Iterator
from importlib.resources import files
from typing import Any

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from recromancer.db.evidence_store import PostgresEvidenceStore
from recromancer.db.postgres import PostgresMigrationStore
from recromancer.db.runner import discover, run
from tests.fakes_api import FakeClock

pytestmark = pytest.mark.anyio

OCCURRED = "2026-01-02T03:04:05+00:00"
VECTOR = tuple([0.5] * 384)
VECTOR_SQL = "('[' || repeat('0.5,', 383) || '0.5]')::vector"
TEXTS = {
    "c1": "The Idempotency-Key header deduplicates retried payments.",
    "c2": "Idempotent retries are safe for payments.",
    "c3": "Completely unrelated filler about lunch menus.",
    "c4": "Use a key for each request, idempotency is optional.",
    "c5": "retry budget and backoff settings",
}
THRESHOLDS = (0.2, 0.3, 0.5, 0.8)
QUERY = "idempotncy"
HOSTILE_QUERY = '50% "idempotency key" -retry or OR \' " \\ ( ) :* <% %s'


@pytest.fixture
def seeded(postgres_url: str, pg_schema: str) -> Iterator[tuple[str, str]]:
    run(
        PostgresMigrationStore(postgres_url, schema=pg_schema),
        discover(files("recromancer.db") / "migrations"),
        FakeClock(),
        lambda _m: None,
    )
    with psycopg.connect(
        postgres_url, autocommit=True, options=f"-c search_path={pg_schema},public"
    ) as conn:
        conn.execute(
            "INSERT INTO evidence_items (bundle_id, item_id, kind, author, "
            "subject_handle, occurred_at, title, body, url, path, content_hash, "
            "ingest_signature, ingested_at) VALUES ('b1', 'i1', 'commit', 'a', 'h', "
            "%s, 't', 'b', 'https://example.test/x', NULL, 'c', 's', %s)",
            (OCCURRED, OCCURRED),
        )
        for chunk_id, text in TEXTS.items():
            conn.execute(
                "INSERT INTO evidence_chunks (bundle_id, item_id, chunk_id, position, "
                "start_offset, end_offset, text, embedding, embedding_model) "
                f"VALUES ('b1', 'i1', %s, 0, 0, 1, %s, {VECTOR_SQL}, 'm')",
                (chunk_id, text),
            )
    yield postgres_url, pg_schema


def _pool(url: str, schema: str, max_size: int = 1) -> ConnectionPool:
    return ConnectionPool(
        url,
        min_size=1,
        max_size=max_size,
        open=True,
        kwargs={"options": f"-c search_path={schema},public"},
    )


def test_operator_membership_equals_word_similarity_predicate(
    seeded: tuple[str, str],
) -> None:
    url, schema = seeded
    with _pool(url, schema) as pool, pool.connection() as conn:
        for threshold in THRESHOLDS:
            with conn.transaction():
                conn.execute(
                    "SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)",
                    (repr(threshold),),
                )
                via_operator = {
                    r[0]
                    for r in conn.execute(
                        "SELECT chunk_id FROM evidence_chunks WHERE %s <%% text",
                        (QUERY,),
                    )
                }
            via_function = {
                r[0]
                for r in conn.execute(
                    "SELECT chunk_id FROM evidence_chunks "
                    "WHERE word_similarity(%s, text) >= %s",
                    (QUERY, threshold),
                )
            }
            assert via_operator == via_function, threshold


async def test_threshold_does_not_leak_to_the_next_transaction(
    seeded: tuple[str, str],
) -> None:
    url, schema = seeded
    with _pool(url, schema, max_size=1) as pool:
        store = PostgresEvidenceStore(pool)
        await store.search_hybrid(VECTOR, QUERY, 5, "b1", "m", 20, 0.9)
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT current_setting('pg_trgm.word_similarity_threshold')"
            ).fetchone()
        assert row is not None
        assert float(row[0]) == pytest.approx(0.6)


async def test_hostile_query_text_does_not_error(seeded: tuple[str, str]) -> None:
    url, schema = seeded
    with _pool(url, schema, max_size=2) as pool:
        store = PostgresEvidenceStore(pool)
        for text in (HOSTILE_QUERY, "50%", '"unterminated', "-", "or OR"):
            result = await store.search_hybrid(VECTOR, text, 5, "b1", "m", 20, 0.3)
            assert result.best_vector_similarity is not None
            assert len(result.chunks) <= 5


def test_fixture_rows_exist(seeded: tuple[str, str]) -> None:
    url, schema = seeded
    with psycopg.connect(url, options=f"-c search_path={schema},public") as conn:
        row: Any = conn.execute("SELECT count(*) FROM evidence_chunks").fetchone()
    assert row[0] == len(TEXTS)
