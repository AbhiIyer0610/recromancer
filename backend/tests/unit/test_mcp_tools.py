"""Unit tests for ``recromancer.mcp.tools`` (recromancer-mcp, task 3)."""

from __future__ import annotations

import ast
import io
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

import recromancer.mcp
from recromancer.api.routes import ask as api_ask
from recromancer.api.routes import evidence as api_evidence
from recromancer.mcp import tools
from recromancer.mcp.tools import (
    FRIENDLY_FAILURE_MESSAGE,
    INVALID_ITEM_ID_MESSAGE,
    INVALID_QUESTION_MESSAGE,
    NOT_FOUND_MESSAGE,
    RECONSTRUCTION_LABEL,
    GhostTools,
    ToolFailure,
    ToolInputError,
    clean_item_id,
    clean_question,
    format_date,
)
from recromancer.observability import configure_logging
from recromancer.service.ask import AskResult
from recromancer.service.prompting import ABSTENTION_MESSAGE
from tests.fakes import FakeEvidenceStore
from tests.fakes_api import FakeClock, counter_ids, log_records, records_for
from tests.fakes_mcp import (
    BUNDLE_ID,
    FakeAsker,
    RaisingStore,
    answered,
    make_item,
    seed,
)

SENTINEL = "SENTINEL-MCP-TOOLS-5c20e8"


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    stream = io.StringIO()
    configure_logging(level="DEBUG", clock=FakeClock(), stream=stream)
    yield stream
    root.handlers[:] = handlers
    root.setLevel(level)


def _tools(
    asker: FakeAsker | None = None, store: FakeEvidenceStore | None = None
) -> tuple[GhostTools, FakeAsker, FakeEvidenceStore]:
    use_asker = asker or FakeAsker(answered(2))
    use_store = store or FakeEvidenceStore()
    ghost = GhostTools(
        use_asker, use_store, bundle_id=BUNDLE_ID, new_id=counter_ids("req")
    )
    return ghost, use_asker, use_store


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a", "a"),
        ("  padded question  ", "padded question"),
        ("x" * 1000, "x" * 1000),
        ("\u00a0\tspaced\n", "spaced"),
    ],
)
def test_question_accepted(value: str, expected: str) -> None:
    assert clean_question(value) == expected


@pytest.mark.parametrize(
    "value",
    ["", "   ", "\n\t", "x" * 1001, " " + "x" * 1001, None, 7, b"q", ["q"], {"q": 1}],
)
def test_question_rejected(value: object) -> None:
    with pytest.raises(ToolInputError) as caught:
        clean_question(value)
    assert str(caught.value) == INVALID_QUESTION_MESSAGE


@pytest.mark.parametrize("value", ["abc", "a1.b-c_d", "a" * 64, "pr-0142"])
def test_item_id_accepted(value: str) -> None:
    assert clean_item_id(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "ab",
        "a" * 65,
        ".abc",
        "-abc",
        "_abc",
        "ABC",
        "abc\n",
        " abc",
        "a b",
        None,
        5,
    ],
)
def test_item_id_rejected(value: object) -> None:
    with pytest.raises(ToolInputError) as caught:
        clean_item_id(value)
    assert str(caught.value) == INVALID_ITEM_ID_MESSAGE


@pytest.mark.anyio
async def test_answered_text_exact_example() -> None:
    ghost, _, _ = _tools()
    text = await ghost.ask_priya("why?")
    assert text == (
        "Statement 1. [1]\n"
        "Statement 2. [2]\n"
        "\n"
        "Sources:\n"
        "[1] item-0001 (pull_request, priya-raman, 2025-03-14T09:30:05Z): "
        "quoted text 1\n"
        "[2] item-0002 (pull_request, priya-raman, 2025-03-14T09:30:05Z): "
        "quoted text 2\n"
        "\n"
        "Note: this is an AI reconstruction from the recorded work, never the person."
    )
    assert text.endswith(RECONSTRUCTION_LABEL)


@pytest.mark.anyio
async def test_abstained_returns_fixed_message() -> None:
    asker = FakeAsker(AskResult("abstained", ABSTENTION_MESSAGE, ()))
    ghost, _, _ = _tools(asker)
    text = await ghost.ask_priya("why?")
    assert text == ABSTENTION_MESSAGE
    assert "Sources:" not in text


@pytest.mark.anyio
async def test_answered_without_citations_fails_closed(
    log_stream: io.StringIO,
) -> None:
    asker = FakeAsker(AskResult("answered", "Unsupported claim. [1]", ()))
    ghost, _, _ = _tools(asker)
    with pytest.raises(ToolFailure) as caught:
        await ghost.ask_priya("why?")
    assert str(caught.value) == FRIENDLY_FAILURE_MESSAGE
    assert "Unsupported" not in log_stream.getvalue()


@pytest.mark.anyio
async def test_ask_receives_stripped_question_and_fresh_ids() -> None:
    ghost, asker, _ = _tools()
    await ghost.ask_priya("  first  ")
    await ghost.ask_priya("second")
    assert [q for q, _ in asker.calls] == ["first", "second"]
    ids = [r for _, r in asker.calls]
    assert ids == ["req-0001", "req-0002"]


@pytest.mark.anyio
async def test_invalid_inputs_do_not_reach_collaborators() -> None:
    store = RaisingStore(RuntimeError("never"))
    asker = FakeAsker(answered(1))
    ghost, _, _ = _tools(asker, store)
    for bad_question in ("", "x" * 1001, {"k": SENTINEL}):
        with pytest.raises(ToolInputError):
            await ghost.ask_priya(bad_question)
    for bad_id in ("BAD", "abc\n", {"k": SENTINEL}):
        with pytest.raises(ToolInputError):
            await ghost.read_evidence(bad_id)
    assert asker.calls == []
    assert store.get_item_calls == 0


@pytest.mark.anyio
async def test_evidence_text_exact_example() -> None:
    store = FakeEvidenceStore()
    await seed(store, make_item("pr-0142"))
    ghost, _, _ = _tools(store=store)
    assert await ghost.read_evidence("pr-0142") == (
        "Title: Remove the cache\n"
        "Author: priya-raman\n"
        "Date: 2025-03-14T09:30:05Z\n"
        "\n"
        "The cache was removed because it served stale balances."
    )


@pytest.mark.anyio
async def test_evidence_truncation_marker_text() -> None:
    store = FakeEvidenceStore()
    await seed(store, make_item("long-item", body="b" * 4001))
    await seed(store, make_item("edge-item", body="b" * 4000))
    ghost, _, _ = _tools(store=store)
    long_text = await ghost.read_evidence("long-item")
    assert long_text.endswith(
        "\n" + "b" * 4000 + "\n[truncated: showing the first 4000 of 4001 characters]"
    )
    edge_text = await ghost.read_evidence("edge-item")
    assert edge_text.endswith("\n\n" + "b" * 4000)
    assert "[truncated" not in edge_text


@pytest.mark.anyio
async def test_evidence_reads_only_configured_bundle() -> None:
    store = FakeEvidenceStore()
    await seed(store, make_item("shared-id", title="Other bundle"), "other-bundle")
    ghost, _, _ = _tools(store=store)
    with pytest.raises(ToolInputError) as caught:
        await ghost.read_evidence("shared-id")
    assert str(caught.value) == NOT_FOUND_MESSAGE


@pytest.mark.anyio
async def test_not_found_fixed_message_does_not_echo_id() -> None:
    ghost, _, _ = _tools()
    with pytest.raises(ToolInputError) as caught:
        await ghost.read_evidence("missing-item")
    assert str(caught.value) == NOT_FOUND_MESSAGE
    assert "missing-item" not in str(caught.value)


@pytest.mark.anyio
async def test_store_failure_is_friendly(log_stream: io.StringIO) -> None:
    ghost, _, _ = _tools(store=RaisingStore(RuntimeError(SENTINEL)))
    with pytest.raises(ToolFailure) as caught:
        await ghost.read_evidence("pr-0142")
    assert str(caught.value) == FRIENDLY_FAILURE_MESSAGE
    assert SENTINEL not in str(caught.value)
    assert SENTINEL not in log_stream.getvalue()
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


@pytest.mark.anyio
async def test_failure_log_fields_exact(log_stream: io.StringIO) -> None:
    ghost, _, _ = _tools(FakeAsker(error=OSError(SENTINEL)))
    with pytest.raises(ToolFailure):
        await ghost.ask_priya(f"question {SENTINEL}")
    records = records_for(log_stream, "recromancer.mcp.tools")
    assert len(records) == 1
    assert set(records[0]) == {
        "timestamp",
        "level",
        "logger",
        "message",
        "tool",
        "request_id",
        "exception_class",
    }
    assert records[0]["message"] == "mcp_tool_failed"
    assert records[0]["tool"] == "ask_priya"
    assert records[0]["request_id"] == "req-0001"
    assert records[0]["exception_class"] == "OSError"


@pytest.mark.anyio
async def test_sentinels_not_logged(log_stream: io.StringIO) -> None:
    ghost, _, _ = _tools(
        FakeAsker(error=ValueError(f"raw {SENTINEL}")),
        RaisingStore(ValueError(f"raw {SENTINEL}")),
    )
    with pytest.raises(ToolFailure):
        await ghost.ask_priya(f"question {SENTINEL}")
    with pytest.raises(ToolFailure):
        await ghost.read_evidence("pr-0142")
    assert log_records(log_stream)
    assert SENTINEL not in log_stream.getvalue()
    assert "pr-0142" not in log_stream.getvalue()


def test_invalid_messages_equal_api_constants() -> None:
    assert INVALID_QUESTION_MESSAGE == api_ask.INVALID_QUESTION_MESSAGE
    assert INVALID_ITEM_ID_MESSAGE == api_evidence.INVALID_ITEM_ID_MESSAGE
    assert tools.MIN_QUESTION_LENGTH == api_ask.MIN_QUESTION_LENGTH
    assert tools.MAX_QUESTION_LENGTH == api_ask.MAX_QUESTION_LENGTH
    assert tools.ITEM_ID_PATTERN.pattern == api_evidence.ITEM_ID_PATTERN.pattern
    assert tools.TIMESTAMP_FORMAT == api_ask.TIMESTAMP_FORMAT


def test_date_format_equals_api_format() -> None:
    value = make_item().timestamp
    assert format_date(value) == api_ask.format_timestamp(value)


def test_fixed_messages_are_ascii() -> None:
    for text in (
        INVALID_QUESTION_MESSAGE,
        INVALID_ITEM_ID_MESSAGE,
        NOT_FOUND_MESSAGE,
        FRIENDLY_FAILURE_MESSAGE,
        RECONSTRUCTION_LABEL,
        ABSTENTION_MESSAGE,
    ):
        assert text.isascii()


def test_mcp_init_imports_nothing() -> None:
    source = Path(recromancer.mcp.__file__ or "").read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)]


def test_tools_module_imports_no_sdk() -> None:
    source = Path(tools.__file__).read_text(encoding="utf-8")
    roots: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    assert "mcp" not in roots
