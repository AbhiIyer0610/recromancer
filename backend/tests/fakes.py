"""In-memory fakes for the migration runner tests."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from recromancer.db.runner import Migration, StoreError
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import (
    DEFAULT_WORKSPACE_ID,
    Chunk,
    HybridResult,
    ItemWrite,
    ScoredChunk,
    StoredChunk,
    StoredItem,
)
from recromancer.grounding.fusion import fuse
from tests.fakes_api import FakeClock as FakeClock

# SQL prefix that makes FakeMigrationStore.apply fail (strategies import it).
FAIL_MARKER = "-- fail"

Snapshot = tuple[tuple[str, ...], tuple[tuple[str, str, datetime], ...]]


class FakeMigrationStore:
    """Deterministic ``MigrationStore``.

    ``history`` (the executed SQL, in order) models the schema. ``recorded`` maps
    filename -> (checksum, applied_at). Both change together inside ``apply``.
    """

    def __init__(self) -> None:
        self.history: tuple[str, ...] = ()
        self.recorded: dict[str, tuple[str, datetime]] = {}
        self.events: list[str] = []
        self._held = False
        self._table = False

    @contextmanager
    def locked(self) -> Iterator[None]:
        if self._held:
            raise RuntimeError("migration lock is already held")
        self._held = True
        self.events.append("lock")
        try:
            yield
        finally:
            self._held = False
            self.events.append("unlock")

    def _require_lock(self) -> None:
        if not self._held:
            raise RuntimeError("migration lock is not held")

    def ensure_table(self) -> None:
        self._require_lock()
        self.events.append("ensure")
        self._table = True

    def applied(self) -> dict[str, str]:
        self._require_lock()
        if not self._table:
            raise RuntimeError("migrations table does not exist")
        return {name: checksum for name, (checksum, _) in self.recorded.items()}

    def apply(self, migration: Migration, applied_at: datetime) -> None:
        self._require_lock()
        if not self._table:
            raise RuntimeError("migrations table does not exist")
        if migration.sql.lstrip().startswith(FAIL_MARKER):
            raise StoreError("simulated failure")
        new_history = (*self.history, migration.sql)
        new_recorded = {
            **self.recorded,
            migration.name: (migration.checksum, applied_at),
        }
        self.history = new_history
        self.recorded = new_recorded
        self.events.append(f"apply:{migration.name}")

    def schema_state(self) -> tuple[str, ...]:
        return self.history

    def snapshot(self) -> Snapshot:
        recorded = tuple(
            (name, checksum, at)
            for name, (checksum, at) in sorted(self.recorded.items())
        )
        return (self.history, recorded)


class FakeEmbedder:
    """Deterministic `Embedder`. A vector depends only on the text."""

    def __init__(
        self,
        dimensions: int = 384,
        model_id: str = "fake-embed-v1",
        fail_on_call: int | None = None,
    ) -> None:
        self._dimensions = dimensions
        self._model_id = model_id
        self.fail_on_call = fail_on_call
        self.calls = 0
        self.texts_embedded = 0

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _vector(self, text: str) -> list[float]:
        data = text.encode("utf-8")
        raw: list[float] = []
        block = 0
        while len(raw) < self._dimensions:
            digest = hashlib.blake2b(
                data, digest_size=64, person=block.to_bytes(4, "big")
            ).digest()
            raw.extend(b / 127.5 - 1.0 for b in digest)
            block += 1
        raw = raw[: self._dimensions]
        norm = math.sqrt(sum(x * x for x in raw))
        if norm == 0.0:
            return [1.0] + [0.0] * (self._dimensions - 1)
        return [x / norm for x in raw]

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls += 1
        if self.fail_on_call is not None and self.calls == self.fail_on_call:
            raise RecromancerError(
                ErrorCode.DEPENDENCY_UNAVAILABLE, "embedder failure injected"
            )
        self.texts_embedded += len(texts)
        return [self._vector(text) for text in texts]


def validate_search_input(vector: Sequence[float], k: object, dimensions: int) -> None:
    """Reject bad search input before touching any data (names fields, no values)."""
    if type(k) is not int or not 1 <= k <= 50:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, "k must be an int from 1 to 50"
        )
    if len(vector) != dimensions:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, f"vector must have {dimensions} dimensions"
        )
    if not all(math.isfinite(v) for v in vector):
        raise RecromancerError(ErrorCode.VALIDATION_ERROR, "vector must be finite")
    if not math.sqrt(sum(v * v for v in vector)) > 0.0:
        raise RecromancerError(ErrorCode.VALIDATION_ERROR, "vector must be non-zero")


def cosine_similarity(u: Sequence[float], v: Sequence[float]) -> float:
    """Brute-force cosine, clamped to [-1.0, 1.0]. Zero-norm gives 0.0."""
    denom = math.sqrt(sum(a * a for a in u)) * math.sqrt(sum(b * b for b in v))
    if denom == 0.0:
        return 0.0
    return max(-1.0, min(1.0, sum(a * b for a, b in zip(u, v, strict=True)) / denom))


def validate_search_hybrid_input(
    vector: Sequence[float],
    query_text: object,
    k: object,
    list_size: object,
    trigram_threshold: object,
    dimensions: int,
) -> None:
    """Design A2: reject bad hybrid-search input before touching any data.

    Messages name the field, never a value.
    """
    if type(k) is not int or not 1 <= k <= 50:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, "k must be an int from 1 to 50"
        )
    if type(list_size) is not int or not 1 <= list_size <= 200:
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, "list_size must be an int from 1 to 200"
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
    validate_search_input(vector, k, dimensions)
    if not isinstance(query_text, str) or query_text.strip() == "":
        raise RecromancerError(
            ErrorCode.VALIDATION_ERROR, "query_text must not be blank"
        )


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenise(text: str) -> list[str]:
    """Lower-case; split on runs of characters outside [a-z0-9]. No stemming, no
    stopword removal (a stated difference from the Postgres `english` tsvector)."""
    return _TOKEN_RE.findall(text.lower())


def _fulltext_score(query_tokens: Sequence[str], chunk_tokens: Sequence[str]) -> float:
    """Count of distinct query tokens present in chunk_tokens (each counted at most
    once); 0.0 when none is present (the chunk is excluded from the list)."""
    present = set(chunk_tokens)
    return float(sum(1 for t in set(query_tokens) if t in present))


def _trigrams(text: str) -> set[str]:
    """Character 3-grams of f" {text.lower()} " (padding as pg_trgm pads words)."""
    padded = f" {text.lower()} "
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def _word_similarity(query: str, text: str) -> float:
    """Best contiguous word window of `text` against the query's trigram set:
    |intersection| / |query trigrams| (query-relative, not Jaccard)."""
    query_grams = _trigrams(query)
    if not query_grams:
        return 0.0
    words = text.split()
    best = 0.0
    for start in range(len(words)):
        for end in range(start + 1, len(words) + 1):
            window_grams = _trigrams(" ".join(words[start:end]))
            if not window_grams:
                continue
            best = max(best, len(query_grams & window_grams) / len(query_grams))
    return best


def _ranked_ids(scored: Sequence[tuple[float, str]], list_size: int) -> list[str]:
    """Score descending, then chunk_id ascending (code-point order), cut to size."""
    ordered = sorted(scored, key=lambda pair: (-pair[0], pair[1]))
    return [chunk_id for _, chunk_id in ordered[:list_size]]


EvidenceSnapshot = tuple[
    tuple[tuple[str, str, str, StoredItem], ...],
    tuple[tuple[str, str, str, str, StoredChunk], ...],
]


class FakeEvidenceStore:
    """In-memory `EvidenceStore` keyed like the Postgres primary keys."""

    def __init__(
        self,
        dimensions: int = 384,
        fail_on_item_ids: frozenset[str] = frozenset(),
        workspace_id: str = DEFAULT_WORKSPACE_ID,
        shared: dict[str, Any] | None = None,
    ) -> None:
        self._dimensions = dimensions
        self._fail_on_item_ids = fail_on_item_ids
        self._workspace_id = workspace_id
        # `shared` (design Decision 7): fakes built with the same mapping use the
        # same dict objects but still filter reads by their own workspace_id.
        # (workspace, bundle, item) -> StoredItem
        self._items: dict[tuple[str, str, str], StoredItem]
        # (workspace, bundle, item, chunk) -> StoredChunk
        self._chunks: dict[tuple[str, str, str, str], StoredChunk]
        if shared is None:
            self._items = {}
            self._chunks = {}
        else:
            self._items = shared.setdefault("items", {})
            self._chunks = shared.setdefault("chunks", {})

    async def signatures(self, bundle_id: str) -> dict[str, str]:
        return {
            item_id: stored.signature
            for (ws, bundle, item_id), stored in self._items.items()
            if ws == self._workspace_id and bundle == bundle_id
        }

    async def replace_item(self, write: ItemWrite) -> None:
        ws, bundle, item_id = self._workspace_id, write.bundle_id, write.item.id
        if item_id in self._fail_on_item_ids:
            raise RecromancerError(
                ErrorCode.DEPENDENCY_UNAVAILABLE, "store failure injected"
            )
        for embedded in write.chunks:
            if len(embedded.vector) != self._dimensions:
                raise RecromancerError(
                    ErrorCode.VALIDATION_ERROR,
                    f"vector has {len(embedded.vector)} dimensions, "
                    f"expected {self._dimensions}",
                )
        new_items = dict(self._items)
        new_chunks = {
            key: value
            for key, value in self._chunks.items()
            if key[:3] != (ws, bundle, item_id)
        }
        new_items[(ws, bundle, item_id)] = StoredItem(
            bundle_id=bundle,
            subject_handle=write.subject_handle,
            item=write.item,
            signature=write.signature,
            ingested_at=write.ingested_at,
        )
        for embedded in write.chunks:
            chunk: Chunk = embedded.chunk
            new_chunks[(ws, bundle, item_id, chunk.chunk_id)] = StoredChunk(
                bundle_id=bundle,
                chunk=chunk,
                vector=embedded.vector,
                embedding_model=embedded.model_id,
            )
        # Update in place so fakes built with the same `shared` mapping stay linked.
        self._items.clear()
        self._items.update(new_items)
        self._chunks.clear()
        self._chunks.update(new_chunks)

    async def get_item(self, bundle_id: str, item_id: str) -> StoredItem | None:
        return self._items.get((self._workspace_id, bundle_id, item_id))

    async def get_chunks(self, bundle_id: str, item_id: str) -> tuple[StoredChunk, ...]:
        found = [
            stored
            for key, stored in self._chunks.items()
            if key[:3] == (self._workspace_id, bundle_id, item_id)
        ]
        return tuple(sorted(found, key=lambda s: s.chunk.position))

    async def search(
        self,
        vector: Sequence[float],
        k: int,
        bundle_id: str,
        embedding_model: str,
    ) -> list[ScoredChunk]:
        validate_search_input(vector, k, self._dimensions)
        scored: list[ScoredChunk] = []
        for key, stored in self._chunks.items():
            if key[:2] != (self._workspace_id, bundle_id):
                continue
            if stored.embedding_model != embedding_model:
                continue
            item = self._items[key[:3]].item
            scored.append(
                ScoredChunk(
                    bundle_id=bundle_id,
                    chunk=stored.chunk,
                    embedding_model=stored.embedding_model,
                    title=item.title,
                    similarity=cosine_similarity(vector, stored.vector),
                )
            )
        scored.sort(key=lambda s: (-s.similarity, s.chunk.chunk_id))
        return scored[:k]

    def hybrid_lists(
        self,
        vector: Sequence[float],
        query_text: str,
        bundle_id: str,
        embedding_model: str,
        list_size: int,
        trigram_threshold: float,
    ) -> tuple[list[str], list[str], list[str]]:
        """The three ranked chunk-id lists (vector, full-text, trigram), each cut to
        `list_size`. Inputs are assumed valid; `search_hybrid` validates first."""
        query_tokens = _tokenise(query_text)
        vector_scored: list[tuple[float, str]] = []
        fulltext_scored: list[tuple[float, str]] = []
        trigram_scored: list[tuple[float, str]] = []
        for key, stored in self._chunks.items():
            if key[:2] != (self._workspace_id, bundle_id):
                continue
            if stored.embedding_model != embedding_model:
                continue
            vector_scored.append(
                (cosine_similarity(vector, stored.vector), stored.chunk.chunk_id)
            )
        for key, stored in self._chunks.items():
            if key[:2] != (self._workspace_id, bundle_id):
                continue
            if stored.embedding_model != embedding_model:
                continue
            text_score = _fulltext_score(query_tokens, _tokenise(stored.chunk.text))
            if text_score > 0.0:
                fulltext_scored.append((text_score, stored.chunk.chunk_id))
        for key, stored in self._chunks.items():
            if key[:2] != (self._workspace_id, bundle_id):
                continue
            if stored.embedding_model != embedding_model:
                continue
            gram_score = _word_similarity(query_text, stored.chunk.text)
            if gram_score >= trigram_threshold:
                trigram_scored.append((gram_score, stored.chunk.chunk_id))
        return (
            _ranked_ids(vector_scored, list_size),
            _ranked_ids(fulltext_scored, list_size),
            _ranked_ids(trigram_scored, list_size),
        )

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
        """Fuse vector, full-text and trigram ranking in memory (design A2, A4).

        Same scope as `search`. Every returned chunk carries its own cosine
        Similarity, Lexical_Only_Hits included. `best_vector_similarity` is the max
        over the `list_size`-bounded vector list, or None.

        Known differences from Postgres (only list order, never a lexical score,
        reaches `fuse`, so contract tests use unambiguous inputs only):
        - full-text: `[a-z0-9]+` tokens, no stemming, no stop words, no phrase,
          OR or exclusion operators; the score is a count of distinct query tokens
          present, not `ts_rank`;
        - trigram: a Python transcription of `word_similarity` (best contiguous
          word window), not byte-identical to the pg_trgm C code.
        """
        validate_search_hybrid_input(
            vector, query_text, k, list_size, trigram_threshold, self._dimensions
        )
        vector_ids, fulltext_ids, trigram_ids = self.hybrid_lists(
            vector, query_text, bundle_id, embedding_model, list_size, trigram_threshold
        )
        by_id: dict[str, ScoredChunk] = {}
        similarities: dict[str, float] = {}
        for key, stored in self._chunks.items():
            if key[:2] != (self._workspace_id, bundle_id):
                continue
            if stored.embedding_model != embedding_model:
                continue
            chunk_id = stored.chunk.chunk_id
            similarities[chunk_id] = cosine_similarity(vector, stored.vector)
            by_id[chunk_id] = ScoredChunk(
                bundle_id=bundle_id,
                chunk=stored.chunk,
                embedding_model=stored.embedding_model,
                title=self._items[key[:3]].item.title,
                similarity=cosine_similarity(vector, stored.vector),
            )
        fused_ids = fuse([vector_ids, fulltext_ids, trigram_ids], k)
        best = max((similarities[c] for c in vector_ids), default=None)
        return HybridResult(tuple(by_id[c] for c in fused_ids), best)

    def snapshot(self) -> EvidenceSnapshot:
        items = tuple((*key, value) for key, value in sorted(self._items.items()))
        chunks = tuple((*key, value) for key, value in sorted(self._chunks.items()))
        return (items, chunks)


class FakeChatModel:
    """Deterministic `ChatModel`. `script` is consumed in order; the last entry
    repeats if `complete` is called more times than the script has entries."""

    def __init__(self, script: Sequence[str], model_id: str = "fake-chat-v1") -> None:
        if not script:
            raise ValueError("script must have at least one entry")
        self._script = tuple(script)
        self._model_id = model_id
        self.calls: list[tuple[str, str, int]] = []

    @property
    def model_id(self) -> str:
        return self._model_id

    async def complete(self, system: str, user: str, max_tokens: int) -> str:
        index = min(len(self.calls), len(self._script) - 1)
        self.calls.append((system, user, max_tokens))
        return self._script[index]
