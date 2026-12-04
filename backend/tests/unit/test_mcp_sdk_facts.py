"""Facts about the pinned MCP SDK that the recromancer-mcp design relies on.

Each test verifies one fact the design listed as a risk (task 2.1). They use the SDK's
in-memory ``Client`` and no network.
"""

from __future__ import annotations

import io
import logging
import tomllib
from collections.abc import Iterator
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

import pytest

from recromancer.observability import configure_logging

BACKEND = Path(__file__).resolve().parents[2]
PINNED = "2.3.0"
SENTINEL = "SENTINEL-SDK-ARG-7f3a91"


class _Clock:
    def now(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


def _pyproject() -> dict[str, object]:
    return tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))


def test_sdk_version_pin() -> None:
    assert metadata.version("mcp") == PINNED


def test_pins_equal() -> None:
    project = _pyproject()["project"]
    assert isinstance(project, dict)
    extras = project["optional-dependencies"]
    mcp_pins = [d for d in extras["mcp"] if d.startswith("mcp")]
    dev_pins = [d for d in extras["dev"] if d.startswith("mcp")]
    assert mcp_pins == [f"mcp=={PINNED}"]
    assert dev_pins == mcp_pins


def test_sdk_not_shadowed() -> None:
    import mcp

    assert mcp.__file__ is not None
    assert "recromancer" not in Path(mcp.__file__).parts


def test_public_names() -> None:
    from mcp import Client
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    assert callable(Client)
    assert callable(MCPServer)
    assert issubclass(ToolError, Exception)


def _text(result: object) -> str:
    from mcp.types import CallToolResult, TextContent

    assert isinstance(result, CallToolResult)
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


@pytest.mark.anyio
async def test_tool_decorator_keywords() -> None:
    from mcp import Client
    from mcp.server import MCPServer

    server = MCPServer("facts", instructions="facts server")

    @server.tool(name="echo_tool", description="Echo the text.")
    async def echo(text: str) -> str:
        return text

    async with Client(server, raise_exceptions=True) as client:
        listed = await client.list_tools()
        assert [t.name for t in listed.tools] == ["echo_tool"]
        assert listed.tools[0].description == "Echo the text."
        result = await client.call_tool("echo_tool", {"text": "hi"})
    assert result.is_error is False
    assert _text(result) == "hi"


@pytest.mark.anyio
async def test_toolerror_result() -> None:
    from mcp import Client
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    server = MCPServer("facts")

    @server.tool()
    async def boom() -> str:
        raise ToolError("fixed message")

    async with Client(server, raise_exceptions=True) as client:
        result = await client.call_tool("boom", {})
    assert result.is_error is True
    assert "fixed message" in _text(result)


@pytest.mark.anyio
async def test_other_exception_text_is_hidden() -> None:
    from mcp import Client
    from mcp.server import MCPServer

    server = MCPServer("facts")

    @server.tool()
    async def crash() -> str:
        raise RuntimeError(SENTINEL)

    async with Client(server, raise_exceptions=True) as client:
        result = await client.call_tool("crash", {})
    assert result.is_error is True
    assert SENTINEL not in _text(result)


def test_basicconfig_is_noop_after_configure_logging(
    restore_logging: None,
) -> None:
    from mcp.server import MCPServer

    stream = io.StringIO()
    configure_logging(level="INFO", clock=_Clock(), stream=stream)
    root = logging.getLogger()
    before = list(root.handlers)
    MCPServer("facts")
    assert list(root.handlers) == before
    logging.getLogger("facts.check").info("hello")
    assert "hello" in stream.getvalue()


@pytest.mark.anyio
async def test_str_typed_argument_rejection_echoes_input(
    restore_logging: None,
) -> None:
    """Finding (2026-12-04): the SDK echoes a rejected value in the result text.

    That is why the Recromancer tools type their parameters ``object`` and validate
    in ``mcp/tools.py``. If this test starts failing, the SDK stopped echoing.
    """
    from mcp import Client
    from mcp.server import MCPServer

    stream = io.StringIO()
    configure_logging(level="DEBUG", clock=_Clock(), stream=stream)
    server = MCPServer("facts")

    @server.tool()
    async def ask(question: str) -> str:
        return "unreachable"

    async with Client(server, raise_exceptions=True) as client:
        result = await client.call_tool("ask", {"question": {"k": SENTINEL}})
    assert result.is_error is True
    assert SENTINEL in _text(result)
    assert SENTINEL not in stream.getvalue()


@pytest.mark.anyio
async def test_object_typed_argument_reaches_the_handler(
    restore_logging: None,
) -> None:
    from mcp import Client
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    stream = io.StringIO()
    configure_logging(level="DEBUG", clock=_Clock(), stream=stream)
    server = MCPServer("facts")

    @server.tool()
    async def ask(question: object) -> str:
        if not isinstance(question, str):
            raise ToolError("fixed validation text")
        return "ok"

    async with Client(server, raise_exceptions=True) as client:
        bad = await client.call_tool("ask", {"question": {"k": SENTINEL}})
        good = await client.call_tool("ask", {"question": "fine"})
        schema = (await client.list_tools()).tools[0].input_schema
    assert bad.is_error is True
    assert SENTINEL not in _text(bad)
    assert "fixed validation text" in _text(bad)
    assert SENTINEL not in stream.getvalue()
    assert good.is_error is False
    assert schema["properties"]["question"] in ({}, {"title": "Question"})
