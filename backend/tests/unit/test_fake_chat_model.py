"""Unit tests for `FakeChatModel` and `ScoredChunk` (grounded-chat task 1.2)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime

import anyio
import pytest

from recromancer.domain.evidence import Chunk, ScoredChunk, SourceLocator
from recromancer.service.ports import ChatModel
from tests.fakes import FakeChatModel


def _scored() -> ScoredChunk:
    chunk = Chunk(
        chunk_id="c1",
        position=0,
        item_id="item-1",
        kind="doc",
        author="ana",
        timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        text="hello",
        locator=SourceLocator("item-1", 0, 5, None, "docs/a.md"),
    )
    return ScoredChunk("b", chunk, "m", "Title", 0.5)


def test_script_consumed_in_order_and_last_repeats() -> None:
    model: ChatModel = FakeChatModel(["a", "b"])

    async def run() -> list[str]:
        return [await model.complete("s", "u", 10) for _ in range(4)]

    assert anyio.run(run) == ["a", "b", "b", "b"]


def test_calls_recorded_in_order_and_model_id_read_only() -> None:
    fake = FakeChatModel(["x"], model_id="m-1")

    async def run() -> None:
        await fake.complete("s1", "u1", 1)
        await fake.complete("s2", "u2", 2)

    anyio.run(run)
    assert fake.calls == [("s1", "u1", 1), ("s2", "u2", 2)]
    assert fake.model_id == "m-1"
    assert FakeChatModel(["x"]).model_id == "fake-chat-v1"
    with pytest.raises(AttributeError):
        fake.model_id = "other"  # type: ignore[misc]


def test_scored_chunk_construction_and_frozen() -> None:
    scored = _scored()
    assert (scored.bundle_id, scored.title, scored.similarity) == ("b", "Title", 0.5)
    assert scored.chunk.chunk_id == "c1"
    assert scored.embedding_model == "m"
    with pytest.raises(dataclasses.FrozenInstanceError):
        scored.similarity = 1.0  # type: ignore[misc]
