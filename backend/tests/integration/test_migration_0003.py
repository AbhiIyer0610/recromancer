"""Migration 0003 (lexical indexes) against a real Postgres, in isolated schemas only.

Isolation of the ``pg_trgm`` extension: an extension is database-wide by name, but
``CREATE EXTENSION`` without a ``SCHEMA`` clause installs its objects into the first
schema of the session ``search_path``. ``PostgresMigrationStore(schema=...)`` sets
``<schema>, public``, so while ``pg_trgm`` is not installed yet the migration installs
it into the throwaway schema, and ``DROP SCHEMA ... CASCADE`` removes it afterwards.
Once ``pg_trgm`` already exists in ``public`` (after the one-off apply of task 1.3),
``IF NOT EXISTS`` skips and ``gin_trgm_ops`` and ``<%`` resolve through ``public`` on
the search path. Either way these tests never create or change anything in ``public``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import files
from typing import Any

import psycopg
import pytest

from recromancer.db.postgres import PostgresMigrationStore
from recromancer.db.runner import Migration, discover, run
from tests.fakes_api import FakeClock
from tests.pg_support import recorded_rows

FIRST = "0001_create_vector_extension.sql"
SECOND = "0002_create_evidence_tables.sql"
THIRD = "0003_add_lexical_indexes.sql"
TSV_INDEX = "evidence_chunks_text_tsv_gin"
TRGM_INDEX = "evidence_chunks_text_trgm_gin"
OCCURRED = "2026-01-02T03:04:05+00:00"
ZERO_VECTOR_SQL = "('[' || repeat('0.5,', 383) || '0.5]')::vector"

ITEM_SQL = (
    "INSERT INTO evidence_items (bundle_id, item_id, kind, author, subject_handle, "
    "occurred_at, title, body, url, path, content_hash, ingest_signature, "
    "ingested_at) VALUES ('b1', 'i1', 'commit', 'a', 'h', %s, 't', 'b', "
    "'https://example.test/x', NULL, 'c', 's', %s)"
)
SEED_SQL = (
    "INSERT INTO evidence_chunks (bundle_id, item_id, chunk_id, position, "
    "start_offset, end_offset, text, embedding, embedding_model) "
    "SELECT 'b1', 'i1', 'c' || g, g, 0, 1, 'sample filler number ' || g, "
    f"{ZERO_VECTOR_SQL}, 'm' FROM generate_series(1, %s) AS g"
)
NEEDLE_SQL = (
    "INSERT INTO evidence_chunks (bundle_id, item_id, chunk_id, position, "
    "start_offset, end_offset, text, embedding, embedding_model) "
    "VALUES ('b1', 'i1', 'needle', 0, 0, 1, %s, "
    f"{ZERO_VECTOR_SQL}, 'm')"
)
NEEDLE_TEXT = "The Idempotency-Key header deduplicates retried payments."


def _migrations() -> tuple[Migration, ...]:
    return discover(files("recromancer.db") / "migrations")


def _apply(url: str, schema: str, names: tuple[str, ...] | None = None) -> Any:
    chosen = tuple(m for m in _migrations() if names is None or m.name in names)
    return run(
        PostgresMigrationStore(url, schema=schema),
        chosen,
        FakeClock(),
        lambda _m: None,
    )


@contextmanager
def _conn(url: str, schema: str) -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(
        url, autocommit=True, options=f"-c search_path={schema},public"
    ) as conn:
        yield conn


def _seed(conn: psycopg.Connection[Any], filler_rows: int) -> None:
    conn.execute(ITEM_SQL, (OCCURRED, OCCURRED))
    conn.execute(SEED_SQL, (filler_rows,))
    conn.execute(NEEDLE_SQL, (NEEDLE_TEXT,))


def _plan(conn: psycopg.Connection[Any], query: str, params: tuple[Any, ...]) -> str:
    rows = conn.execute(f"EXPLAIN (COSTS OFF) {query}", params).fetchall()
    return "\n".join(str(r[0]) for r in rows)


def _columns(conn: psycopg.Connection[Any], schema: str) -> set[str]:
    rows = conn.execute(
        "SELECT table_name || '.' || column_name FROM information_schema.columns "
        "WHERE table_schema = %s",
        (schema,),
    ).fetchall()
    return {str(r[0]) for r in rows}


def _indexes(conn: psycopg.Connection[Any], schema: str) -> dict[str, str]:
    rows = conn.execute(
        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = %s", (schema,)
    ).fetchall()
    return {str(r[0]): str(r[1]) for r in rows}


def _extensions(conn: psycopg.Connection[Any]) -> set[str]:
    return {str(r[0]) for r in conn.execute("SELECT extname FROM pg_extension")}


@pytest.fixture
def migrated(postgres_url: str, pg_schema: str) -> Iterator[tuple[str, str]]:
    _apply(postgres_url, pg_schema)
    yield postgres_url, pg_schema


def test_extensions_are_available_and_pg_trgm_is_installed(
    migrated: tuple[str, str],
) -> None:
    with _conn(*migrated) as conn:
        available = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM pg_available_extensions "
                "WHERE name IN ('vector', 'pg_trgm')"
            )
        }
        installed = _extensions(conn)
    assert available == {"vector", "pg_trgm"}
    assert "pg_trgm" in installed


def test_reapplying_changes_nothing_and_raises_no_error(
    migrated: tuple[str, str],
) -> None:
    url, schema = migrated
    before = recorded_rows(url, schema)
    with _conn(url, schema) as conn:
        columns, indexes = _columns(conn, schema), _indexes(conn, schema)
    report = _apply(url, schema)
    assert report.applied == ()
    assert report.skipped == (FIRST, SECOND, THIRD)
    assert recorded_rows(url, schema) == before
    with _conn(url, schema) as conn:
        assert _columns(conn, schema) == columns
        assert _indexes(conn, schema) == indexes


def test_rows_inserted_before_the_migration_are_found_without_reingestion(
    postgres_url: str, pg_schema: str
) -> None:
    _apply(postgres_url, pg_schema, (FIRST, SECOND))
    with _conn(postgres_url, pg_schema) as conn:
        _seed(conn, 5)
        columns_before = _columns(conn, pg_schema)
        indexes_before = _indexes(conn, pg_schema)
        extensions_before = _extensions(conn)
        text_before = conn.execute(
            "SELECT chunk_id, text FROM evidence_chunks ORDER BY chunk_id"
        ).fetchall()
    assert _apply(postgres_url, pg_schema).applied == (THIRD,)
    with _conn(postgres_url, pg_schema) as conn:
        assert _columns(conn, pg_schema) == columns_before | {
            "evidence_chunks.text_tsv"
        }
        indexes_after = _indexes(conn, pg_schema)
        assert set(indexes_after) == set(indexes_before) | {TSV_INDEX, TRGM_INDEX}
        for name, definition in indexes_before.items():
            assert indexes_after[name] == definition
        assert extensions_before <= _extensions(conn)
        assert (
            conn.execute(
                "SELECT chunk_id, text FROM evidence_chunks ORDER BY chunk_id"
            ).fetchall()
            == text_before
        )
        full_text = conn.execute(
            "SELECT chunk_id FROM evidence_chunks "
            "WHERE text_tsv @@ websearch_to_tsquery('english', %s)",
            ("idempotency key",),
        ).fetchall()
        trigram = conn.execute(
            "SELECT chunk_id FROM evidence_chunks WHERE %s <%% text",
            ("idempotncy",),
        ).fetchall()
    assert [r[0] for r in full_text] == ["needle"]
    assert [r[0] for r in trigram] == ["needle"]


def test_explain_shows_the_full_text_gin_index_can_be_used(
    migrated: tuple[str, str],
) -> None:
    with _conn(*migrated) as conn:
        _seed(conn, 300)
        conn.execute("ANALYZE evidence_chunks")
        with conn.transaction():
            conn.execute("SET LOCAL enable_seqscan = off")
            plan = _plan(
                conn,
                "SELECT chunk_id FROM evidence_chunks "
                "WHERE text_tsv @@ websearch_to_tsquery('english', %s)",
                ("idempotency",),
            )
    assert f"Bitmap Index Scan on {TSV_INDEX}" in plan


def test_explain_shows_the_trigram_gin_index_is_used_only_by_the_operator(
    migrated: tuple[str, str],
) -> None:
    with _conn(*migrated) as conn:
        _seed(conn, 300)
        conn.execute("ANALYZE evidence_chunks")
        with conn.transaction():
            conn.execute("SET LOCAL enable_seqscan = off")
            conn.execute(
                "SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)",
                ("0.3",),
            )
            operator_plan = _plan(
                conn,
                "SELECT chunk_id FROM evidence_chunks WHERE %s <%% text",
                ("idempotncy",),
            )
            function_plan = _plan(
                conn,
                "SELECT chunk_id FROM evidence_chunks "
                "WHERE word_similarity(%s, text) >= 0.3",
                ("idempotncy",),
            )
    assert f"Bitmap Index Scan on {TRGM_INDEX}" in operator_plan
    assert TRGM_INDEX not in function_plan


def test_threshold_set_before_the_library_loads_is_honoured_and_reverts(
    migrated: tuple[str, str],
) -> None:
    """A fresh session has not loaded ``pg_trgm``, so the GUC is only a placeholder."""
    with _conn(*migrated) as conn:
        _seed(conn, 5)
        with conn.transaction():
            conn.execute(
                "SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)",
                ("0.99",),
            )
            strict = conn.execute(
                "SELECT chunk_id FROM evidence_chunks WHERE %s <%% text",
                ("idempotncy",),
            ).fetchall()
        with conn.transaction():
            conn.execute(
                "SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)",
                ("0.3",),
            )
            loose = conn.execute(
                "SELECT chunk_id FROM evidence_chunks WHERE %s <%% text",
                ("idempotncy",),
            ).fetchall()
        after = conn.execute(
            "SELECT current_setting('pg_trgm.word_similarity_threshold')"
        ).fetchone()
    assert strict == []
    assert [r[0] for r in loose] == ["needle"]
    assert after is not None and float(after[0]) == pytest.approx(0.6)


def test_set_config_threshold_is_transaction_local(migrated: tuple[str, str]) -> None:
    with _conn(*migrated) as conn:
        conn.execute("SELECT word_similarity('a', 'a')")  # loads the library
        default = conn.execute(
            "SELECT current_setting('pg_trgm.word_similarity_threshold')"
        ).fetchone()
        with conn.transaction():
            inside = conn.execute(
                "SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)",
                ("0.9",),
            ).fetchone()
        after = conn.execute(
            "SELECT current_setting('pg_trgm.word_similarity_threshold')"
        ).fetchone()
    assert default is not None and after is not None and inside is not None
    assert float(inside[0]) == pytest.approx(0.9)
    assert float(default[0]) == pytest.approx(0.6)
    assert after[0] == default[0]


def test_operator_matches_a_row_whose_word_similarity_equals_the_threshold(
    migrated: tuple[str, str],
) -> None:
    """``<%`` is ``>=``: word_similarity('word', 'two words') is exactly 0.8."""
    with _conn(*migrated) as conn:
        conn.execute(ITEM_SQL, (OCCURRED, OCCURRED))
        conn.execute(NEEDLE_SQL, ("two words",))
        with conn.transaction():
            conn.execute("SET LOCAL enable_seqscan = off")
            found: dict[str, list[Any]] = {}
            for threshold in ("0.8", "0.81"):
                conn.execute(
                    "SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)",
                    (threshold,),
                )
                found[threshold] = conn.execute(
                    "SELECT chunk_id FROM evidence_chunks WHERE %s <%% text", ("word",)
                ).fetchall()
    assert [r[0] for r in found["0.8"]] == ["needle"]
    assert found["0.81"] == []


def test_list_ctes_over_the_table_keep_both_gin_indexes_usable(
    migrated: tuple[str, str],
) -> None:
    query = (
        "WITH ft AS (SELECT chunk_id FROM evidence_chunks c "
        "WHERE c.workspace_id = 'default' AND c.bundle_id = 'b1' "
        "AND c.text_tsv @@ websearch_to_tsquery('english', %s) "
        'ORDER BY c.chunk_id COLLATE "C" LIMIT 20), '
        "tg AS (SELECT chunk_id FROM evidence_chunks c "
        "WHERE c.workspace_id = 'default' AND c.bundle_id = 'b1' "
        "AND %s <%% c.text "
        'ORDER BY word_similarity(%s, c.text) DESC, c.chunk_id COLLATE "C" LIMIT 20) '
        "SELECT chunk_id FROM ft UNION SELECT chunk_id FROM tg"
    )
    with _conn(*migrated) as conn:
        _seed(conn, 5000)
        conn.execute("ANALYZE evidence_chunks")
        with conn.transaction():
            conn.execute("SET LOCAL enable_seqscan = off")
            plan = _plan(conn, query, ("idempotency", "idempotncy", "idempotncy"))
    assert f"Bitmap Index Scan on {TSV_INDEX}" in plan
    assert f"Bitmap Index Scan on {TRGM_INDEX}" in plan


def test_0003_bytes_have_no_bom_no_cr_and_end_with_newline() -> None:
    data = (files("recromancer.db") / "migrations" / THIRD).read_bytes()
    assert not data.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in data
    assert data.endswith(b"\n")
