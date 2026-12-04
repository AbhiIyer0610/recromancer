"""Ask service: retrieve, prompt, parse, verify, cite or abstain (design A4).

Imports only ``domain``, ``grounding``, ``service.ports``, ``service.prompting``,
``structlog`` and the standard library. Logs identifiers and counts only; the
question, evidence and model text never reach a logger.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, TypeVar

import structlog

from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import ItemKind, ScoredChunk
from recromancer.grounding.parser import parse_claims
from recromancer.grounding.verifier import Claim, normalise_whitespace, verify_claim
from recromancer.service.ports import ChatModel, Clock, Embedder, EvidenceStore
from recromancer.service.prompting import (
    ABSTENTION_MESSAGE,
    SYSTEM_PROMPT,
    render_user_prompt,
)

MAX_CLAIMS = 5

AskStatus = Literal["answered", "abstained"]

_T = TypeVar("_T")
_log = structlog.get_logger()


@dataclass(frozen=True)
class Citation:
    chunk_id: str
    item_id: str
    quote: str
    kind: ItemKind
    author: str
    timestamp: datetime
    url: str | None
    path: str | None  # exactly one of url and path is not None


@dataclass(frozen=True)
class AskResult:
    status: AskStatus
    answer: str
    citations: tuple[Citation, ...]


FAILURE_KINDS = frozenset(
    {
        "too_long",
        "invalid_json",
        "not_object",
        "missing_claims",
        "timeout",
        "network",
        "bad_response",
        "embed_failed",
        "store_failed",
        "model_failed",
    }
)
_HTTP_KIND = re.compile(r"http_[0-9]{3}")
_STAGE_KIND = {
    "embed": "embed_failed",
    "search": "store_failed",
    "model": "model_failed",
    "parse": "model_failed",
}


def _known_kind(kind: object) -> str | None:
    """Return ``kind`` only if it belongs to the closed set, else None."""
    if isinstance(kind, str) and (kind in FAILURE_KINDS or _HTTP_KIND.fullmatch(kind)):
        return kind
    return None


def _map_error(stage: str, exc: RecromancerError) -> RecromancerError:
    """Map to DEPENDENCY_UNAVAILABLE and set a closed-set ``failure_kind``.

    An existing DEPENDENCY_UNAVAILABLE error is re-raised as the same object with
    its attribute normalised in place (message and traceback unchanged).
    """
    kind = _known_kind(exc.failure_kind) or _STAGE_KIND[stage]
    if exc.code is ErrorCode.DEPENDENCY_UNAVAILABLE:
        exc.failure_kind = kind
        return exc
    mapped = RecromancerError(ErrorCode.DEPENDENCY_UNAVAILABLE, f"{stage} failed")
    mapped.failure_kind = _STAGE_KIND[stage]
    return mapped


async def _stage(stage: str, awaitable: Awaitable[_T]) -> _T:
    try:
        return await awaitable
    except RecromancerError as exc:
        mapped = _map_error(stage, exc)
        if mapped is exc:
            raise
        raise mapped from None


def _stage_sync(stage: str, fn: Callable[[], _T]) -> _T:
    try:
        return fn()
    except RecromancerError as exc:
        mapped = _map_error(stage, exc)
        if mapped is exc:
            raise
        raise mapped from None


def _collapse(claims: list[Claim]) -> list[Claim]:
    """Keep the first of each equal (chunk_id, normalised quote)."""
    seen: set[tuple[str, str]] = set()
    kept: list[Claim] = []
    for claim in claims:
        key = (claim.chunk_id, normalise_whitespace(claim.quote))
        if key not in seen:
            seen.add(key)
            kept.append(claim)
    return kept


def _build_citation(claim: Claim, retrieved: list[ScoredChunk]) -> Citation:
    chunk = next(s.chunk for s in retrieved if s.chunk.chunk_id == claim.chunk_id)
    return Citation(
        chunk_id=chunk.chunk_id,
        item_id=chunk.item_id,
        quote=normalise_whitespace(claim.quote),
        kind=chunk.kind,
        author=chunk.author,
        timestamp=chunk.timestamp,
        url=chunk.locator.url,
        path=chunk.locator.path,
    )


class AskService:
    def __init__(
        self,
        *,
        embedder: Embedder,
        store: EvidenceStore,
        chat_model: ChatModel,
        bundle_id: str,
        k: int,
        similarity_floor: float,
        max_tokens: int,
        clock: Clock,
        retrieval_mode: Literal["vector", "hybrid"] = "vector",
        retrieval_list_size: int = 20,
        trigram_threshold: float = 0.3,
    ) -> None:
        self._mode = retrieval_mode
        self._list_size = retrieval_list_size
        self._trigram_threshold = trigram_threshold
        self._embedder = embedder
        self._store = store
        self._chat_model = chat_model
        self._bundle_id = bundle_id
        self._k = k
        self._floor = similarity_floor
        self._max_tokens = max_tokens
        self._clock = clock

    async def ask(self, question: str, *, request_id: str) -> AskResult:
        """Requirement 5 pipeline; logs exactly one INFO record (requirement 8.1)."""
        started = self._clock.monotonic()
        retrieved_count = claims_count = verified_count = 0
        status = "error"
        failure_kind: str | None = None
        try:
            vectors = await _stage("embed", self._embedder.embed([question]))
            if self._mode == "vector":
                scored = await _stage(
                    "search",
                    self._store.search(
                        vectors[0], self._k, self._bundle_id, self._embedder.model_id
                    ),
                )
                retrieved = sorted(
                    (s for s in scored if s.similarity >= self._floor),
                    key=lambda s: (-s.similarity, s.chunk.chunk_id),
                )[: self._k]
            else:
                result = await _stage(
                    "search",
                    self._store.search_hybrid(
                        vectors[0],
                        question,
                        self._k,
                        self._bundle_id,
                        self._embedder.model_id,
                        self._list_size,
                        self._trigram_threshold,
                    ),
                )
                best = result.best_vector_similarity
                if best is None or best < self._floor:
                    status = "abstained"
                    return AskResult("abstained", ABSTENTION_MESSAGE, ())
                retrieved = list(result.chunks)
            retrieved_count = len(retrieved)
            if not retrieved:
                status = "abstained"
                return AskResult("abstained", ABSTENTION_MESSAGE, ())
            user_prompt = render_user_prompt(retrieved, question)
            raw = await _stage(
                "model",
                self._chat_model.complete(SYSTEM_PROMPT, user_prompt, self._max_tokens),
            )
            claims = _stage_sync("parse", lambda: parse_claims(raw))[:MAX_CLAIMS]
            claims_count = len(claims)
            verified = _collapse([c for c in claims if verify_claim(c, retrieved)])
            verified_count = len(verified)
            if not verified:
                status = "abstained"
                return AskResult("abstained", ABSTENTION_MESSAGE, ())
            citations = tuple(_build_citation(c, retrieved) for c in verified)
            answer = "\n".join(
                f"{c.statement.strip()} [{n}]" for n, c in enumerate(verified, 1)
            )
            status = "answered"
            return AskResult("answered", answer, citations)
        except Exception as exc:
            status = "error"
            if (
                isinstance(exc, RecromancerError)
                and exc.code is ErrorCode.DEPENDENCY_UNAVAILABLE
            ):
                failure_kind = _known_kind(exc.failure_kind)
            raise
        finally:
            elapsed_ms = max(
                round((self._clock.monotonic() - started) * 1000),
                0,
            )
            fields: dict[str, object] = {}
            if failure_kind is not None:
                fields["failure_kind"] = failure_kind
            _log.info(
                "ask_completed",
                request_id=request_id,
                question_len=len(question),
                retrieved=retrieved_count,
                claims=claims_count,
                verified=verified_count,
                status=status,
                model_id=self._chat_model.model_id,
                retrieval_mode=self._mode,
                elapsed_ms=elapsed_ms,
                **fields,
            )
