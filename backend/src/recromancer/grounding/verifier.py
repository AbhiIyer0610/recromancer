"""Citation verifier: accept a claim only if its quote is verbatim in a retrieved chunk.

Pure and deterministic. Imports only ``domain`` and the standard library. No case
folding, Unicode normalisation or fuzzy matching.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from recromancer.domain.evidence import ScoredChunk

MIN_QUOTE_LENGTH = 20
MAX_STATEMENT_LENGTH = 500

_WHITESPACE_RUN = re.compile(r"\s+")


@dataclass(frozen=True)
class Claim:
    """One claim: a statement, the chunk it cites and a verbatim quote."""

    statement: str
    chunk_id: str
    quote: str


def normalise_whitespace(text: str) -> str:
    """Replace every run of ``str.isspace()`` characters by one space; strip the ends.

    ``\\s`` on ``str`` patterns matches exactly the ``str.isspace()`` code points
    (verified over 0..0x10FFFF by ``test_verifier.py``).
    """
    return _WHITESPACE_RUN.sub(" ", text).strip()


def verify_claim(claim: Claim, retrieved: Sequence[ScoredChunk]) -> bool:
    """Return True iff all four conditions of requirement 4.2 hold. Never raises."""
    statement = claim.statement.strip()
    if not 1 <= len(statement) <= MAX_STATEMENT_LENGTH:
        return False
    if "\r" in statement or "\n" in statement:
        return False
    cited = next((s for s in retrieved if s.chunk.chunk_id == claim.chunk_id), None)
    if cited is None:
        return False
    quote = normalise_whitespace(claim.quote)
    if len(quote) < MIN_QUOTE_LENGTH:
        return False
    return quote in normalise_whitespace(cited.chunk.text)
