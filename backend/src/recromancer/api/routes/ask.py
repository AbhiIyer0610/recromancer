"""``POST /api/ask``: one complete JSON body, never streamed (requirements 6.x)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Literal

import structlog
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, ValidationError

from recromancer.api.errors import INTERNAL_ERROR_MESSAGE, request_id_for
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import ItemKind
from recromancer.service.ask import AskResult, AskService, Citation
from recromancer.service.ports import IdGenerator

MIN_QUESTION_LENGTH = 1
MAX_QUESTION_LENGTH = 1000
INVALID_QUESTION_MESSAGE = "Request validation failed: question"
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

_LOGGER_NAME = "recromancer.api.ask"


class AskRequest(BaseModel):
    """Request body. Strict, so a non-string question is rejected, not coerced."""

    model_config = ConfigDict(extra="forbid", strict=True)

    question: str


class CitationBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    item_id: str
    quote: str
    kind: ItemKind
    author: str
    timestamp: str  # YYYY-MM-DDTHH:MM:SSZ, UTC
    url: str | None = None  # the unused one of url and path is omitted, not null
    path: str | None = None


class AskResponseBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["answered", "abstained"]
    answer: str
    citations: list[CitationBody]


def format_timestamp(value: datetime) -> str:
    """Render an aware datetime as UTC ``YYYY-MM-DDTHH:MM:SSZ``."""
    return value.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


def _invalid() -> RecromancerError:
    # Fixed text: nothing from the request is ever echoed (requirement 6.3).
    return RecromancerError(ErrorCode.VALIDATION_ERROR, INVALID_QUESTION_MESSAGE)


async def read_question(request: Request) -> str:
    """Parse and validate the body by hand. Returns the stripped question."""
    try:
        payload = json.loads(await request.body())
    except (ValueError, RecursionError):
        raise _invalid() from None
    if not isinstance(payload, dict):
        raise _invalid()
    try:
        parsed = AskRequest.model_validate(payload)
    except ValidationError:
        raise _invalid() from None
    question = parsed.question.strip()
    if not MIN_QUESTION_LENGTH <= len(question) <= MAX_QUESTION_LENGTH:
        raise _invalid()
    return question


def _citation_body(citation: Citation) -> CitationBody:
    return CitationBody(
        chunk_id=citation.chunk_id,
        item_id=citation.item_id,
        quote=citation.quote,
        kind=citation.kind,
        author=citation.author,
        timestamp=format_timestamp(citation.timestamp),
        url=citation.url,
        path=citation.path,
    )


def _response_body(result: AskResult) -> AskResponseBody:
    return AskResponseBody(
        status=result.status,
        answer=result.answer,
        citations=[_citation_body(c) for c in result.citations],
    )


def make_ask_router(ask_service: AskService, *, new_id: IdGenerator) -> APIRouter:
    """Build the ask router around an injected service."""
    router = APIRouter()

    @router.post(
        "/api/ask",
        response_model=AskResponseBody,
        response_model_exclude_none=True,
    )
    async def ask(request: Request) -> AskResponseBody:
        question = await read_question(request)
        request_id = request_id_for(request, new_id)
        try:
            result = await ask_service.ask(question, request_id=request_id)
        except RecromancerError:
            raise
        except Exception as exc:
            # Class name only: the exception text may hold question or evidence text.
            structlog.get_logger(_LOGGER_NAME).error(
                "ask_failed", request_id=request_id, exception_class=type(exc).__name__
            )
            raise RecromancerError(
                ErrorCode.INTERNAL_ERROR, INTERNAL_ERROR_MESSAGE
            ) from None
        return _response_body(result)

    return router
