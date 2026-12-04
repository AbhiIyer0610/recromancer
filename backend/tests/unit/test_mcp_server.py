"""In-memory tests of the MCP server (recromancer-mcp, task 4).

The SDK's ``Client`` talks to the built server object directly: no process, no pipe.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Iterator

import pytest
from mcp import Client
from mcp.types import CallToolResult, TextContent

from recromancer.mcp.server import ASK_DESCRIPTION, build_server
from recromancer.mcp.tools import (
    FRIENDLY_FAILURE_MESSAGE,
    INVALID_ITEM_ID_MESSAGE,
    INVALID_QUESTION_MESSAGE,
    NOT_FOUND_MESSAGE,
    RECONSTRUCTION_LABEL,
    GhostTools,
)
from recromancer.observability import configure_logging
from tests.fakes import FakeEvidenceStore
from tests.fakes_api import FakeClock, counter_ids
from tests.fakes_mcp import (
    BUNDLE_ID,
    FakeAsker,
    RaisingStore,
    answered,
    make_item,
    seed,
)

SENTINEL = "SENTINEL-MCP-SERVER-93ac10"


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    stream = io.StringIO()
    configure_logging(level="DEBUG", clock=FakeClock(), stream=stream)
    yield stream
    root.handlers[:] = handlers
    root.setLevel(level)


def _text(result: CallToolResult) -> str:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


def _server(
    asker: FakeAsker | None = None, store: FakeEvidenceStore | None = None
) -> Client:
    tools = GhostTools(
        asker or FakeAsker(answered(2)),
        store or FakeEvidenceStore(),
        bundle_id=BUNDLE_ID,
        new_id=counter_ids("req"),
    )
    return Client(build_server(tools), raise_exceptions=True)


@pytest.mark.anyio
async def test_lists_two_tools() -> None:
    async with _server() as client:
        tools = (await client.list_tools()).tools
    assert sorted(t.name for t in tools) == ["ask_priya", "read_evidence"]
    by_name = {t.name: t for t in tools}
    assert by_name["ask_priya"].input_schema["required"] == ["question"]
    assert by_name["ask_priya"].input_schema["properties"]["question"]["type"] == (
        "string"
    )
    assert by_name["read_evidence"].input_schema["required"] == ["item_id"]
    assert by_name["read_evidence"].input_schema["properties"]["item_id"]["type"] == (
        "string"
    )


@pytest.mark.anyio
async def test_tool_descriptions_state_reconstruction() -> None:
    async with _server() as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    description = tools["ask_priya"].description or ""
    assert description == ASK_DESCRIPTION
    assert "reconstruction" in description
    assert "never the person" in description
    assert "4000" in (tools["read_evidence"].description or "")


@pytest.mark.anyio
async def test_ask_priya_returns_text_and_sources() -> None:
    asker = FakeAsker(answered(2))
    async with _server(asker) as client:
        result = await client.call_tool("ask_priya", {"question": "  why?  "})
    assert result.is_error is False
    text = _text(result)
    assert text.startswith("Statement 1. [1]\nStatement 2. [2]\n\nSources:\n[1] ")
    assert text.endswith(RECONSTRUCTION_LABEL)
    assert asker.calls == [("why?", "req-0001")]


@pytest.mark.anyio
async def test_read_evidence_returns_text() -> None:
    store = FakeEvidenceStore()
    await seed(store, make_item("pr-0142"))
    async with _server(store=store) as client:
        result = await client.call_tool("read_evidence", {"item_id": "pr-0142"})
    assert result.is_error is False
    assert _text(result).startswith("Title: Remove the cache\nAuthor: priya-raman\n")


@pytest.mark.anyio
async def test_invalid_question_is_tool_error_without_echo() -> None:
    asker = FakeAsker(answered(1))
    async with _server(asker) as client:
        blank = await client.call_tool("ask_priya", {"question": "   "})
        long = await client.call_tool("ask_priya", {"question": SENTINEL + "x" * 1001})
    for result in (blank, long):
        assert result.is_error is True
        assert INVALID_QUESTION_MESSAGE in _text(result)
        assert SENTINEL not in _text(result)
    assert asker.calls == []


@pytest.mark.anyio
async def test_non_string_question_not_echoed(log_stream: io.StringIO) -> None:
    asker = FakeAsker(answered(1))
    async with _server(asker) as client:
        result = await client.call_tool("ask_priya", {"question": {"k": SENTINEL}})
    assert result.is_error is True
    assert INVALID_QUESTION_MESSAGE in _text(result)
    assert SENTINEL not in _text(result)
    assert SENTINEL not in log_stream.getvalue()
    assert asker.calls == []


@pytest.mark.anyio
async def test_invalid_item_id_not_echoed(log_stream: io.StringIO) -> None:
    async with _server() as client:
        bad = await client.call_tool("read_evidence", {"item_id": "BAD-" + SENTINEL})
        non_string = await client.call_tool("read_evidence", {"item_id": [SENTINEL]})
    for result in (bad, non_string):
        assert result.is_error is True
        assert INVALID_ITEM_ID_MESSAGE in _text(result)
        assert SENTINEL not in _text(result)
    assert SENTINEL not in log_stream.getvalue()


@pytest.mark.anyio
async def test_not_found_is_tool_error() -> None:
    async with _server() as client:
        result = await client.call_tool("read_evidence", {"item_id": "missing-item"})
    assert result.is_error is True
    assert NOT_FOUND_MESSAGE in _text(result)
    assert "missing-item" not in _text(result)


@pytest.mark.anyio
async def test_collaborator_failure_is_tool_error_with_fixed_line(
    log_stream: io.StringIO,
) -> None:
    asker = FakeAsker(error=RuntimeError(f"raw {SENTINEL}"))
    store = RaisingStore(OSError(f"raw {SENTINEL}"))
    async with _server(asker, store) as client:
        asked = await client.call_tool("ask_priya", {"question": f"q {SENTINEL}"})
        read = await client.call_tool("read_evidence", {"item_id": "pr-0142"})
    for result in (asked, read):
        assert result.is_error is True
        assert FRIENDLY_FAILURE_MESSAGE in _text(result)
        assert SENTINEL not in _text(result)
        assert "RuntimeError" not in _text(result)
        assert "OSError" not in _text(result)
    assert SENTINEL not in log_stream.getvalue()


@pytest.mark.anyio
async def test_sentinels_not_logged(log_stream: io.StringIO) -> None:
    asker = FakeAsker(error=ValueError(f"raw {SENTINEL}"))
    async with _server(asker) as client:
        await client.call_tool("ask_priya", {"question": f"q {SENTINEL}"})
        await client.call_tool("ask_priya", {"question": ""})
    assert log_stream.getvalue()
    assert SENTINEL not in log_stream.getvalue()
