"""Property 6: the hybrid gate depends only on best vector similarity vs the floor.

Validates: Requirements 4.3, 4.9.

The store is a recording stub that returns a prescribed `HybridResult`, so each
case constructs the relationship between `best_vector_similarity` and the floor
exactly (below, one float step below, equal, above, or `None`), with and without
a planted lexically perfect chunk.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

import anyio
from hypothesis import example, given
from hypothesis import strategies as st

from recromancer.domain.evidence import Chunk, HybridResult, ScoredChunk, SourceLocator
from recromancer.service.ask import AskResult, AskService
from recromancer.service.prompting import ABSTENTION_MESSAGE
from tests.fakes import FakeChatModel, FakeClock, FakeEmbedder, FakeEvidenceStore

BUNDLE = "ledgerline"
TS = datetime(2026, 1, 1, tzinfo=UTC)
PERFECT_TEXT = "Idempotency-Key header is required on every settlement request."
GOOD_TEXT = "The cache layer was removed because invalidation caused stale reads."

Relation = Literal["below", "one_step_below", "equal", "above", "none"]


def make_scored(chunk_id: str, text: str, similarity: float) -> ScoredChunk:
    chunk = Chunk(
        chunk_id=chunk_id,
        position=0,
        item_id=f"item-{chunk_id}",
        kind="doc",
        author="priya",
        timestamp=TS,
        text=text,
        locator=SourceLocator(f"item-{chunk_id}", 0, len(text), None, "docs/a.md"),
    )
    return ScoredChunk(
        bundle_id=BUNDLE,
        chunk=chunk,
        embedding_model="fake-embed-v1",
        title="t",
        similarity=similarity,
    )


class RecordingHybridStore(FakeEvidenceStore):
    """Returns a fixed `HybridResult` and remembers the object it returned."""

    def __init__(self, result: HybridResult) -> None:
        super().__init__()
        self.result = result
        self.returned: list[HybridResult] = []

    async def search_hybrid(
        self,
        vector: object,
        query_text: str,
        k: int,
        bundle_id: str,
        embedding_model: str,
        list_size: int,
        trigram_threshold: float,
    ) -> HybridResult:
        self.returned.append(self.result)
        return self.result


def make_hybrid_service(
    store: FakeEvidenceStore, chat: FakeChatModel, floor: float
) -> AskService:
    return AskService(
        embedder=FakeEmbedder(),
        store=store,
        chat_model=chat,
        bundle_id=BUNDLE,
        k=8,
        similarity_floor=floor,
        max_tokens=321,
        clock=FakeClock(),
        retrieval_mode="hybrid",
        retrieval_list_size=20,
        trigram_threshold=0.3,
    )


@dataclass(frozen=True)
class GateCase:
    relation: Relation
    floor: float
    best: float | None
    plant_perfect: bool


def best_for(relation: Relation, floor: float) -> float | None:
    if relation == "none":
        return None
    if relation == "equal":
        return floor
    if relation == "one_step_below":
        return math.nextafter(floor, -math.inf)
    if relation == "below":
        return max(-1.0, floor - 0.25)
    return min(1.0, floor + 0.25)


@st.composite
def gate_cases(draw: st.DrawFn) -> GateCase:
    relation: Relation = draw(
        st.sampled_from(["below", "one_step_below", "equal", "above", "none"])
    )
    floor = draw(st.floats(min_value=-0.7, max_value=0.7, allow_nan=False))
    plant = draw(st.booleans())
    return GateCase(relation, floor, best_for(relation, floor), plant)


def run_case(case: GateCase) -> tuple[AskResult, FakeChatModel]:
    good = make_scored("good", GOOD_TEXT, 0.5)
    chunks = [good]
    if case.plant_perfect:
        chunks.insert(0, make_scored("lex", PERFECT_TEXT, 1.0))
    store = RecordingHybridStore(HybridResult(tuple(chunks), case.best))
    chat = FakeChatModel(['{"claims":[]}'])
    service = make_hybrid_service(store, chat, case.floor)

    async def run() -> AskResult:
        return await service.ask(PERFECT_TEXT, request_id="r")

    return anyio.run(run), chat


# Feature: hybrid-retrieval, Property 6: the hybrid gate depends only on best vector
# similarity versus the floor
@given(case=gate_cases())
@example(case=GateCase("one_step_below", 0.6, best_for("one_step_below", 0.6), True))
@example(case=GateCase("none", 0.0, None, True))
@example(case=GateCase("equal", 0.6, 0.6, True))
def test_hybrid_gate_depends_only_on_best_similarity_versus_floor(
    case: GateCase,
) -> None:
    result, chat = run_case(case)
    if case.best is None or case.best < case.floor:
        assert result == AskResult("abstained", ABSTENTION_MESSAGE, ())
        assert result.answer == ABSTENTION_MESSAGE and result.citations == ()
        assert chat.calls == []
    else:
        assert len(chat.calls) == 1
