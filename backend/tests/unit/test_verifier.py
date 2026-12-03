"""Example tests for the Citation_Verifier (grounded-chat R4.2, R4.3, R4.12)."""

from __future__ import annotations

import re

import pytest

from recromancer.grounding.verifier import (
    MIN_QUOTE_LENGTH,
    Claim,
    normalise_whitespace,
    verify_claim,
)
from tests.property.invariants import VALID_STATEMENT, scored_chunk

CHUNK_TEXT = "We removed the Redis cache because\nstale   reads\tcaused double charges."
QUOTE = "removed the Redis cache because"  # 31 characters
RETRIEVED = [
    scored_chunk("c1", CHUNK_TEXT),
    scored_chunk("c2", "Unrelated text about Kafka."),
]


def _verdict(
    *, statement: str = VALID_STATEMENT, chunk_id: str = "c1", quote: str = QUOTE
) -> bool:
    return verify_claim(Claim(statement, chunk_id, quote), RETRIEVED)


def test_verbatim_quote_is_accepted() -> None:
    assert _verdict() is True


def test_quote_of_19_rejected_and_20_accepted() -> None:
    twenty = CHUNK_TEXT[:MIN_QUOTE_LENGTH]
    assert len(twenty) == 20
    assert _verdict(quote=twenty) is True
    assert _verdict(quote=twenty[:19]) is False


@pytest.mark.parametrize("quote", ["", "   ", "\t\r\n "])
def test_empty_and_whitespace_only_quote_rejected(quote: str) -> None:
    assert _verdict(quote=quote) is False


@pytest.mark.parametrize("statement", ["", "   ", "\n"])
def test_empty_and_whitespace_only_statement_rejected(statement: str) -> None:
    assert _verdict(statement=statement) is False


def test_statement_length_boundary() -> None:
    assert _verdict(statement="a" * 500) is True
    assert _verdict(statement="a" * 501) is False
    assert _verdict(statement=" " + "a" * 500 + " ") is True  # stripped before counting


@pytest.mark.parametrize("statement", ["one\ntwo", "one\rtwo"])
def test_statement_with_line_break_rejected(statement: str) -> None:
    assert _verdict(statement=statement) is False


def test_absent_chunk_id_rejected() -> None:
    assert _verdict(chunk_id="missing") is False
    assert _verdict(chunk_id="C1") is False  # exact, case-sensitive


def test_quote_from_other_retrieved_chunk_rejected() -> None:
    other = "Unrelated text about Kafka."
    assert _verdict(chunk_id="c2", quote=other) is True
    assert _verdict(chunk_id="c1", quote=other) is False


def test_matching_is_case_sensitive() -> None:
    assert _verdict(quote=QUOTE.upper()) is False


def test_whitespace_runs_in_quote_and_chunk_are_normalised() -> None:
    assert _verdict(quote="  stale \n reads\t\tcaused  double charges  ") is True


def test_one_character_off_is_rejected() -> None:
    assert _verdict(quote="removed the Redis cache becaus3") is False


def test_normalise_whitespace_collapses_and_strips() -> None:
    assert normalise_whitespace(" \t a \r\n\u00a0b\u2003 ") == "a b"


def test_regex_whitespace_matches_isspace_for_every_code_point() -> None:
    """Design Risk 4: `\\s` and `str.isspace()` agree over 0..0x10FFFF."""
    pattern = re.compile(r"\s")
    disagreements = [
        cp
        for cp in range(0x110000)
        if (pattern.fullmatch(chr(cp)) is not None) != chr(cp).isspace()
    ]
    assert disagreements == []
