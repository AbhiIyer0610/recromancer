"""Property 7: once the gate passes, the Retrieved_Set is the store's Fused_Order.

Validates: Requirements 4.4.

A recording store wrapper captures the `HybridResult` it returned; the prompt the
service sent to the Chat_Model must equal the prompt rendered from exactly those
chunks, in that order, with the low-similarity Lexical_Only_Hit still present.
"""

from __future__ import annotations

import anyio
from hypothesis import given
from hypothesis import strategies as st

from recromancer.domain.evidence import HybridResult, ScoredChunk
from recromancer.service.prompting import render_user_prompt
from tests.fakes import FakeChatModel
from tests.property.test_hybrid_gate_property import (
    RecordingHybridStore,
    make_hybrid_service,
    make_scored,
)

QUESTION = "why was the cache layer removed?"


@st.composite
def passing_cases(draw: st.DrawFn) -> tuple[float, list[ScoredChunk]]:
    floor = draw(st.floats(min_value=-0.5, max_value=0.5, allow_nan=False))
    extra = draw(
        st.lists(st.floats(min_value=-1.0, max_value=1.0, allow_nan=False), max_size=4)
    )
    # Position 0 is a Lexical_Only_Hit below the floor; position 1 is above it, so
    # the Fused_Order is not sorted by similarity and a re-sort would change it.
    sims = [floor - 0.3, floor + 0.3, *extra]
    ids = draw(
        st.lists(
            st.text(alphabet="abcdefgh", min_size=1, max_size=3),
            min_size=len(sims),
            max_size=len(sims),
            unique=True,
        )
    )
    chunks = [
        make_scored(chunk_id, f"Chunk {chunk_id} says something distinct {n}.", sim)
        for n, (chunk_id, sim) in enumerate(zip(ids, sims, strict=True))
    ]
    return floor, chunks


# Feature: hybrid-retrieval, Property 7: once the gate passes, the Retrieved_Set is
# the store's Fused_Order, unmodified
@given(case=passing_cases())
def test_retrieved_set_is_the_fused_order_unmodified(
    case: tuple[float, list[ScoredChunk]],
) -> None:
    floor, chunks = case
    best = max(c.similarity for c in chunks)
    store = RecordingHybridStore(HybridResult(tuple(chunks), best))
    chat = FakeChatModel(['{"claims":[]}'])
    service = make_hybrid_service(store, chat, floor)

    async def run() -> None:
        await service.ask(QUESTION, request_id="r")

    anyio.run(run)
    (returned,) = store.returned
    assert len(chat.calls) == 1
    assert chat.calls[0][1] == render_user_prompt(list(returned.chunks), QUESTION)
    assert chunks[0].similarity < floor  # the Lexical_Only_Hit is still in the prompt
    assert f'chunk_id="{chunks[0].chunk.chunk_id}"' in chat.calls[0][1]
