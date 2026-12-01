"""Embedder adapter over fastembed.

`fastembed` (and through it onnxruntime) is imported only inside the two functions
that touch the real library, never at module level, so importing this module cannot
crash a process.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Callable, Iterable, Sequence
from typing import Any, Protocol

import anyio.to_thread

from recromancer.domain.errors import ErrorCode, RecromancerError

BATCH_SIZE = 64
_NORM_TOLERANCE = 1e-4


class _TextModel(Protocol):
    def embed(
        self, documents: Sequence[str], batch_size: int = ...
    ) -> Iterable[Any]: ...


ModelFactory = Callable[[str, str | None, bool], _TextModel]


def _model_kwargs(cache_dir: str | None, offline: bool) -> dict[str, object]:
    kwargs: dict[str, object] = {"cache_dir": cache_dir}
    if offline:
        kwargs["local_files_only"] = True
    return kwargs


def _default_model_factory(
    model_id: str, cache_dir: str | None, offline: bool
) -> _TextModel:  # pragma: no cover
    from fastembed import TextEmbedding

    kwargs: dict[str, Any] = _model_kwargs(cache_dir, offline)
    model: _TextModel = TextEmbedding(model_name=model_id, **kwargs)
    return model


def _lookup_dimensions(model_id: str) -> int:  # pragma: no cover
    from fastembed import TextEmbedding

    for entry in TextEmbedding.list_supported_models():
        if entry.get("model") == model_id:
            return int(entry["dim"])
    raise RecromancerError(
        ErrorCode.DEPENDENCY_UNAVAILABLE, f"embedding model {model_id} is not supported"
    )


def _normalise(vector: list[float], model_id: str) -> list[float]:
    if not all(math.isfinite(x) for x in vector):
        raise RecromancerError(
            ErrorCode.DEPENDENCY_UNAVAILABLE,
            f"embedding model {model_id} returned a non-finite value",
        )
    norm = math.sqrt(sum(x * x for x in vector))
    if not math.isfinite(norm) or norm == 0:
        raise RecromancerError(
            ErrorCode.DEPENDENCY_UNAVAILABLE,
            f"embedding model {model_id} returned a vector with an unusable norm",
        )
    if abs(norm - 1.0) > _NORM_TOLERANCE:
        return [x / norm for x in vector]
    return vector


class FastembedEmbedder:
    def __init__(
        self,
        *,
        model_id: str,
        cache_dir: str | None,
        offline: bool,
        model_factory: ModelFactory | None = None,
        dimensions_lookup: Callable[[str], int] | None = None,
    ) -> None:
        self._model_id = model_id
        self._cache_dir = cache_dir
        self._offline = offline
        self._factory: ModelFactory = model_factory or _default_model_factory
        self._lookup: Callable[[str], int] = dimensions_lookup or _lookup_dimensions
        self._dimensions: int | None = None
        self._model: _TextModel | None = None
        self._lock = threading.Lock()

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        if self._dimensions is None:
            self._dimensions = self._lookup(self._model_id)
        return self._dimensions

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return await anyio.to_thread.run_sync(self._embed_sync, list(texts))

    def _load_model(self) -> _TextModel:
        with self._lock:
            if self._model is None:
                try:
                    self._model = self._factory(
                        self._model_id, self._cache_dir, self._offline
                    )
                except Exception:
                    raise RecromancerError(
                        ErrorCode.DEPENDENCY_UNAVAILABLE,
                        f"embedding model {self._model_id} could not be loaded",
                    ) from None
            return self._model

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        model = self._load_model()
        expected = self.dimensions
        out: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start : start + BATCH_SIZE]
            try:
                raw = [
                    [float(x) for x in item.tolist()]
                    for item in model.embed(batch, batch_size=BATCH_SIZE)
                ]
            except Exception:
                raise RecromancerError(
                    ErrorCode.DEPENDENCY_UNAVAILABLE,
                    f"embedding model {self._model_id} failed to embed",
                ) from None
            if len(raw) != len(batch):
                raise RecromancerError(
                    ErrorCode.DEPENDENCY_UNAVAILABLE,
                    f"embedding model {self._model_id} returned {len(raw)} vectors "
                    f"for {len(batch)} texts",
                )
            for vector in raw:
                if len(vector) != expected:
                    raise RecromancerError(
                        ErrorCode.DEPENDENCY_UNAVAILABLE,
                        f"embedding model {self._model_id} returned {len(vector)} "
                        f"dimensions, expected {expected}",
                    )
                out.append(_normalise(vector, self._model_id))
        return out
