"""Property tests for the RRF Fuser (hybrid-retrieval, Properties 8 to 12)."""

from __future__ import annotations

from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from recromancer.grounding.fusion import fuse
from tests.property.invariants import rrf_oracle, rrf_scores
from tests.property.strategies import (
    FUSION_POOL,
    TwoOfThreeCase,
    fusion_lists,
    tied_fusion_lists,
    two_of_three_cases,
)

_K = st.integers(min_value=1, max_value=50)


# Feature: hybrid-retrieval, Property 8: fuse equals the RRF_Oracle
@given(lists=fusion_lists(), k=_K)
def test_fuse_equals_rrf_oracle(lists: list[list[str]], k: int) -> None:
    """**Validates: Requirements 5.1**"""
    assert fuse(lists, k) == rrf_oracle(lists, k)


# Feature: hybrid-retrieval, Property 9: fuse is deterministic and invariant to
# order-preserving renaming
@given(
    lists=st.one_of(fusion_lists(), tied_fusion_lists()),
    k=_K,
    non_ascii=st.booleans(),
    order=st.permutations([0, 1, 2]),
)
def test_fuse_is_deterministic_and_rename_invariant(
    lists: list[list[str]], k: int, non_ascii: bool, order: list[int]
) -> None:
    """**Validates: Requirements 5.2**"""
    first = fuse(lists, k)
    assert fuse(lists, k) == first

    ranked_pool = sorted(FUSION_POOL)
    base = 0x4E00 if non_ascii else 0
    rename = {
        old: (chr(base + i) if non_ascii else f"{i:03d}")
        for i, old in enumerate(ranked_pool)
    }
    renamed = [[rename[x] for x in ranked] for ranked in lists]
    assert fuse(renamed, k) == [rename[x] for x in first]

    # The score is a sum over lists, so the order of the lists must not matter.
    assert fuse([lists[i] for i in order], k) == first


# Feature: hybrid-retrieval, Property 10: fuse output is a deduplicated, size-bounded
# subset of the union
@given(lists=fusion_lists(), k=_K)
def test_fuse_output_is_deduplicated_bounded_subset_of_union(
    lists: list[list[str]], k: int
) -> None:
    """**Validates: Requirements 5.3**"""
    out = fuse(lists, k)
    union = {x for ranked in lists for x in ranked}
    assert len(set(out)) == len(out)
    assert set(out) <= union
    assert len(out) == min(k, len(union))


# Feature: hybrid-retrieval, Property 11: a chunk in two lists at rank r outranks a
# chunk in one list at rank r
@given(case=two_of_three_cases())
def test_chunk_in_two_lists_outranks_chunk_in_one_list(case: TwoOfThreeCase) -> None:
    """**Validates: Requirements 5.4**"""
    assert Fraction(2, 60 + case.rank) > Fraction(1, 60 + case.rank)
    out = fuse(case.lists, 100)
    assert case.x_id > case.y_id  # a score tie would favour Y
    assert out.index(case.x_id) < out.index(case.y_id)


# Feature: hybrid-retrieval, Property 12: ties break by Chunk_Id ascending
# code-point order
@given(lists=tied_fusion_lists(), k=_K)
def test_ties_break_by_chunk_id_ascending(lists: list[list[str]], k: int) -> None:
    """**Validates: Requirements 5.5**"""
    scores = rrf_scores(lists)
    out = fuse(lists, k)
    assert all(x in scores for x in out)  # ids absent from every list never appear
    for left, right in zip(out, out[1:], strict=False):
        if scores[left] == scores[right]:
            assert left < right
    # The generator forces p and q (rank 1 of lists 0 and 1) to tie exactly.
    p, q = lists[0][0], lists[1][0]
    assert scores[p] == scores[q]
    if p in out and q in out:
        assert (out.index(p) < out.index(q)) == (p < q)
