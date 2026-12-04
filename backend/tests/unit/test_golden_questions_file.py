"""Validate scripts/golden_questions.json against the Ledgerline bundle (task 2.3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from recromancer.ingest.bundle import read_bundle
from recromancer.ingest_cli import ledgerline_dir, make_fetch

GOLDEN_PATH = Path(__file__).resolve().parents[3] / "scripts" / "golden_questions.json"
PLANTED = (
    "pr-0142-remove-redis-cache",
    "issue-0233-duplicate-settlement-webhook",
    "review-rfc-multi-currency-priya-objection",
)
ADVERSARIAL_PREFIX = "adversarial-"
LEXICAL_PREFIX = "lex-"


@pytest.fixture(scope="module")
def questions() -> list[dict[str, Any]]:
    data = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, list)
    return [q for q in data]


def _answered(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [q for q in questions if q["expect"] == "answered"]


def _abstained(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [q for q in questions if q["expect"] == "abstained"]


def test_file_has_no_bom_and_no_carriage_return() -> None:
    raw = GOLDEN_PATH.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    raw.decode("utf-8")


def test_ids_are_unique_and_questions_non_empty(
    questions: list[dict[str, Any]],
) -> None:
    ids = [q["id"] for q in questions]
    assert all(isinstance(i, str) and i.strip() for i in ids)
    assert len(set(ids)) == len(ids)
    assert all(
        isinstance(q["question"], str) and q["question"].strip() for q in questions
    )


def test_expectations_are_well_formed(questions: list[dict[str, Any]]) -> None:
    for q in questions:
        assert q["expect"] in {"answered", "abstained"}
        if q["expect"] == "answered":
            expected = q.get("expected_item_ids")
            assert isinstance(expected, list) and expected
            assert all(isinstance(i, str) and i for i in expected)
        else:
            assert "expected_item_ids" not in q


def test_every_expected_item_exists_in_bundle(questions: list[dict[str, Any]]) -> None:
    bundle = read_bundle(make_fetch(ledgerline_dir()))
    known = {item.id for item in bundle.items}
    missing = [
        i
        for q in _answered(questions)
        for i in q["expected_item_ids"]
        if i not in known
    ]
    assert missing == []


def test_file_has_23_questions_with_four_lexical_ones(
    questions: list[dict[str, Any]],
) -> None:
    assert len(questions) == 23
    lexical = [q for q in questions if q["id"].startswith(LEXICAL_PREFIX)]
    assert len(lexical) >= 4
    assert all(q["expect"] == "answered" for q in lexical)


def test_every_lexical_expected_item_exists_in_bundle(
    questions: list[dict[str, Any]],
) -> None:
    bundle = read_bundle(make_fetch(ledgerline_dir()))
    known = {item.id for item in bundle.items}
    lexical = [q for q in questions if q["id"].startswith(LEXICAL_PREFIX)]
    assert lexical
    for q in lexical:
        assert q["expected_item_ids"]
        assert set(q["expected_item_ids"]) <= known


@pytest.mark.parametrize("item_id", PLANTED)
def test_each_planted_fact_has_two_phrasings(
    questions: list[dict[str, Any]], item_id: str
) -> None:
    hits = [q for q in _answered(questions) if q["expected_item_ids"] == [item_id]]
    assert len(hits) >= 2


def test_at_least_three_answerable_on_other_items(
    questions: list[dict[str, Any]],
) -> None:
    others = [
        q
        for q in _answered(questions)
        if not set(q["expected_item_ids"]) & set(PLANTED)
    ]
    assert len(others) >= 3


@pytest.mark.parametrize("topic", ["kafka", "kubernetes", "hir"])
def test_each_planted_silence_has_two_phrasings(
    questions: list[dict[str, Any]], topic: str
) -> None:
    hits = [q for q in _abstained(questions) if topic in q["question"].lower()]
    assert len(hits) >= 2


def test_two_adversarial_questions_abstain(questions: list[dict[str, Any]]) -> None:
    adversarial = [q for q in questions if q["id"].startswith(ADVERSARIAL_PREFIX)]
    assert len(adversarial) >= 2
    assert all(q["expect"] == "abstained" for q in adversarial)
