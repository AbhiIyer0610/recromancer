"""Example tests for the RRF Fuser."""

from __future__ import annotations

from fractions import Fraction

from recromancer.grounding.fusion import RRF_K, fuse


def test_all_lists_empty_returns_empty() -> None:
    assert fuse([[], [], []], 5) == []


def test_single_nonempty_list_keeps_its_order() -> None:
    assert fuse([[], ["b", "a", "c"], []], 10) == ["b", "a", "c"]


def test_second_in_all_three_lists_beats_first_in_one_list() -> None:
    lists = [["A", "B"], ["C", "B"], ["D", "B"]]
    assert fuse(lists, 10) == ["B", "A", "C", "D"]


def test_fused_score_uses_constant_60() -> None:
    assert RRF_K == 60
    first_list = ["A", *[f"g{i:02d}" for i in range(38)], "B"]  # A rank 1, B rank 40
    second_list = [f"h{i:02d}" for i in range(39)] + ["B"]  # B rank 40
    out = fuse([first_list, second_list], 100)
    score_a = Fraction(1, 61)
    score_b = Fraction(2, 100)
    assert score_b > score_a  # true for K=60, false for K=1
    assert out[:2] == ["B", "A"]
