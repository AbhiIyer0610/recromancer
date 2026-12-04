"""Reciprocal rank fusion over ranked Chunk_Id lists. Stdlib only; no project import."""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

__all__ = ["RRF_K", "fuse"]

RRF_K = 60  # fixed in code, never a Setting


def fuse(lists: Sequence[Sequence[str]], k: int) -> list[str]:
    """Fuse ranked lists of distinct chunk ids and return the first ``k`` ids.

    The fused score of an id is the sum over the lists containing it of
    ``1 / (RRF_K + rank)``, with ``rank`` one-based within that list. Scores are
    exact fractions, so equal scores compare equal whatever the summing order.
    The order is score descending, then id ascending in code-point order.

    Pure: no I/O, no randomness. A ``k`` below 1 returns an empty list.
    """
    if k < 1:
        return []
    scores: dict[str, Fraction] = {}
    for ranked in lists:
        for rank, chunk_id in enumerate(ranked, start=1):
            share = Fraction(1, RRF_K + rank)
            scores[chunk_id] = scores.get(chunk_id, Fraction(0)) + share
    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return ordered[:k]
