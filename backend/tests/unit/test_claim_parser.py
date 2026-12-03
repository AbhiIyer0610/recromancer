"""Example tests for the Claim_Parser (grounded-chat requirement 4.4, 4.5, 4.12)."""

from __future__ import annotations

import json

import pytest

from recromancer.domain.errors import ErrorCode
from recromancer.grounding.parser import (
    MAX_RAW_LENGTH,
    Model_Output_Error,
    parse_claims,
)
from recromancer.grounding.verifier import Claim

OBJECT = json.dumps({"claims": [{"statement": "s", "chunk_id": "c1", "quote": "q"}]})
EXPECTED = [Claim("s", "c1", "q")]


def _kind(raw: str) -> str:
    with pytest.raises(Model_Output_Error) as info:
        parse_claims(raw)
    assert info.value.code is ErrorCode.DEPENDENCY_UNAVAILABLE
    return info.value.message


def test_bare_object_is_accepted_with_surrounding_whitespace() -> None:
    assert parse_claims(f" \n{OBJECT}\t\n") == EXPECTED


def test_json_fence_is_accepted() -> None:
    assert parse_claims(f"```json\n{OBJECT}\n```") == EXPECTED


def test_bare_fence_is_accepted_with_whitespace_outside() -> None:
    assert parse_claims(f"\n  ```\r\n{OBJECT}\r\n```  \n") == EXPECTED


def test_raw_length_boundary() -> None:
    padding = " " * (MAX_RAW_LENGTH - len(OBJECT))
    assert parse_claims(OBJECT + padding) == EXPECTED
    assert _kind(OBJECT + padding + " ") == "too_long"


def test_length_is_checked_before_strip() -> None:
    assert _kind(" " * (MAX_RAW_LENGTH + 1)) == "too_long"


@pytest.mark.parametrize(
    "raw",
    [
        f"Here you go:\n```json\n{OBJECT}\n```",
        f"```json\n{OBJECT}\n```\nHope that helps.",
        f"```json\n{OBJECT}\n```\n```json\n{OBJECT}\n```",
        f"```json\n{OBJECT}",
        f"```json\n{OBJECT}\n```\n```",
        "",
        "not json",
    ],
)
def test_prose_second_fence_unclosed_and_garbage_are_invalid_json(raw: str) -> None:
    assert _kind(raw) == "invalid_json"


@pytest.mark.parametrize("raw", ["[]", '"x"', "3", "null"])
def test_non_object_json(raw: str) -> None:
    assert _kind(raw) == "not_object"


@pytest.mark.parametrize(
    "raw", ["{}", '{"claims": "x"}', '{"claims": {}}', '{"claims": null}']
)
def test_missing_or_non_array_claims(raw: str) -> None:
    assert _kind(raw) == "missing_claims"


def test_empty_claims_returns_empty_list() -> None:
    assert parse_claims('{"claims": []}') == []


def test_malformed_elements_are_dropped_in_order_and_empty_strings_kept() -> None:
    raw = json.dumps(
        {
            "claims": [
                {"statement": "a", "chunk_id": "c1", "quote": "q1", "extra": 1},
                "text",
                {"statement": "b", "chunk_id": "c2"},
                {"statement": 1, "chunk_id": "c3", "quote": "q"},
                {"statement": "", "chunk_id": "", "quote": ""},
                {"statement": "z", "chunk_id": "c4", "quote": "q4"},
            ],
            "other": True,
        }
    )
    assert parse_claims(raw) == [
        Claim("a", "c1", "q1"),
        Claim("", "", ""),
        Claim("z", "c4", "q4"),
    ]


def test_error_messages_contain_no_model_text() -> None:
    secret = "SECRET-MODEL-TEXT"
    for raw in (secret, f'"{secret}"', f'{{"{secret}": 1}}', f"```\n{secret}\n```"):
        message = _kind(raw)
        assert secret not in message
        assert message in {"invalid_json", "not_object", "missing_claims"}
