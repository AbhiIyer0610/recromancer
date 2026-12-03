"""Properties 5 to 7 of grounded-chat: the Citation_Verifier's headline guarantees.

Mutation_Checks (task 1.4, hashes recorded in tasks.md): skipping whitespace
normalisation fails Property 7; skipping the Retrieved_Set membership check fails
Property 6; accepting a quote one deleted character away from a substring fails
Property 5.
"""

from __future__ import annotations

from hypothesis import given

from recromancer.grounding.verifier import Claim
from tests.property.invariants import VALID_STATEMENT, assert_verdict, scored_chunk
from tests.property.strategies import (
    FabricationCase,
    OutsideCase,
    RewrapCase,
    fabrication_cases,
    outside_cases,
    rewrap_cases,
)


# Feature: grounded-chat, Property 5: A fabricated quote is never accepted
@given(case=fabrication_cases())
def test_fabricated_quote_is_never_accepted(case: FabricationCase) -> None:
    """**Validates: Requirements 4.8, 4.11**"""
    retrieved = [scored_chunk("c1", case.chunk_text)]
    assert_verdict(Claim(VALID_STATEMENT, "c1", case.quote), retrieved, expected=False)


# Feature: grounded-chat, Property 6: A quote from outside the Retrieved_Set is
# never accepted
@given(case=outside_cases())
def test_quote_from_outside_retrieved_set_is_never_accepted(case: OutsideCase) -> None:
    """**Validates: Requirements 4.9, 4.11**"""
    retrieved = [scored_chunk(chunk_id, text) for chunk_id, text in case.retrieved]
    claim = Claim(VALID_STATEMENT, case.claim_chunk_id, case.quote)
    assert_verdict(claim, retrieved, expected=False)


# Feature: grounded-chat, Property 7: Re-wrapping whitespace in a verbatim quote is
# still accepted
@given(case=rewrap_cases())
def test_rewrapped_whitespace_is_still_accepted(case: RewrapCase) -> None:
    """**Validates: Requirements 4.10, 4.11**"""
    retrieved = [scored_chunk("c1", case.chunk_text)]
    assert_verdict(Claim(VALID_STATEMENT, "c1", case.quote), retrieved, expected=True)
