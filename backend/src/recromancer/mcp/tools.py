"""Tool logic for the MCP server: validation, pure formatters and ``GhostTools``.

SDK-free on purpose (contract C9): ``mcp/server.py`` is the only module that imports
the MCP SDK and it converts ``ToolInputError`` and ``ToolFailure`` into the SDK's
``ToolError``. Imports only ``domain``, ``service`` (``ask``, ``ports``, ``prompting``),
``structlog`` and the standard library.

Logging: one ``mcp_tool_failed`` record on failure with the tool name, request id and
exception class name. Never a question, an item id, evidence text, a key or an
exception message.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import NoReturn, Protocol

import structlog

from recromancer.domain.evidence import EvidenceItem
from recromancer.service.ask import AskResult
from recromancer.service.ports import EvidenceStore, IdGenerator
from recromancer.service.prompting import ABSTENTION_MESSAGE

__all__ = [
    "FRIENDLY_FAILURE_MESSAGE",
    "INVALID_ITEM_ID_MESSAGE",
    "INVALID_QUESTION_MESSAGE",
    "ITEM_ID_PATTERN",
    "MAX_BODY_CHARS",
    "MAX_QUESTION_LENGTH",
    "MIN_QUESTION_LENGTH",
    "NOT_FOUND_MESSAGE",
    "RECONSTRUCTION_LABEL",
    "TIMESTAMP_FORMAT",
    "Asker",
    "GhostTools",
    "ToolFailure",
    "ToolInputError",
    "clean_item_id",
    "clean_question",
    "format_answer",
    "format_date",
    "format_evidence",
]

MIN_QUESTION_LENGTH = 1
MAX_QUESTION_LENGTH = 1000
MAX_BODY_CHARS = 4000
# Same pattern as the API (api and mcp are independent siblings, so it is repeated;
# a unit test keeps the two equal). Always used with fullmatch.
ITEM_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}")
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

INVALID_QUESTION_MESSAGE = "Request validation failed: question"
INVALID_ITEM_ID_MESSAGE = "Request validation failed: item_id"
NOT_FOUND_MESSAGE = "No evidence item has that id."
FRIENDLY_FAILURE_MESSAGE = (
    "The ghost could not answer right now. Please try again in a moment."
)
RECONSTRUCTION_LABEL = (
    "Note: this is an AI reconstruction from the recorded work, never the person."
)

_LOGGER_NAME = "recromancer.mcp.tools"
_WHITESPACE = re.compile(r"\s+")


class ToolInputError(Exception):
    """A request the caller can fix. The message is one of the fixed texts."""


class ToolFailure(Exception):
    """A collaborator failed. The message is always ``FRIENDLY_FAILURE_MESSAGE``."""


class Asker(Protocol):
    async def ask(self, question: str, *, request_id: str) -> AskResult: ...


def clean_question(value: object) -> str:
    """Return the stripped question, or raise ``ToolInputError`` (nothing is echoed)."""
    if not isinstance(value, str):
        raise ToolInputError(INVALID_QUESTION_MESSAGE)
    question = value.strip()
    if not MIN_QUESTION_LENGTH <= len(question) <= MAX_QUESTION_LENGTH:
        raise ToolInputError(INVALID_QUESTION_MESSAGE)
    return question


def clean_item_id(value: object) -> str:
    """Return ``value`` if it fully matches the API item id pattern (no stripping)."""
    if not isinstance(value, str) or ITEM_ID_PATTERN.fullmatch(value) is None:
        raise ToolInputError(INVALID_ITEM_ID_MESSAGE)
    return value


def format_date(value: datetime) -> str:
    """Render an aware datetime as UTC ``YYYY-MM-DDTHH:MM:SSZ``."""
    return value.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


def _one_line(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def format_answer(result: AskResult) -> str:
    """Answer lines, ``Sources:``, one Source_Line per citation, then the label."""
    if result.status == "abstained":
        return ABSTENTION_MESSAGE
    if not result.citations:
        # Fail closed: never emit an answer without a source.
        raise RuntimeError("answered result without citations")
    sources = [
        f"[{n}] {_one_line(c.item_id)} ({c.kind}, {_one_line(c.author)}, "
        f"{format_date(c.timestamp)}): {c.quote}"
        for n, c in enumerate(result.citations, 1)
    ]
    return "\n".join(
        [result.answer, "", "Sources:", *sources, "", RECONSTRUCTION_LABEL]
    )


def format_evidence(item: EvidenceItem) -> str:
    """Title, author, date, then the body cut to ``MAX_BODY_CHARS`` characters."""
    text = (
        f"Title: {_one_line(item.title)}\n"
        f"Author: {_one_line(item.author)}\n"
        f"Date: {format_date(item.timestamp)}\n\n"
        f"{item.body[:MAX_BODY_CHARS]}"
    )
    if len(item.body) > MAX_BODY_CHARS:
        text += (
            f"\n[truncated: showing the first {MAX_BODY_CHARS} of "
            f"{len(item.body)} characters]"
        )
    return text


class GhostTools:
    """The two MCP tools, over the ask pipeline and the evidence store ports."""

    def __init__(
        self,
        asker: Asker,
        store: EvidenceStore,
        *,
        bundle_id: str,
        new_id: IdGenerator,
    ) -> None:
        self._asker = asker
        self._store = store
        self._bundle_id = bundle_id
        self._new_id = new_id

    def _fail(self, tool: str, request_id: str, exc: Exception) -> NoReturn:
        structlog.get_logger(_LOGGER_NAME).error(
            "mcp_tool_failed",
            tool=tool,
            request_id=request_id,
            exception_class=type(exc).__name__,
        )
        raise ToolFailure(FRIENDLY_FAILURE_MESSAGE) from None

    async def ask_priya(self, question: object) -> str:
        text = clean_question(question)
        request_id = self._new_id()
        try:
            result = await self._asker.ask(text, request_id=request_id)
            return format_answer(result)
        except Exception as exc:
            self._fail("ask_priya", request_id, exc)

    async def read_evidence(self, item_id: object) -> str:
        wanted = clean_item_id(item_id)
        try:
            stored = await self._store.get_item(self._bundle_id, wanted)
            rendered = None if stored is None else format_evidence(stored.item)
        except Exception as exc:
            self._fail("read_evidence", self._new_id(), exc)
        if rendered is None:
            raise ToolInputError(NOT_FOUND_MESSAGE)
        return rendered
