"""Property tests for the MCP tool logic (recromancer-mcp, Properties 1 to 5).

Oracles and generators live in this file and import nothing from the code under test
except the functions being tested.
"""

from __future__ import annotations

import io
import logging
import re
import string
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone

import anyio
import pytest
from hypothesis import given
from hypothesis import strategies as st

from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.domain.evidence import ItemKind
from recromancer.mcp.tools import (
    FRIENDLY_FAILURE_MESSAGE,
    MAX_BODY_CHARS,
    RECONSTRUCTION_LABEL,
    GhostTools,
    ToolFailure,
    ToolInputError,
    clean_item_id,
    clean_question,
    format_answer,
    format_evidence,
)
from recromancer.observability import configure_logging
from recromancer.service.ask import AskResult, Citation
from tests.fakes_api import FakeClock, counter_ids
from tests.fakes_mcp import BUNDLE_ID, FakeAsker, RaisingStore, make_item

SENTINEL = "SENTINEL-MCP-PROP-b41d97"
_KINDS: list[ItemKind] = ["commit", "pull_request", "review", "issue", "doc"]
_ID_FIRST = string.ascii_lowercase + string.digits
_ID_REST = _ID_FIRST + "._-"
_SOURCE_LINE = re.compile(
    r"^\[(\d+)\] (\S+) \((\w+), (.*), "
    r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)\): (.*)$"
)


def _repeat(seed: str, n: int) -> str:
    return (seed * (n // len(seed) + 1))[:n]


# --- Property 1: answer format ---------------------------------------------------

_item_ids = st.from_regex(r"[a-z0-9][a-z0-9._-]{2,63}", fullmatch=True)
_authors = st.text(
    alphabet=string.ascii_letters + string.digits + " \t._-\u00e9", min_size=1
).filter(lambda s: s.strip() != "")
_quotes = (
    st.text(alphabet=string.ascii_letters + string.digits + " .,;:'-", min_size=1)
    .map(lambda s: " ".join(s.split()))
    .filter(bool)
)
_statements = st.text(alphabet=string.ascii_letters + " ", min_size=1).map(
    lambda s: s.strip() or "x"
)
_zones = st.sampled_from(
    [UTC, timezone(timedelta(hours=5, minutes=30)), timezone(timedelta(hours=-8))]
)
_times = st.datetimes(
    min_value=datetime(2000, 1, 1), max_value=datetime(2100, 1, 1)
).flatmap(lambda naive: _zones.map(lambda zone: naive.replace(tzinfo=zone)))


@st.composite
def _answered_results(draw: st.DrawFn) -> AskResult:
    k = draw(st.integers(min_value=1, max_value=5))
    citations = tuple(
        Citation(
            chunk_id=f"c{n}",
            item_id=draw(_item_ids),
            quote=draw(_quotes),
            kind=draw(st.sampled_from(_KINDS)),
            author=draw(_authors),
            timestamp=draw(_times),
            url=None,
            path="x.md",
        )
        for n in range(1, k + 1)
    )
    answer = "\n".join(f"{draw(_statements)} [{n}]" for n in range(1, k + 1))
    return AskResult("answered", answer, citations)


def _expected_date(moment: datetime) -> str:
    utc = moment.astimezone(UTC)
    return (
        f"{utc.year:04d}-{utc.month:02d}-{utc.day:02d}"
        f"T{utc.hour:02d}:{utc.minute:02d}:{utc.second:02d}Z"
    )


# Feature: recromancer-mcp, Property 1: the answer text lists every source in order
# and ends with the reconstruction label
@given(result=_answered_results())
def test_answer_format(result: AskResult) -> None:
    """**Validates: Requirements 1.3**"""
    text = format_answer(result)
    head, separator, tail = text.partition("\n\nSources:\n")
    assert separator
    assert head == result.answer
    block, label_separator, label = tail.rpartition("\n\n")
    assert label_separator
    assert label == RECONSTRUCTION_LABEL
    lines = block.split("\n")
    assert len(lines) == len(result.citations)
    pairs = zip(lines, result.citations, strict=True)
    for number, (line, citation) in enumerate(pairs, 1):
        match = _SOURCE_LINE.match(line)
        assert match is not None
        assert int(match.group(1)) == number
        assert match.group(2) == citation.item_id
        assert match.group(3) == citation.kind
        assert match.group(4) == " ".join(citation.author.split())
        assert match.group(5) == _expected_date(citation.timestamp)
        assert match.group(6) == citation.quote


# --- Property 2: truncation ------------------------------------------------------

_BODY_SIZES = st.one_of(
    st.sampled_from([0, 1, 3999, 4000, 4001, 20000]),
    st.integers(min_value=0, max_value=9000),
)


# Feature: recromancer-mcp, Property 2: the evidence body is cut at 4000 characters
# and the marker appears if and only if something was cut
@given(
    size=_BODY_SIZES,
    seed=st.text(alphabet=string.ascii_letters + " ", min_size=1, max_size=20),
)
def test_evidence_truncation(size: int, seed: str) -> None:
    """**Validates: Requirements 2.3**"""
    body = _repeat(seed, size)
    text = format_evidence(make_item(body=body))
    header, separator, rest = text.partition("\n\n")
    assert separator
    assert header.startswith("Title: ")
    marker = f"\n[truncated: showing the first 4000 of {size} characters]"
    if size > MAX_BODY_CHARS:
        assert rest.endswith(marker)
        shown = rest[: -len(marker)]
    else:
        assert "[truncated" not in rest
        shown = rest
    assert len(shown) == min(size, 4000)
    assert body.startswith(shown)


# --- Property 3: question validation ---------------------------------------------

_PADDING = st.text(alphabet=" \t\n\r\u00a0\u2003", max_size=6)
_QUESTION_SIZES = st.one_of(
    st.sampled_from([0, 1, 2, 999, 1000, 1001]),
    st.integers(min_value=0, max_value=1100),
)


# Feature: recromancer-mcp, Property 3: a question is accepted exactly when its
# stripped length is 1 to 1000, and the stripped text is returned
@given(
    size=_QUESTION_SIZES,
    seed=st.text(alphabet=string.ascii_letters, min_size=1, max_size=10),
    left=_PADDING,
    right=_PADDING,
)
def test_question_validation(size: int, seed: str, left: str, right: str) -> None:
    """**Validates: Requirements 1.2**"""
    core = _repeat(seed, size)
    value = left + core + right
    if 1 <= size <= 1000:
        assert clean_question(value) == core
    else:
        with pytest.raises(ToolInputError):
            clean_question(value)


@given(
    value=st.one_of(
        st.none(),
        st.integers(),
        st.binary(),
        st.lists(st.text(max_size=5), max_size=3),
        st.dictionaries(st.text(max_size=5), st.integers(), max_size=3),
    )
)
def test_non_string_question_rejected(value: object) -> None:
    """**Validates: Requirements 1.2**"""
    with pytest.raises(ToolInputError):
        clean_question(value)


# --- Property 5: item id validation ----------------------------------------------


def _oracle_item_id(value: str) -> bool:
    return (
        3 <= len(value) <= 64
        and value[0] in _ID_FIRST
        and all(ch in _ID_REST for ch in value[1:])
    )


# Feature: recromancer-mcp, Property 5: an item id is accepted exactly when it fully
# matches the API pattern, with no stripping
@given(
    value=st.one_of(
        st.text(alphabet=_ID_REST + "A \n\u00e9", max_size=70),
        st.text(alphabet=_ID_REST, min_size=2, max_size=66).map(lambda s: s + "\n"),
        st.integers(min_value=2, max_value=66).map(lambda n: "a" * n),
    )
)
def test_item_id_validation(value: str) -> None:
    """**Validates: Requirements 2.2**"""
    if _oracle_item_id(value):
        assert clean_item_id(value) == value
    else:
        with pytest.raises(ToolInputError):
            clean_item_id(value)


# --- Property 4: failure mapping -------------------------------------------------


@contextmanager
def _captured_logs() -> Iterator[io.StringIO]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    stream = io.StringIO()
    configure_logging(level="DEBUG", clock=FakeClock(), stream=stream)
    try:
        yield stream
    finally:
        root.handlers[:] = handlers
        root.setLevel(level)


@st.composite
def _exceptions(draw: st.DrawFn) -> Exception:
    message = SENTINEL + draw(st.text(max_size=20))
    kind = draw(st.sampled_from(["runtime", "os", "value", "recromancer"]))
    if kind == "runtime":
        return RuntimeError(message)
    if kind == "os":
        return OSError(message)
    if kind == "value":
        return ValueError(message)
    return RecromancerError(draw(st.sampled_from(list(ErrorCode))), message)


async def _both_tools_fail(error: Exception) -> list[str]:
    ghost = GhostTools(
        FakeAsker(error=error),
        RaisingStore(error),
        bundle_id=BUNDLE_ID,
        new_id=counter_ids("req"),
    )
    texts: list[str] = []
    try:
        await ghost.ask_priya(f"question {SENTINEL}")
    except ToolFailure as failure:
        texts.append(str(failure))
        assert failure.__cause__ is None
    try:
        await ghost.read_evidence("pr-0142")
    except ToolFailure as failure:
        texts.append(str(failure))
        assert failure.__cause__ is None
    return texts


# Feature: recromancer-mcp, Property 4: any collaborator exception becomes the fixed
# friendly failure and no raw text reaches the error or the log
@given(error=_exceptions())
def test_failure_mapping(error: Exception) -> None:
    """**Validates: Requirements 1.5, 2.5, 4.3**"""
    with _captured_logs() as stream:
        texts = anyio.run(_both_tools_fail, error)
    assert texts == [FRIENDLY_FAILURE_MESSAGE, FRIENDLY_FAILURE_MESSAGE]
    assert SENTINEL not in stream.getvalue()
    assert "pr-0142" not in stream.getvalue()
