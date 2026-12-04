"""Properties 1-5 of hybrid-retrieval: `FakeEvidenceStore.search_hybrid`.

The oracles below (tokeniser, trigram set, word similarity, ranking) are written in
this module from the prose specification. They do not import the fake's helpers.
"""

from __future__ import annotations

import dataclasses
import itertools
import string
from collections.abc import Sequence
from dataclasses import dataclass

import anyio
from hypothesis import example, given
from hypothesis import strategies as st

from recromancer.domain.evidence import EmbeddedChunk, ItemWrite
from tests.contract.test_evidence_store_contract import (
    BUNDLE,
    MODEL,
    T1,
    _chunk,
    _item,
)
from tests.fakes import FakeEvidenceStore, cosine_similarity

DIMS = 4
Vector = tuple[float, ...]
THRESHOLDS = (0.0, 0.2, 0.3, 0.6, 1.0)
VOCAB = ("alpha", "beta", "gamma", "delta")


@dataclass(frozen=True)
class Entry:
    item_id: str
    text: str
    vector: Vector

    @property
    def chunk_id(self) -> str:
        return f"{self.item_id}#0000"


# --- independent oracles -------------------------------------------------------------


def oracle_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    for ch in text.lower():
        if ("a" <= ch <= "z") or ("0" <= ch <= "9"):
            current.append(ch)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens


def oracle_grams(text: str) -> set[str]:
    padded = " " + text.lower() + " "
    return {"".join(t) for t in zip(padded, padded[1:], padded[2:], strict=False)}


def oracle_word_similarity(query: str, text: str) -> float:
    query_grams = oracle_grams(query)
    words = text.split()
    best = 0.0
    for start, stop in itertools.combinations(range(len(words) + 1), 2):
        window = oracle_grams(" ".join(words[start:stop]))
        best = max(best, len(query_grams & window) / len(query_grams))
    return best


def oracle_rank(scored: Sequence[tuple[float, str]], list_size: int) -> list[str]:
    ordered = sorted(scored, key=lambda pair: (-pair[0], pair[1]))
    return [chunk_id for _, chunk_id in ordered][:list_size]


def oracle_lists(
    entries: Sequence[Entry],
    query_vector: Vector,
    query_text: str,
    list_size: int,
    threshold: float,
) -> tuple[list[str], list[str], list[str]]:
    query_tokens = set(oracle_tokens(query_text))
    vector_scored = [
        (cosine_similarity(query_vector, e.vector), e.chunk_id) for e in entries
    ]
    fulltext_scored: list[tuple[float, str]] = []
    trigram_scored: list[tuple[float, str]] = []
    for e in entries:
        overlap = len(query_tokens & set(oracle_tokens(e.text)))
        if overlap > 0:
            fulltext_scored.append((float(overlap), e.chunk_id))
        similarity = oracle_word_similarity(query_text, e.text)
        if similarity >= threshold:
            trigram_scored.append((similarity, e.chunk_id))
    return (
        oracle_rank(vector_scored, list_size),
        oracle_rank(fulltext_scored, list_size),
        oracle_rank(trigram_scored, list_size),
    )


# --- store building ------------------------------------------------------------------


def _write(
    entry: Entry, bundle: str = BUNDLE, model: str = MODEL, title: str | None = None
) -> ItemWrite:
    item = _item(entry.item_id, title or f"title of {entry.item_id}")
    chunk = dataclasses.replace(_chunk(item, 0), text=entry.text)
    return ItemWrite(
        bundle_id=bundle,
        subject_handle="priya-raman",
        item=item,
        signature="sig",
        ingested_at=T1,
        chunks=(EmbeddedChunk(chunk, entry.vector, model),),
    )


def build_store(
    entries: Sequence[Entry],
    *,
    out_of_scope: Sequence[tuple[Entry, str, str, str]] = (),
) -> FakeEvidenceStore:
    """Seed a store. `out_of_scope` rows are (entry, workspace, bundle, model)."""
    shared: dict[str, object] = {}
    store = FakeEvidenceStore(dimensions=DIMS, shared=shared)

    async def seed() -> None:
        for entry in entries:
            await store.replace_item(_write(entry))
        for entry, workspace, bundle, model in out_of_scope:
            writer = FakeEvidenceStore(
                dimensions=DIMS,
                workspace_id=workspace,
                shared=shared,
            )
            await writer.replace_item(_write(entry, bundle=bundle, model=model))

    anyio.run(seed)
    return store


# --- strategies ----------------------------------------------------------------------

_component = st.floats(min_value=-1.0, max_value=1.0)
_lead = st.one_of(
    st.floats(min_value=0.5, max_value=1.0), st.floats(min_value=-1.0, max_value=-0.5)
)
vectors = st.tuples(_lead, _component, _component, _component)
_lower = string.ascii_lowercase


@dataclass(frozen=True)
class LexicalCase:
    entries: tuple[Entry, ...]
    query_vector: Vector
    query_text: str
    list_size: int
    threshold: float


@st.composite
def lexical_cases(draw: st.DrawFn) -> LexicalCase:
    texts = draw(
        st.lists(
            st.text(alphabet=_lower + " ", min_size=1, max_size=60),
            min_size=0,
            max_size=15,
        )
    )
    for _ in range(draw(st.integers(0, 3))):
        if texts:
            texts.append(draw(st.sampled_from(texts)))  # forces score ties
    order = draw(st.permutations(list(range(len(texts)))))
    vecs = draw(st.lists(vectors, min_size=len(texts), max_size=len(texts)))
    entries = tuple(Entry(f"i{n:02d}", texts[n], vecs[n]) for n in order)
    pool = [w for t in texts for w in t.split()]
    picked = draw(st.lists(st.sampled_from(pool), max_size=3)) if pool else []
    filler = draw(
        st.lists(
            st.text(alphabet=_lower, min_size=1, max_size=6), min_size=1, max_size=2
        )
    )
    words = draw(st.permutations(picked + filler))
    return LexicalCase(
        entries=entries,
        query_vector=draw(vectors),
        query_text=" ".join(words),
        list_size=draw(st.integers(1, 20)),
        threshold=draw(st.sampled_from(THRESHOLDS)),
    )


_Q: Vector = (1.0, 0.0, 0.0, 0.0)
_TIE_CASE = LexicalCase(
    entries=(
        Entry("i1", "alpha", (1.0, 1.0, 0.0, 0.0)),
        Entry("i0", "alpha", (1.0, 1.0, 0.0, 0.0)),
    ),
    query_vector=_Q,
    query_text="alpha",
    list_size=5,
    threshold=0.3,
)


# Feature: hybrid-retrieval, Property 1: the fake's lexical lists match an independent
# re-ranking oracle
@given(case=lexical_cases())
@example(case=_TIE_CASE)
def test_lexical_lists_match_independent_oracle(case: LexicalCase) -> None:
    """**Validates: Requirements 3.2, 3.8**"""
    store = build_store(case.entries)
    got = store.hybrid_lists(
        case.query_vector,
        case.query_text,
        BUNDLE,
        MODEL,
        case.list_size,
        case.threshold,
    )
    want = oracle_lists(
        case.entries,
        case.query_vector,
        case.query_text,
        case.list_size,
        case.threshold,
    )
    assert got[1] == want[1]
    assert got[2] == want[2]
    assert got[0] == want[0]


# Feature: hybrid-retrieval, Property 2: a Lexical_Only_Hit's similarity is its true
# cosine similarity
@st.composite
def lexical_only_cases(draw: st.DrawFn) -> tuple[Vector, list[Entry], Entry, int]:
    q = draw(st.tuples(*[st.floats(min_value=0.5, max_value=1.0) for _ in range(DIMS)]))
    # Exactly orthogonal to q, so its cosine similarity is 0 and it ranks last.
    orthogonal: Vector = (-q[1], q[0], -q[3], q[2])
    needle = Entry("needle", "mmm", orthogonal)
    count = draw(st.integers(2, 8))
    noise = draw(
        st.lists(
            st.tuples(*[st.floats(min_value=-1.0, max_value=1.0) for _ in range(DIMS)]),
            min_size=count,
            max_size=count,
        )
    )
    others = [
        Entry(
            f"o{n}",
            "zzz yyy",
            tuple(a + 0.1 * b for a, b in zip(q, noise[n], strict=True)),
        )
        for n in range(count)
    ]
    return q, others, needle, draw(st.integers(1, count))


@given(case=lexical_only_cases())
def test_lexical_only_hit_similarity_is_true_cosine(
    case: tuple[Vector, list[Entry], Entry, int],
) -> None:
    """**Validates: Requirements 3.6**"""
    query, others, needle, list_size = case
    store = build_store([*others, needle])

    async def run() -> tuple[list[str], list[str], list[str], dict[str, float]]:
        vector_ids, fulltext_ids, trigram_ids = store.hybrid_lists(
            query, "mmm", BUNDLE, MODEL, list_size, 0.3
        )
        result = await store.search_hybrid(
            query, "mmm", 50, BUNDLE, MODEL, list_size, 0.3
        )
        return (
            vector_ids,
            fulltext_ids,
            trigram_ids,
            {s.chunk.chunk_id: s.similarity for s in result.chunks},
        )

    vector_ids, fulltext_ids, trigram_ids, got = anyio.run(run)
    lexical_only = (set(fulltext_ids) | set(trigram_ids)) - set(vector_ids)
    assert lexical_only == {needle.chunk_id}
    assert needle.chunk_id in got
    by_id = {e.chunk_id: e for e in [*others, needle]}
    for chunk_id in lexical_only:
        want = max(-1.0, min(1.0, cosine_similarity(query, by_id[chunk_id].vector)))
        assert abs(got[chunk_id] - want) <= 1e-6


# Feature: hybrid-retrieval, Property 3: no list contains an out-of-scope chunk
@given(
    query_text=st.text(alphabet=_lower, min_size=3, max_size=10),
    query_vector=vectors,
    list_size=st.integers(1, 5),
    threshold=st.sampled_from(THRESHOLDS),
)
@example(query_text="needle", query_vector=_Q, list_size=1, threshold=0.0)
def test_no_list_contains_an_out_of_scope_chunk(
    query_text: str, query_vector: Vector, list_size: int, threshold: float
) -> None:
    """**Validates: Requirements 3.3, 3.12**"""
    bait = {
        "other-ws": ("other", BUNDLE, MODEL),
        "other-bundle": ("default", "bundle-b", MODEL),
        "other-model": ("default", BUNDLE, "model-y"),
    }
    store = build_store(
        [Entry("in-scope", query_text, query_vector)],
        out_of_scope=[
            (Entry(item_id, query_text, query_vector), *scope)
            for item_id, scope in bait.items()
        ],
    )

    async def run() -> list[str]:
        result = await store.search_hybrid(
            query_vector, query_text, 50, BUNDLE, MODEL, list_size, threshold
        )
        return [s.chunk.chunk_id for s in result.chunks]

    lists = store.hybrid_lists(
        query_vector, query_text, BUNDLE, MODEL, list_size, threshold
    )
    for ids in lists:
        assert set(ids) <= {"in-scope#0000"}
    assert set(anyio.run(run)) <= {"in-scope#0000"}


# Feature: hybrid-retrieval, Property 4: best_vector_similarity is the true maximum over
# the list_size-bounded Vector_List
@st.composite
def best_cases(draw: st.DrawFn) -> tuple[list[Entry], Vector, str, int, int]:
    count = draw(st.integers(0, 60))
    vecs = draw(st.lists(vectors, min_size=count, max_size=count))
    texts = draw(
        st.lists(
            st.lists(st.sampled_from(VOCAB), min_size=1, max_size=3).map(" ".join),
            min_size=count,
            max_size=count,
        )
    )
    entries = [Entry(f"i{n:02d}", texts[n], vecs[n]) for n in range(count)]
    return (
        entries,
        draw(vectors),
        draw(st.sampled_from([*VOCAB, "absent"])),
        draw(st.integers(1, 200)),
        draw(st.integers(1, 5)),
    )


_FUSED_OUT = (
    [
        Entry("a-best", "zzz", (1.0, 0.0, 0.0, 0.0)),
        Entry("b-lexical", "alpha", (1.0, 1.0, 0.0, 0.0)),
    ],
    _Q,
    "alpha",
    20,
    1,
)


@given(case=best_cases())
@example(case=_FUSED_OUT)
def test_best_vector_similarity_is_bounded_vector_list_maximum(
    case: tuple[list[Entry], Vector, str, int, int],
) -> None:
    """**Validates: Requirements 3.7**"""
    entries, query, query_text, list_size, k = case
    store = build_store(entries)

    async def run() -> float | None:
        result = await store.search_hybrid(
            query, query_text, k, BUNDLE, MODEL, list_size, 0.3
        )
        return result.best_vector_similarity

    got = anyio.run(run)
    top = sorted((cosine_similarity(query, e.vector) for e in entries), reverse=True)
    want = max(top[:list_size], default=None)
    if want is None:
        assert got is None
    else:
        assert got is not None
        assert abs(got - want) <= 1e-9


# Feature: hybrid-retrieval, Property 5: the fused result is empty iff every list
# is empty
@st.composite
def emptiness_cases(
    draw: st.DrawFn,
) -> tuple[list[Entry], list[Entry], Vector, str, float]:
    query = draw(vectors)
    query_text = draw(st.sampled_from([*VOCAB, "absent"]))
    in_scope = [
        Entry(f"i{n}", draw(st.sampled_from([*VOCAB, "other words"])), draw(vectors))
        for n in range(draw(st.integers(0, 6)))
    ]
    bait = [Entry(f"b{n}", query_text, query) for n in range(draw(st.integers(0, 4)))]
    return in_scope, bait, query, query_text, draw(st.sampled_from(THRESHOLDS))


@given(case=emptiness_cases())
@example(case=([], [Entry("b0", "alpha", _Q)], _Q, "alpha", 0.0))
def test_fused_result_is_empty_iff_every_list_is_empty(
    case: tuple[list[Entry], list[Entry], Vector, str, float],
) -> None:
    """**Validates: Requirements 3.10**"""
    in_scope, bait, query, query_text, threshold = case
    store = build_store(
        in_scope,
        out_of_scope=[(b, "default", "bundle-b", MODEL) for b in bait],
    )

    async def run() -> tuple[int, float | None]:
        result = await store.search_hybrid(
            query, query_text, 8, BUNDLE, MODEL, 20, threshold
        )
        return len(result.chunks), result.best_vector_similarity

    count, best = anyio.run(run)
    lists = oracle_lists(in_scope, query, query_text, 20, threshold)
    all_empty = not any(lists)
    assert (count == 0) == all_empty
    if all_empty:
        assert best is None
