"""Postgres `EvidenceStore`: atomic per-item replace and reads, scoped by workspace.

Sync psycopg through `anyio.to_thread` (see `db.postgres`). The store never sets
`search_path`; the pool decides it (tests pass `options=-c search_path=...`). Driver
errors are reduced to class name and SQLSTATE so no conninfo or text can leak.
"""

import math
from collections.abc import Callable, Sequence
from datetime import UTC
from typing import Any, TypeVar

import anyio.to_thread
from psycopg_pool import ConnectionPool

from recromancer.db.postgres import _DRIVER_ERRORS, _safe_message
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import (
    DEFAULT_WORKSPACE_ID,
    Chunk,
    EvidenceItem,
    HybridResult,
    ItemKind,
    ItemWrite,
    ScoredChunk,
    SourceLocator,
    StoredChunk,
    StoredItem,
)
from recromancer.grounding.fusion import fuse

__all__ = ["EMBEDDING_DIMENSIONS", "PostgresEvidenceStore"]

EMBEDDING_DIMENSIONS = 384
MAX_SEARCH_K = 50

_T = TypeVar("_T")

_SIGNATURES_SQL = (
    "SELECT item_id, ingest_signature FROM evidence_items "
    "WHERE workspace_id = %s AND bundle_id = %s"
)
_UPSERT_ITEM_SQL = (
    "INSERT INTO evidence_items (workspace_id, bundle_id, item_id, kind, author, "
    "subject_handle, occurred_at, title, body, url, path, references_ids, "
    "content_hash, ingest_signature, ingested_at) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (workspace_id, bundle_id, item_id) DO UPDATE SET "
    "kind = EXCLUDED.kind, author = EXCLUDED.author, "
    "subject_handle = EXCLUDED.subject_handle, occurred_at = EXCLUDED.occurred_at, "
    "title = EXCLUDED.title, body = EXCLUDED.body, url = EXCLUDED.url, "
    "path = EXCLUDED.path, references_ids = EXCLUDED.references_ids, "
    "content_hash = EXCLUDED.content_hash, "
    "ingest_signature = EXCLUDED.ingest_signature, "
    "ingested_at = EXCLUDED.ingested_at"
)
_DELETE_CHUNKS_SQL = (
    "DELETE FROM evidence_chunks "
    "WHERE workspace_id = %s AND bundle_id = %s AND item_id = %s"
)
_INSERT_CHUNK_SQL = (
    "INSERT INTO evidence_chunks (workspace_id, bundle_id, item_id, chunk_id, "
    "position, start_offset, end_offset, text, embedding, embedding_model) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector, %s)"
)
_GET_ITEM_SQL = (
    "SELECT subject_handle, kind, author, occurred_at, title, body, url, path, "
    "references_ids, content_hash, ingest_signature, ingested_at "
    "FROM evidence_items WHERE workspace_id = %s AND bundle_id = %s AND item_id = %s"
)
_GET_CHUNKS_SQL = (
    "SELECT c.chunk_id, c.position, c.start_offset, c.end_offset, c.text, "
    "c.embedding::text, c.embedding_model, i.kind, i.author, i.occurred_at, "
    "i.url, i.path "
    "FROM evidence_chunks c JOIN evidence_items i "
    "ON i.workspace_id = c.workspace_id AND i.bundle_id = c.bundle_id "
    "AND i.item_id = c.item_id "
    "WHERE c.workspace_id = %s AND c.bundle_id = %s AND c.item_id = %s "
    "ORDER BY c.position"
)


_SEARCH_SQL = (
    "SELECT c.chunk_id, c.position, c.start_offset, c.end_offset, c.text, "
    "c.embedding_model, i.kind, i.author, i.occurred_at, i.title, i.url, i.path, "
    "c.item_id, 1 - (c.embedding <=> %(vector)s::vector) AS similarity "
    "FROM evidence_chunks c JOIN evidence_items i "
    "ON i.workspace_id = c.workspace_id AND i.bundle_id = c.bundle_id "
    "AND i.item_id = c.item_id "
    "WHERE c.workspace_id = %(workspace_id)s AND c.bundle_id = %(bundle_id)s "
    "AND c.embedding_model = %(embedding_model)s "
    'ORDER BY c.embedding <=> %(vector)s::vector ASC, c.chunk_id COLLATE "C" ASC '
    "LIMIT %(k)s"
)


MAX_LIST_SIZE = 200

# Each list CTE reads evidence_chunks directly (no shared scope CTE, which would be
# materialised and hide the GIN indexes). `<%%` is psycopg's escape for `<%`.
_SCOPE = (
    "c.workspace_id = %(workspace_id)s AND c.bundle_id = %(bundle_id)s "
    "AND c.embedding_model = %(embedding_model)s"
)
_SEARCH_HYBRID_SQL = f"""
WITH vector_list AS (
    SELECT c.chunk_id,
           row_number() OVER (
               ORDER BY c.embedding <=> %(vector)s::vector ASC,
                        c.chunk_id COLLATE "C" ASC
           ) AS rank
    FROM evidence_chunks c
    WHERE {_SCOPE}
    ORDER BY c.embedding <=> %(vector)s::vector ASC, c.chunk_id COLLATE "C" ASC
    LIMIT %(list_size)s
),
fulltext_list AS (
    SELECT c.chunk_id,
           row_number() OVER (
               ORDER BY ts_rank(c.text_tsv,
                                websearch_to_tsquery('english', %(query_text)s)) DESC,
                        c.chunk_id COLLATE "C" ASC
           ) AS rank
    FROM evidence_chunks c
    WHERE {_SCOPE}
      AND c.text_tsv @@ websearch_to_tsquery('english', %(query_text)s)
    ORDER BY ts_rank(c.text_tsv,
                     websearch_to_tsquery('english', %(query_text)s)) DESC,
             c.chunk_id COLLATE "C" ASC
    LIMIT %(list_size)s
),
trigram_list AS (
    SELECT c.chunk_id,
           row_number() OVER (
               ORDER BY word_similarity(%(query_text)s, c.text) DESC,
                        c.chunk_id COLLATE "C" ASC
           ) AS rank
    FROM evidence_chunks c
    WHERE {_SCOPE}
      AND %(query_text)s <%% c.text
    ORDER BY word_similarity(%(query_text)s, c.text) DESC,
             c.chunk_id COLLATE "C" ASC
    LIMIT %(list_size)s
)
SELECT c.chunk_id, c.position, c.start_offset, c.end_offset, c.text,
       c.embedding_model, c.item_id,
       i.kind, i.author, i.occurred_at, i.title, i.url, i.path,
       1 - (c.embedding <=> %(vector)s::vector) AS similarity,
       vector_list.rank AS vector_rank,
       fulltext_list.rank AS fulltext_rank,
       trigram_list.rank AS trigram_rank
FROM evidence_chunks c
JOIN evidence_items i
  ON i.workspace_id = c.workspace_id AND i.bundle_id = c.bundle_id
 AND i.item_id = c.item_id
LEFT JOIN vector_list ON vector_list.chunk_id = c.chunk_id
LEFT JOIN fulltext_list ON fulltext_list.chunk_id = c.chunk_id
LEFT JOIN trigram_list ON trigram_list.chunk_id = c.chunk_id
WHERE {_SCOPE}
  AND (vector_list.rank IS NOT NULL OR fulltext_list.rank IS NOT NULL
       OR trigram_list.rank IS NOT NULL)
"""
# set_config(..., true) is transaction-local. Never read the setting with
# current_setting first: on a fresh connection it raises until pg_trgm has loaded.
_SET_TRIGRAM_THRESHOLD_SQL = (
    "SELECT set_config('pg_trgm.word_similarity_threshold', %(t)s, true)"
)


def _validate_search_hybrid(
    vector: Sequence[float],
    query_text: object,
    k: object,
    list_size: object,
    trigram_threshold: object,
) -> None:
    """Design A2, before connecting; messages name the field, never the value."""
    if type(k) is not int or not 1 <= k <= MAX_SEARCH_K:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, f"k must be an int from 1 to {MAX_SEARCH_K}"
        )
    if type(list_size) is not int or not 1 <= list_size <= MAX_LIST_SIZE:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR,
            f"list_size must be an int from 1 to {MAX_LIST_SIZE}",
        )
    if isinstance(trigram_threshold, bool) or not isinstance(
        trigram_threshold, int | float
    ):
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, "trigram_threshold must be a number"
        )
    if not math.isfinite(trigram_threshold) or not 0.0 <= trigram_threshold <= 1.0:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR,
            "trigram_threshold must be finite and from 0.0 to 1.0",
        )
    _validate_search(vector, k)
    if not isinstance(query_text, str) or query_text.strip() == "":
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, "query_text must not be blank"
        )


def _validate_search(vector: Sequence[float], k: object) -> None:
    """Reject bad input before connecting; messages name fields, never values."""
    if type(k) is not int or not 1 <= k <= MAX_SEARCH_K:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, f"k must be an int from 1 to {MAX_SEARCH_K}"
        )
    if len(vector) != EMBEDDING_DIMENSIONS:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR,
            f"vector must have {EMBEDDING_DIMENSIONS} dimensions",
        )
    if not all(math.isfinite(v) for v in vector):
        raise RecromancerError(ErrorCode.VALIDATION_ERROR, "vector must be finite")
    if not math.sqrt(sum(v * v for v in vector)) > 0.0:
        raise RecromancerError(ErrorCode.VALIDATION_ERROR, "vector must be non-zero")


def _vector_literal(vector: Sequence[float]) -> str:
    """Render `[a,b,...]` using `repr(float)`, which round-trips exactly."""
    return "[" + ",".join(repr(float(v)) for v in vector) + "]"


def _parse_vector(text: str) -> tuple[float, ...]:
    inner = text.strip()[1:-1]
    return tuple(float(part) for part in inner.split(",")) if inner else ()


def _validate_vectors(write: ItemWrite) -> None:
    for embedded in write.chunks:
        chunk_id = embedded.chunk.chunk_id
        length = len(embedded.vector)
        if length != EMBEDDING_DIMENSIONS:
            raise RecromancerError(
                ErrorCode.VALIDATION_ERROR,
                f"chunk {chunk_id}: vector has {length} dimensions, "
                f"expected {EMBEDDING_DIMENSIONS}",
            )
        if not all(math.isfinite(v) for v in embedded.vector):
            raise RecromancerError(
                ErrorCode.VALIDATION_ERROR,
                f"chunk {chunk_id}: vector has a non-finite value",
            )


class PostgresEvidenceStore:
    """`EvidenceStore` over a sync pool; every call runs in a worker thread."""

    def __init__(
        self, pool: ConnectionPool, *, workspace_id: str = DEFAULT_WORKSPACE_ID
    ) -> None:
        self._pool = pool
        self._workspace_id = workspace_id

    async def _run(self, op: str, func: Callable[[], _T]) -> _T:
        def guarded() -> _T:
            try:
                return func()
            except _DRIVER_ERRORS as exc:
                raise RecromancerError(
                    ErrorCode.DEPENDENCY_UNAVAILABLE, _safe_message(op, exc)
                ) from None

        return await anyio.to_thread.run_sync(guarded)

    async def signatures(self, bundle_id: str) -> dict[str, str]:
        def work() -> dict[str, str]:
            with self._pool.connection() as conn:
                rows = conn.execute(
                    _SIGNATURES_SQL, (self._workspace_id, bundle_id)
                ).fetchall()
            return {row[0]: row[1] for row in rows}

        return await self._run("signatures", work)

    async def replace_item(self, write: ItemWrite) -> None:
        _validate_vectors(write)

        def work() -> None:
            ws, bundle, item = self._workspace_id, write.bundle_id, write.item
            chunk_rows = [
                (
                    ws,
                    bundle,
                    item.id,
                    e.chunk.chunk_id,
                    e.chunk.position,
                    e.chunk.locator.start_offset,
                    e.chunk.locator.end_offset,
                    e.chunk.text,
                    _vector_literal(e.vector),
                    e.model_id,
                )
                for e in write.chunks
            ]
            with self._pool.connection() as conn, conn.transaction():
                conn.execute(
                    _UPSERT_ITEM_SQL,
                    (
                        ws,
                        bundle,
                        item.id,
                        item.kind,
                        item.author,
                        write.subject_handle,
                        item.timestamp,
                        item.title,
                        item.body,
                        item.url,
                        item.path,
                        list(item.references),
                        item.content_hash,
                        write.signature,
                        write.ingested_at,
                    ),
                )
                conn.execute(_DELETE_CHUNKS_SQL, (ws, bundle, item.id))
                if chunk_rows:
                    with conn.cursor() as cur:
                        cur.executemany(_INSERT_CHUNK_SQL, chunk_rows)

        await self._run("replace_item", work)

    async def get_item(self, bundle_id: str, item_id: str) -> StoredItem | None:
        def work() -> StoredItem | None:
            with self._pool.connection() as conn:
                row = conn.execute(
                    _GET_ITEM_SQL, (self._workspace_id, bundle_id, item_id)
                ).fetchone()
            if row is None:
                return None
            kind: ItemKind = row[1]
            item = EvidenceItem(
                id=item_id,
                kind=kind,
                author=row[2],
                timestamp=row[3].astimezone(UTC),
                title=row[4],
                body=row[5],
                url=row[6],
                path=row[7],
                references=tuple(row[8]),
                content_hash=row[9],
            )
            return StoredItem(
                bundle_id=bundle_id,
                subject_handle=row[0],
                item=item,
                signature=row[10],
                ingested_at=row[11].astimezone(UTC),
            )

        return await self._run("get_item", work)

    async def get_chunks(self, bundle_id: str, item_id: str) -> tuple[StoredChunk, ...]:
        def work() -> tuple[StoredChunk, ...]:
            with self._pool.connection() as conn:
                rows: list[Any] = conn.execute(
                    _GET_CHUNKS_SQL, (self._workspace_id, bundle_id, item_id)
                ).fetchall()
            stored: list[StoredChunk] = []
            for row in rows:
                kind: ItemKind = row[7]
                chunk = Chunk(
                    chunk_id=row[0],
                    position=row[1],
                    item_id=item_id,
                    kind=kind,
                    author=row[8],
                    timestamp=row[9].astimezone(UTC),
                    text=row[4],
                    locator=SourceLocator(
                        item_id=item_id,
                        start_offset=row[2],
                        end_offset=row[3],
                        url=row[10],
                        path=row[11],
                    ),
                )
                stored.append(
                    StoredChunk(
                        bundle_id=bundle_id,
                        chunk=chunk,
                        vector=_parse_vector(row[5]),
                        embedding_model=row[6],
                    )
                )
            return tuple(stored)

        return await self._run("get_chunks", work)

    async def search(
        self,
        vector: Sequence[float],
        k: int,
        bundle_id: str,
        embedding_model: str,
    ) -> list[ScoredChunk]:
        _validate_search(vector, k)
        literal = _vector_literal(vector)

        def work() -> list[ScoredChunk]:
            with self._pool.connection() as conn:
                rows: list[Any] = conn.execute(
                    _SEARCH_SQL,
                    {
                        "vector": literal,
                        "workspace_id": self._workspace_id,
                        "bundle_id": bundle_id,
                        "embedding_model": embedding_model,
                        "k": k,
                    },
                ).fetchall()
            scored: list[ScoredChunk] = []
            for row in rows:
                kind: ItemKind = row[6]
                chunk = Chunk(
                    chunk_id=row[0],
                    position=row[1],
                    item_id=row[12],
                    kind=kind,
                    author=row[7],
                    timestamp=row[8].astimezone(UTC),
                    text=row[4],
                    locator=SourceLocator(
                        item_id=row[12],
                        start_offset=row[2],
                        end_offset=row[3],
                        url=row[10],
                        path=row[11],
                    ),
                )
                scored.append(
                    ScoredChunk(
                        bundle_id=bundle_id,
                        chunk=chunk,
                        embedding_model=row[5],
                        title=row[9],
                        similarity=max(-1.0, min(1.0, float(row[13]))),
                    )
                )
            return scored

        return await self._run("search", work)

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
        _validate_search_hybrid(vector, query_text, k, list_size, trigram_threshold)
        literal = _vector_literal(vector)
        threshold = repr(float(trigram_threshold))

        def work() -> HybridResult:
            with self._pool.connection() as conn, conn.transaction():
                conn.execute(_SET_TRIGRAM_THRESHOLD_SQL, {"t": threshold})
                rows: list[Any] = conn.execute(
                    _SEARCH_HYBRID_SQL,
                    {
                        "vector": literal,
                        "workspace_id": self._workspace_id,
                        "bundle_id": bundle_id,
                        "embedding_model": embedding_model,
                        "query_text": query_text,
                        "list_size": list_size,
                    },
                ).fetchall()
            by_id: dict[str, ScoredChunk] = {}
            for row in rows:
                kind: ItemKind = row[7]
                chunk = Chunk(
                    chunk_id=row[0],
                    position=row[1],
                    item_id=row[6],
                    kind=kind,
                    author=row[8],
                    timestamp=row[9].astimezone(UTC),
                    text=row[4],
                    locator=SourceLocator(
                        item_id=row[6],
                        start_offset=row[2],
                        end_offset=row[3],
                        url=row[11],
                        path=row[12],
                    ),
                )
                by_id[row[0]] = ScoredChunk(
                    bundle_id=bundle_id,
                    chunk=chunk,
                    embedding_model=row[5],
                    title=row[10],
                    similarity=max(-1.0, min(1.0, float(row[13]))),
                )

            def ids_by(rank_column: int) -> list[str]:
                ranked = [r for r in rows if r[rank_column] is not None]
                ranked.sort(key=lambda r: int(r[rank_column]))
                return [r[0] for r in ranked]

            vector_ids = ids_by(14)
            fused = fuse([vector_ids, ids_by(15), ids_by(16)], k)
            best = max((by_id[cid].similarity for cid in vector_ids), default=None)
            return HybridResult(tuple(by_id[cid] for cid in fused), best)

        return await self._run("search_hybrid", work)
