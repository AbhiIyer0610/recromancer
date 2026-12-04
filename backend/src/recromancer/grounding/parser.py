"""Claim parser: a strict JSON object with a ``claims`` array, bare or fenced once.

Imports only ``domain`` and the standard library. Error messages name the failure
kind and never contain model text.
"""

from __future__ import annotations

import json
import re
from typing import Literal

from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.grounding.verifier import Claim

MAX_RAW_LENGTH = 20_000

_FENCE = re.compile(r"```(?:json)?[ \t]*\r?\n(?P<body>.*?)\r?\n[ \t]*```", re.DOTALL)

ParseFailure = Literal["too_long", "invalid_json", "not_object", "missing_claims"]


class Model_Output_Error(RecromancerError):  # noqa: N801
    """The model's raw text is not an acceptable claims object."""

    def __init__(self, kind: ParseFailure) -> None:
        super().__init__(ErrorCode.DEPENDENCY_UNAVAILABLE, kind)
        self.kind = kind
        self.failure_kind = kind


def parse_claims(raw: str) -> list[Claim]:
    """Parse raw model text into claims; drop non-conforming elements (R4.5)."""
    if len(raw) > MAX_RAW_LENGTH:
        raise Model_Output_Error("too_long")
    text = raw.strip()
    fenced = _FENCE.fullmatch(text)
    if fenced is not None:
        candidate = fenced.group("body")
        if "```" in candidate:
            raise Model_Output_Error("invalid_json")
    else:
        candidate = text
    try:
        doc = json.loads(candidate)
    except (json.JSONDecodeError, RecursionError):
        raise Model_Output_Error("invalid_json") from None
    if not isinstance(doc, dict):
        raise Model_Output_Error("not_object")
    elements = doc.get("claims")
    if not isinstance(elements, list):
        raise Model_Output_Error("missing_claims")
    claims: list[Claim] = []
    for element in elements:
        if not isinstance(element, dict):
            continue
        statement = element.get("statement")
        chunk_id = element.get("chunk_id")
        quote = element.get("quote")
        if (
            isinstance(statement, str)
            and isinstance(chunk_id, str)
            and isinstance(quote, str)
        ):
            claims.append(Claim(statement, chunk_id, quote))
    return claims
