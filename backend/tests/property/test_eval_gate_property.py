"""Property 13: the Eval_Gate boolean is exactly its stated definition (task 1.9)."""

from __future__ import annotations

import eval_golden
from hypothesis import example, given
from hypothesis import strategies as st

ORIGINAL_IDS = tuple(f"orig-{i:02d}" for i in range(19))
LEXICAL_IDS = tuple(f"lex-{name}" for name in ("pr", "header", "config", "typo"))
ALL_IDS = ORIGINAL_IDS + LEXICAL_IDS

Outcomes = dict[str, tuple[bool, bool]]

# Independent (vector_passed, hybrid_passed) pair per question, all combinations.
outcomes_strategy = st.fixed_dictionaries(
    {qid: st.tuples(st.booleans(), st.booleans()) for qid in ALL_IDS}
)


def _by_hand(outcomes: Outcomes) -> bool:
    """The two-clause definition, written out directly from the assignment."""
    clause_a = True
    for qid in ORIGINAL_IDS:
        vector_passed, hybrid_passed = outcomes[qid]
        if vector_passed and not hybrid_passed:
            clause_a = False
    vector_lex = 0
    hybrid_lex = 0
    for qid in LEXICAL_IDS:
        vector_passed, hybrid_passed = outcomes[qid]
        vector_lex += 1 if vector_passed else 0
        hybrid_lex += 1 if hybrid_passed else 0
    clause_b = hybrid_lex > vector_lex
    return clause_a and clause_b


def _build(original: tuple[bool, bool], lexical: list[tuple[bool, bool]]) -> Outcomes:
    outcomes: Outcomes = {qid: original for qid in ORIGINAL_IDS}
    outcomes.update(zip(LEXICAL_IDS, lexical, strict=True))
    return outcomes


# Equal lexical pass counts (1 and 1): the strict inequality must fail the gate.
_EQUAL_LEX = _build(
    (True, True), [(True, True), (False, False), (False, False), (False, False)]
)
# Hybrid passes exactly one more lexical question: the gate passes.
_ONE_MORE_LEX = _build(
    (True, True), [(False, True), (False, False), (False, False), (False, False)]
)
# One Original_19 passes under vector only; clause (a) fails whatever clause (b) says.
_LOST_ORIGINAL = {**_ONE_MORE_LEX, ORIGINAL_IDS[0]: (True, False)}
# Every Original_19 passes under both, no lexical one under either: (b) alone fails.
_ORIGINAL_ONLY = _build((True, True), [(False, False)] * 4)


# Feature: hybrid-retrieval, Property 13: the Eval_Gate boolean is exactly its
# stated definition
# **Validates: Requirements 6.5, 6.6**
@given(outcomes_strategy)
@example(_EQUAL_LEX)
@example(_ONE_MORE_LEX)
@example(_LOST_ORIGINAL)
@example(_ORIGINAL_ONLY)
def test_eval_gate_is_exactly_its_stated_definition(outcomes: Outcomes) -> None:
    assert eval_golden.eval_gate(outcomes) is _by_hand(outcomes)


def test_boundary_examples_have_the_stated_gate_values() -> None:
    assert eval_golden.eval_gate(_EQUAL_LEX) is False
    assert eval_golden.eval_gate(_ONE_MORE_LEX) is True
    assert eval_golden.eval_gate(_LOST_ORIGINAL) is False
    assert eval_golden.eval_gate(_ORIGINAL_ONLY) is False
