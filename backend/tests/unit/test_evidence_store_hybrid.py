"""FakeEvidenceStore.search_hybrid: invalid input (3.9) and message leaks (3.11)."""

from __future__ import annotations

from typing import Any

import pytest

from recromancer.domain.errors import ErrorCode, RecromancerError
from tests.contract.test_evidence_store_contract import BUNDLE, MODEL, _axis, _write_one
from tests.fakes import FakeEvidenceStore

pytestmark = pytest.mark.anyio

DIMENSIONS = 384
GOOD_VECTOR = _axis(0)
SECRET_QUERY = "SECRET-QUERY-TEXT-5512"
SECRET_CHUNK = "SECRET-CHUNK-TEXT-9271"


class _ExplodingChunks(dict[Any, Any]):
    """A chunk map that fails the test if anything reads it."""

    def items(self) -> Any:
        raise AssertionError("the store scanned its chunks before validating")


def _valid(**overrides: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "vector": GOOD_VECTOR,
        "query_text": "idempotency",
        "k": 8,
        "bundle_id": BUNDLE,
        "embedding_model": MODEL,
        "list_size": 20,
        "trigram_threshold": 0.3,
    }
    args.update(overrides)
    return args


_NAN = float("nan")
_INF = float("inf")

INVALID_CASES: list[tuple[str, dict[str, Any], str]] = [
    ("k-bool", {"k": True}, "k"),
    ("k-zero", {"k": 0}, "k"),
    ("k-51", {"k": 51}, "k"),
    ("k-float", {"k": 1.0}, "k"),
    ("k-str", {"k": "8"}, "k"),
    ("list-size-bool", {"list_size": True}, "list_size"),
    ("list-size-zero", {"list_size": 0}, "list_size"),
    ("list-size-201", {"list_size": 201}, "list_size"),
    ("list-size-float", {"list_size": 20.0}, "list_size"),
    ("threshold-bool", {"trigram_threshold": True}, "trigram_threshold"),
    ("threshold-str", {"trigram_threshold": "0.3"}, "trigram_threshold"),
    ("threshold-nan", {"trigram_threshold": _NAN}, "trigram_threshold"),
    ("threshold-inf", {"trigram_threshold": _INF}, "trigram_threshold"),
    ("threshold-negative", {"trigram_threshold": -0.01}, "trigram_threshold"),
    ("threshold-above-one", {"trigram_threshold": 1.01}, "trigram_threshold"),
    ("vector-short", {"vector": (1.0,) * (DIMENSIONS - 1)}, "dimensions"),
    ("vector-nan", {"vector": (_NAN,) + (1.0,) * (DIMENSIONS - 1)}, "finite"),
    ("vector-zero", {"vector": (0.0,) * DIMENSIONS}, "non-zero"),
    ("query-empty", {"query_text": ""}, "query_text"),
    ("query-blank", {"query_text": " \t\n "}, "query_text"),
]


@pytest.mark.parametrize(
    ("overrides", "field"),
    [(o, f) for _, o, f in INVALID_CASES],
    ids=[name for name, _, _ in INVALID_CASES],
)
async def test_invalid_input_raises_validation_error_without_scanning(
    overrides: dict[str, Any], field: str
) -> None:
    store = FakeEvidenceStore()
    await store.replace_item(_write_one("item-a", GOOD_VECTOR))
    store._chunks = _ExplodingChunks(store._chunks)
    with pytest.raises(RecromancerError) as info:
        await store.search_hybrid(**_valid(**overrides))
    assert info.value.code is ErrorCode.VALIDATION_ERROR
    assert field in info.value.message


async def test_boundary_values_are_accepted() -> None:
    store = FakeEvidenceStore()
    await store.replace_item(_write_one("item-a", GOOD_VECTOR))
    for k, list_size, threshold in ((1, 1, 0.0), (50, 200, 1.0), (8, 20, 1)):
        result = await store.search_hybrid(
            **_valid(k=k, list_size=list_size, trigram_threshold=threshold)
        )
        assert len(result.chunks) == 1


async def test_errors_do_not_leak_vector_components_or_texts() -> None:
    store = FakeEvidenceStore()
    await store.replace_item(_write_one("item-a", GOOD_VECTOR, text=SECRET_CHUNK))
    secret_vector = (0.123456789,) * (DIMENSIONS - 1)
    for overrides in (
        {"vector": secret_vector, "query_text": SECRET_QUERY},
        {"k": 99, "query_text": SECRET_QUERY},
        {"list_size": 0, "query_text": SECRET_QUERY},
        {"trigram_threshold": 7.77777, "query_text": SECRET_QUERY},
    ):
        with pytest.raises(RecromancerError) as info:
            await store.search_hybrid(**_valid(**overrides))
        message = info.value.message
        for forbidden in ("0.123456", "7.77777", SECRET_QUERY, SECRET_CHUNK):
            assert forbidden not in message
