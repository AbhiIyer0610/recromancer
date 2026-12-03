"""``GET /api/evidence/{item_id}``: the record behind a citation (requirement 7)."""

from __future__ import annotations

import re

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from recromancer.api.errors import NOT_FOUND_MESSAGE
from recromancer.api.routes.ask import format_timestamp
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import ItemKind
from recromancer.service.ports import EvidenceStore

ITEM_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}")  # used with fullmatch
INVALID_ITEM_ID_MESSAGE = "Request validation failed: item_id"


class ChunkBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    position: int
    start_offset: int
    end_offset: int
    text: str


class EvidenceItemBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    kind: ItemKind
    author: str
    timestamp: str  # YYYY-MM-DDTHH:MM:SSZ, UTC
    title: str
    body: str
    url: str | None = None  # the unused one of url and path is omitted, not null
    path: str | None = None
    references: list[str]
    chunks: list[ChunkBody]


def make_evidence_router(store: EvidenceStore, *, bundle_id: str) -> APIRouter:
    """Build the evidence router. Reads only the configured bundle."""
    router = APIRouter()

    @router.get(
        "/api/evidence/{item_id}",
        response_model=EvidenceItemBody,
        response_model_exclude_none=True,
    )
    async def get_evidence(item_id: str) -> EvidenceItemBody:
        if ITEM_ID_PATTERN.fullmatch(item_id) is None:
            # Fixed text: the path value is never echoed (requirement 7.3).
            raise RecromancerError(ErrorCode.VALIDATION_ERROR, INVALID_ITEM_ID_MESSAGE)
        stored = await store.get_item(bundle_id, item_id)
        if stored is None:
            raise RecromancerError(ErrorCode.NOT_FOUND, NOT_FOUND_MESSAGE)
        chunks = sorted(
            await store.get_chunks(bundle_id, item_id), key=lambda c: c.chunk.position
        )
        item = stored.item
        return EvidenceItemBody(
            item_id=item.id,
            kind=item.kind,
            author=item.author,
            timestamp=format_timestamp(item.timestamp),
            title=item.title,
            body=item.body,
            url=item.url,
            path=item.path,
            references=list(item.references),
            chunks=[
                ChunkBody(
                    chunk_id=c.chunk.chunk_id,
                    position=c.chunk.position,
                    start_offset=c.chunk.locator.start_offset,
                    end_offset=c.chunk.locator.end_offset,
                    text=c.chunk.text,
                )
                for c in chunks
            ],
        )

    return router
