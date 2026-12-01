"""Unit tests (FE) for the fastembed adapter. No fastembed or onnxruntime import."""

from __future__ import annotations

import ast
import math
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import anyio
import pytest
from hypothesis import given
from hypothesis import strategies as st

import recromancer
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.embed.fastembed_embedder import FastembedEmbedder, _model_kwargs
from recromancer.service.ports import Embedder

pytestmark = pytest.mark.anyio

MODEL_ID = "test/model"
DIM = 4
SENTINEL = "SENTINEL-secret-text-9137"


class _Vec:
    def __init__(self, values: list[float]) -> None:
        self._values = values

    def tolist(self) -> list[float]:
        return list(self._values)


class _FakeModel:
    def __init__(self, vector: list[float] | None = None, fail: bool = False) -> None:
        self.batches: list[int] = []
        self.batch_sizes: list[int] = []
        self.thread_ids: list[int] = []
        self._vector = vector
        self._fail = fail

    def embed(self, documents: Sequence[str], batch_size: int = 256) -> list[_Vec]:
        self.thread_ids.append(threading.get_ident())
        self.batches.append(len(documents))
        self.batch_sizes.append(batch_size)
        if self._fail:
            raise RuntimeError(f"boom {documents[0]}")
        if self._vector is not None:
            return [_Vec(self._vector) for _ in documents]
        return [
            _Vec([float(int(d.split("-")[1])) + 1.0, 0.0, 0.0, 0.0]) for d in documents
        ]


class _Factory:
    def __init__(self, model: _FakeModel) -> None:
        self.model = model
        self.calls: list[tuple[str, str | None, bool]] = []

    def __call__(
        self, model_id: str, cache_dir: str | None, offline: bool
    ) -> _FakeModel:
        self.calls.append((model_id, cache_dir, offline))
        return self.model


def _embedder(
    factory: Any,
    dim: int = DIM,
    offline: bool = False,
    lookups: list[str] | None = None,
) -> FastembedEmbedder:
    def lookup(model_id: str) -> int:
        if lookups is not None:
            lookups.append(model_id)
        return dim

    return FastembedEmbedder(
        model_id=MODEL_ID,
        cache_dir="/cache",
        offline=offline,
        model_factory=factory,
        dimensions_lookup=lookup,
    )


def test_typed_as_embedder_port() -> None:
    embedder: Embedder = FastembedEmbedder(
        model_id=MODEL_ID,
        cache_dir=None,
        offline=False,
        dimensions_lookup=lambda _m: DIM,
    )
    assert embedder.model_id == MODEL_ID
    assert embedder.dimensions == DIM


async def test_batches_order_and_worker_thread() -> None:
    model = _FakeModel()
    embedder = _embedder(_Factory(model))
    texts = [f"t-{i}" for i in range(150)]
    out = await embedder.embed(texts)
    assert model.batches == [64, 64, 22]
    assert model.batch_sizes == [64, 64, 64]
    assert len(out) == 150
    assert all(v == [1.0, 0.0, 0.0, 0.0] for v in out)
    assert set(model.thread_ids) and threading.get_ident() not in model.thread_ids


async def test_order_preserved() -> None:
    class Ordered(_FakeModel):
        def embed(self, documents: Sequence[str], batch_size: int = 256) -> list[_Vec]:
            return [_Vec([1.0, float(int(d)), 0.0, 0.0]) for d in documents]

    out = await _embedder(_Factory(Ordered())).embed([str(i) for i in range(70)])
    ratios = [v[1] / v[0] for v in out]
    assert ratios == sorted(ratios)
    assert len(ratios) == 70


async def test_empty_input_touches_nothing() -> None:
    factory = _Factory(_FakeModel())
    lookups: list[str] = []
    assert await _embedder(factory, lookups=lookups).embed([]) == []
    assert factory.calls == []
    assert lookups == []


async def test_dimension_mismatch_names_both_numbers() -> None:
    embedder = _embedder(_Factory(_FakeModel(vector=[1.0] * 383)), dim=384)
    with pytest.raises(RecromancerError) as info:
        await embedder.embed(["a"])
    assert "383" in info.value.message and "384" in info.value.message


async def test_failing_factory_maps_to_dependency_unavailable() -> None:
    def broken(model_id: str, cache_dir: str | None, offline: bool) -> _FakeModel:
        raise OSError("/secret/path")

    with pytest.raises(RecromancerError) as info:
        await _embedder(broken).embed(["a"])
    err = info.value
    assert err.code is ErrorCode.DEPENDENCY_UNAVAILABLE
    assert MODEL_ID in err.message
    assert "/secret/path" not in err.message
    assert err.__cause__ is None and err.__suppress_context__ is True


async def test_offline_flag_reaches_factory() -> None:
    factory = _Factory(_FakeModel(vector=[1.0, 0.0, 0.0, 0.0]))
    await _embedder(factory, offline=True).embed(["a"])
    assert factory.calls == [(MODEL_ID, "/cache", True)]


def test_model_kwargs_mapping() -> None:
    assert _model_kwargs("/c", True) == {"cache_dir": "/c", "local_files_only": True}
    assert "local_files_only" not in _model_kwargs("/c", False)
    assert _model_kwargs(None, False) == {"cache_dir": None}


@given(
    st.lists(
        st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
        min_size=DIM,
        max_size=DIM,
    ).filter(lambda v: any(abs(x) > 1e-3 for x in v))
)
def test_non_zero_vectors_come_back_unit_norm(vector: list[float]) -> None:
    embedder = _embedder(_Factory(_FakeModel(vector=vector)))
    out = anyio.run(embedder.embed, ["x"])
    assert abs(math.sqrt(sum(x * x for x in out[0])) - 1.0) < 1e-3


@pytest.mark.parametrize("bad", [[0.0] * DIM, [1.0, float("nan"), 0.0, 0.0]])
async def test_zero_and_nan_vectors_rejected(bad: list[float]) -> None:
    with pytest.raises(RecromancerError):
        await _embedder(_Factory(_FakeModel(vector=bad))).embed(["a"])


async def test_model_constructed_once() -> None:
    factory = _Factory(_FakeModel(vector=[1.0, 0.0, 0.0, 0.0]))
    embedder = _embedder(factory)
    await embedder.embed(["a"])
    await embedder.embed(["b"])
    assert len(factory.calls) == 1


async def test_errors_do_not_echo_input_text() -> None:
    def broken(model_id: str, cache_dir: str | None, offline: bool) -> _FakeModel:
        raise RuntimeError(SENTINEL)

    cases = [
        _embedder(broken),
        _embedder(_Factory(_FakeModel(fail=True))),
        _embedder(_Factory(_FakeModel(vector=[1.0, 0.0]))),
    ]
    for embedder in cases:
        with pytest.raises(RecromancerError) as info:
            await embedder.embed([f"x-{SENTINEL}"])
        assert SENTINEL not in info.value.message


def test_fastembed_imported_only_inside_functions_under_embed() -> None:
    root = Path(recromancer.__file__).parent
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        nested: set[int] = set()
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
                nested.update(id(n) for n in ast.walk(fn))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            if any(n == "fastembed" or n.startswith("fastembed.") for n in names):
                assert "embed" in path.relative_to(root).parts[:1], str(path)
                assert id(node) in nested, f"module-level fastembed import in {path}"
