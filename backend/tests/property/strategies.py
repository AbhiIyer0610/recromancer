"""Shared Hypothesis strategies for property tests.

``migration_sets()`` never produces SQL that starts with ``FAIL_MARKER`` (the fake
store's failure injection), so Properties 4 and 5 stay deterministic.
``migration_sets_with_failures()`` always contains at least one such file.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import string
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from hypothesis import strategies as st

from recromancer.db.runner import Migration
from recromancer.domain.evidence import EvidenceItem, FetchBytes, ItemKind
from recromancer.ingest.bundle import content_hash
from tests.fakes import FAIL_MARKER
from tests.property.invariants import to_crlf

__all__ = [
    "FabricationCase",
    "GeneratedBundle",
    "OutsideCase",
    "RewrapCase",
    "bundles",
    "chunk_params",
    "chunk_texts",
    "evidence_items",
    "fabrication_cases",
    "fetch_from",
    "long_lf_texts",
    "migration_sets",
    "migration_sets_with_failures",
    "outside_cases",
    "rewrap_cases",
]

# No "-" here, so no SQL comment (and hence no FAIL_MARKER) can be formed.
_SAFE_ALPHABET = string.ascii_letters + string.digits + " \t\n;(),_'"
_WHITESPACE = " \t\n"
_NAME_ALPHABET = string.ascii_lowercase + string.digits + "_"
_MAX_FILES = 8


def _make(name: str, sql: str) -> Migration:
    return Migration(name, sql, hashlib.sha256(sql.encode("utf-8")).hexdigest())


def _safe_text() -> st.SearchStrategy[str]:
    return st.text(alphabet=_SAFE_ALPHABET, max_size=40).filter(
        lambda sql: not sql.lstrip().startswith(FAIL_MARKER)
    )


@st.composite
def _sql(draw: st.DrawFn) -> str:
    """Safe SQL; about one file in four is blank or whitespace-only."""
    kind = draw(st.integers(0, 7))
    if kind == 0:
        return ""
    if kind == 1:
        return draw(st.text(alphabet=_WHITESPACE, min_size=1, max_size=6))
    return draw(_safe_text())


@st.composite
def _numbers(draw: st.DrawFn) -> list[int]:
    """Distinct increasing numbers from 1..9999; gaps are the norm."""
    chosen = draw(st.sets(st.integers(1, 9999), max_size=_MAX_FILES))
    return sorted(chosen)


@st.composite
def _names(draw: st.DrawFn) -> list[str]:
    numbers = draw(_numbers())
    words = [
        draw(st.text(alphabet=_NAME_ALPHABET, min_size=1, max_size=8)) for _ in numbers
    ]
    return [
        f"{number:04d}_{word}.sql" for number, word in zip(numbers, words, strict=True)
    ]


@st.composite
def migration_sets(draw: st.DrawFn) -> tuple[Migration, ...]:
    """0 to 8 migrations, strictly increasing names, SQL that never fails."""
    names = draw(_names())
    return tuple(_make(name, draw(_sql())) for name in names)


@st.composite
def migration_sets_with_failures(draw: st.DrawFn) -> tuple[Migration, ...]:
    """Like ``migration_sets`` but one non-blank file starts with ``FAIL_MARKER``."""
    names = draw(_names().filter(bool))
    position = draw(st.integers(0, len(names) - 1))
    lead = draw(st.text(alphabet=_WHITESPACE, max_size=3))
    tail = draw(st.text(alphabet=_SAFE_ALPHABET, max_size=20))
    files: list[Migration] = []
    for index, name in enumerate(names):
        if index == position:
            files.append(_make(name, lead + FAIL_MARKER + tail))
        else:
            files.append(_make(name, draw(_sql())))
    return tuple(files)


# --- evidence-ingestion ---------------------------------------------------------------

_MIXERS = ["\n", "\n\n", " ", "\t", "\u00e9", "\U0001f680"]
_SEPARATORS = ["\n", "\n\n", " ", "\n \n", "\n\n\n"]
_LONG_ALPHABET = string.ascii_letters + " \u00e9\U0001f680"
_ID_FIRST = string.ascii_lowercase + string.digits
_ID_REST = string.ascii_lowercase + string.digits + "._-"
_HANDLE_REST = string.ascii_letters + string.digits + "-"
_SEGMENT = string.ascii_lowercase + string.digits + "_"
_KINDS: tuple[ItemKind, ...] = ("commit", "pull_request", "review", "issue", "doc")
_MAX_ITEMS = 6
_TITLE_MAX = 300

# Any character except surrogates (Cs), NUL, CR (reserved for the line-ending
# tests) and U+FEFF (a leading one would encode to a BOM in a Markdown file).
_TEXT_CHARS = st.characters(
    exclude_categories=["Cs"], exclude_characters="\x00\r\ufeff"
)


@st.composite
def chunk_texts(draw: st.DrawFn, *, min_size: int = 0, max_pieces: int = 12) -> str:
    """Text mixing arbitrary characters with breaks, whitespace and multi-byte runs.

    Never contains a surrogate, NUL, CR or U+FEFF. ``min_size`` is in characters.
    """
    pieces = draw(
        st.lists(
            st.one_of(
                st.text(alphabet=_TEXT_CHARS, max_size=12),
                st.text(alphabet=string.ascii_letters, min_size=1, max_size=12),
                st.sampled_from(_MIXERS),
            ),
            max_size=max_pieces,
        )
    )
    text = "".join(pieces)
    if len(text) < min_size:
        text += draw(st.text(alphabet=string.ascii_letters, min_size=min_size))
    return text


@st.composite
def long_lf_texts(draw: st.DrawFn) -> str:
    """LF-only text of 5000 to 20000 characters, built by repeating a few pieces.

    A handful of small draws (not one huge text draw) keeps generation fast and
    clear of Hypothesis health checks. Contains no CR.
    """
    target = draw(st.integers(5000, 20000))
    pieces = draw(
        st.lists(
            st.text(alphabet=_LONG_ALPHABET, min_size=20, max_size=300),
            min_size=1,
            max_size=6,
        )
    )
    separators = draw(st.lists(st.sampled_from(_SEPARATORS), min_size=1, max_size=6))
    parts: list[str] = []
    length = 0
    index = 0
    while length < target:
        piece = pieces[index % len(pieces)] + separators[index % len(separators)]
        parts.append(piece)
        length += len(piece)
        index += 1
    return "".join(parts)[:target]


@st.composite
def chunk_params(draw: st.DrawFn) -> tuple[int, int]:
    """A valid ``(size, overlap)``: size 1..400 or 1000, overlap in [0, size - 1]."""
    size = draw(st.one_of(st.integers(1, 400), st.just(1000)))
    overlap = draw(st.integers(0, size - 1))
    return size, overlap


def _timestamps() -> st.SearchStrategy[datetime]:
    return st.datetimes(
        min_value=datetime(2000, 1, 1), max_value=datetime(2099, 12, 31)
    ).map(lambda d: d.replace(microsecond=0, tzinfo=UTC))


def _stamp(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def _item_ids() -> st.SearchStrategy[str]:
    return st.builds(
        lambda first, rest: first + rest,
        st.sampled_from(_ID_FIRST),
        st.text(alphabet=_ID_REST, min_size=2, max_size=10),
    )


def _handles() -> st.SearchStrategy[str]:
    return st.builds(
        lambda first, rest: first + rest,
        st.sampled_from(string.ascii_letters + string.digits),
        st.text(alphabet=_HANDLE_REST, max_size=12),
    )


def _titles() -> st.SearchStrategy[str]:
    return chunk_texts(min_size=1).map(lambda t: t[:_TITLE_MAX])


def _rel_path() -> st.SearchStrategy[str]:
    segment = st.text(alphabet=_SEGMENT, min_size=1, max_size=8)
    return st.lists(segment, min_size=1, max_size=3).map("/".join)


def _source() -> st.SearchStrategy[tuple[str | None, str | None]]:
    url = _rel_path().map(lambda p: ("https://example.invalid/" + p, None))
    path = _rel_path().map(lambda p: (None, p))
    return st.one_of(url, path)


@st.composite
def evidence_items(draw: st.DrawFn) -> EvidenceItem:
    """A valid ``EvidenceItem`` built directly, for chunking and hashing tests."""
    url, path = draw(_source())
    draft = EvidenceItem(
        id=draw(_item_ids()),
        kind=draw(st.sampled_from(_KINDS)),
        author=draw(_handles()),
        timestamp=draw(_timestamps()),
        title=draw(_titles()),
        body=draw(chunk_texts()),
        url=url,
        path=path,
        references=tuple(draw(st.lists(_item_ids(), max_size=3))),
        content_hash="",
    )
    return dataclasses.replace(draft, content_hash=content_hash(draft))


def fetch_from(files: dict[str, bytes]) -> FetchBytes:
    """A fake ``fetch`` over an in-memory mapping.

    Mirrors the real loader: returns at most ``max_bytes + 1`` bytes and raises
    ``FileNotFoundError`` for a path that is not in ``files``.
    """

    def fetch(path: str, max_bytes: int) -> bytes:
        try:
            return files[path][: max_bytes + 1]
        except KeyError:
            raise FileNotFoundError(path) from None

    return fetch


@dataclass(frozen=True)
class GeneratedBundle:
    """A generated bundle: its files by path and its item ids in manifest order."""

    files: dict[str, bytes]
    item_ids: tuple[str, ...]
    bundle_id: str
    subject_handle: str

    @property
    def fetch(self) -> Callable[[str, int], bytes]:
        return fetch_from(self.files)


def _dump(value: object) -> bytes:
    return json.dumps(value).encode("utf-8")


@st.composite
def bundles(draw: st.DrawFn) -> GeneratedBundle:
    """A valid bundle with 0 to 6 items, serialised to files.

    Subject-authored items of any kind come first; other authors appear only on
    ``review`` items that reference a subject-authored item. Ids are unique, every
    reference resolves, timestamps are whole-second UTC, titles are 1..300
    characters, and about half the texts are written with CRLF line endings.
    """
    handle = draw(_handles())
    bundle_id = draw(_item_ids())
    subject_count = draw(st.integers(0, 4))
    review_count = draw(st.integers(0, min(2, _MAX_ITEMS - subject_count)))
    if subject_count == 0:
        review_count = 0
    total = subject_count + review_count
    ids = draw(st.lists(_item_ids(), min_size=total, max_size=total, unique=True))
    subject_ids = ids[:subject_count]

    files: dict[str, bytes] = {}
    entries: list[dict[str, object]] = []
    for index, item_id in enumerate(ids):
        is_review = index >= subject_count
        kind: ItemKind = "review" if is_review else draw(st.sampled_from(_KINDS))
        author = handle
        if is_review:
            author = draw(_handles().filter(lambda h: h != handle))
        timestamp = _stamp(draw(_timestamps()))
        title = draw(_titles())
        body = draw(chunk_texts())
        crlf = draw(st.booleans())
        if crlf:
            title, body = to_crlf(title), to_crlf(body)
        if kind == "doc":
            path = f"docs/{index:02d}.md"
            entries.append(
                {
                    "path": path,
                    "kind": "doc",
                    "id": item_id,
                    "author": author,
                    "timestamp": timestamp,
                    "title": title,
                }
            )
            files[path] = body.encode("utf-8")
            continue
        path = f"items/{index:02d}.json"
        entries.append({"path": path, "kind": kind})
        refs: list[str] = []
        if is_review:
            refs.append(draw(st.sampled_from(subject_ids)))
        if ids:
            refs.extend(draw(st.lists(st.sampled_from(ids), max_size=3)))
        url, source_path = draw(_source())
        item: dict[str, object] = {
            "id": item_id,
            "kind": kind,
            "author": author,
            "timestamp": timestamp,
            "title": title,
            "body": body,
            "references": list(dict.fromkeys(refs)),
        }
        if url is not None:
            item["url"] = url
        else:
            item["path"] = source_path
        files[path] = _dump(item)

    manifest: dict[str, object] = {
        "bundle_id": bundle_id,
        "schema_version": 1,
        "subject": {"handle": handle, "display_name": draw(_titles())[:60]},
        "fictional": draw(st.booleans()),
        "files": entries,
    }
    files["manifest.json"] = _dump(manifest)
    return GeneratedBundle(
        files=files,
        item_ids=tuple(ids),
        bundle_id=bundle_id,
        subject_handle=handle,
    )


# --- grounded-chat: verifier strategies ----------------------------------------------

_WS_CHARS = " \t\r\n"
_WORD_ALPHABET = string.ascii_letters + string.digits + ".,;:!?-_()"
_INSIDE_ALPHABET = string.ascii_letters + _WS_CHARS  # Property 6: retrieved chunk texts
_OUTSIDE_ALPHABET = string.digits + ".,;:!?-_()"  # Property 6: disjoint from the above
_SENTINEL = "\u2603"


def _ws_runs() -> st.SearchStrategy[str]:
    return st.text(alphabet=_WS_CHARS, min_size=1, max_size=4)


@dataclass(frozen=True)
class FabricationCase:
    """Property 5: a chunk text and a quote that is verbatim except for one sentinel."""

    chunk_text: str
    quote: str


@dataclass(frozen=True)
class OutsideCase:
    """Property 6: a retrieved set and a quote that occurs in none of its chunks."""

    retrieved: tuple[tuple[str, str], ...]  # (chunk_id, text)
    quote: str
    claim_chunk_id: str


@dataclass(frozen=True)
class RewrapCase:
    """Property 7: a chunk text and a verbatim quote with whitespace runs replaced."""

    chunk_text: str
    quote: str


@st.composite
def fabrication_cases(draw: st.DrawFn) -> FabricationCase:
    words = draw(
        st.lists(
            st.text(alphabet=_WORD_ALPHABET, min_size=1, max_size=8),
            min_size=3,
            max_size=12,
        )
    )
    gaps = [draw(_ws_runs()) for _ in range(len(words) - 1)]
    pieces = [words[0]]
    for gap, word in zip(gaps, words[1:], strict=True):
        pieces.extend((gap, word))
    chunk_text = (
        draw(_ws_runs() | st.just(""))
        + "".join(pieces)
        + draw(_ws_runs() | st.just(""))
    )
    normalised = " ".join(words)
    if len(normalised) < 20:
        normalised = normalised + " " + "x" * (20 - len(normalised))
        chunk_text = (
            chunk_text + " " + "x" * (len(normalised) - len(" ".join(words)) - 1)
        )
    start = draw(st.integers(0, len(normalised) - 20))
    # Length 20 is drawn deliberately often (boundary).
    length = draw(st.one_of(st.just(20), st.integers(20, len(normalised) - start)))
    length = min(length, len(normalised) - start)
    sub = normalised[start : start + length]
    last = len(sub) - 1
    insert = draw(st.booleans())
    index = draw(st.one_of(st.just(0), st.just(last), st.integers(0, last)))
    if insert:
        quote = sub[:index] + _SENTINEL + sub[index:]
    else:
        quote = sub[:index] + _SENTINEL + sub[index + 1 :]
    return FabricationCase(chunk_text=chunk_text, quote=quote)


@st.composite
def outside_cases(draw: st.DrawFn) -> OutsideCase:
    count = draw(st.one_of(st.just(1), st.integers(1, 4)))
    retrieved = tuple(
        (f"c{n}", draw(st.text(alphabet=_INSIDE_ALPHABET, max_size=80)))
        for n in range(count)
    )
    outside_text = draw(st.text(alphabet=_OUTSIDE_ALPHABET, min_size=20, max_size=60))
    length = draw(st.one_of(st.just(20), st.integers(20, len(outside_text))))
    start = draw(st.integers(0, len(outside_text) - length))
    quote = outside_text[start : start + length]
    retrieved_ids = [chunk_id for chunk_id, _ in retrieved]
    # The outside chunk's id is either fresh or deliberately equal to a retrieved id.
    outside_id = draw(st.sampled_from(["out", *retrieved_ids]))
    claim_chunk_id = draw(st.sampled_from([outside_id, *retrieved_ids]))
    return OutsideCase(retrieved=retrieved, quote=quote, claim_chunk_id=claim_chunk_id)


@st.composite
def rewrap_cases(draw: st.DrawFn) -> RewrapCase:
    words = draw(
        st.lists(
            st.text(alphabet=string.ascii_letters, min_size=5, max_size=8),
            min_size=4,
            max_size=10,
        )
    )
    gaps = [draw(_ws_runs()) for _ in range(len(words) - 1)]
    chunk_text = words[0]
    for gap, word in zip(gaps, words[1:], strict=True):
        chunk_text += gap + word
    first = draw(st.integers(0, len(words) - 4))
    last = draw(
        st.integers(first + 3, len(words) - 1)
    )  # at least four words: >= 23 characters
    quote = words[first]
    for index in range(first, last):
        original = gaps[index]
        run = draw(_ws_runs().filter(original.__ne__))
        quote += run + words[index + 1]
    quote = draw(_ws_runs() | st.just("")) + quote + draw(_ws_runs() | st.just(""))
    return RewrapCase(chunk_text=chunk_text, quote=quote)


# ---- Fuser strategies (hybrid-retrieval, Properties 8 to 12) ----

FUSION_POOL: list[str] = [
    "Z",
    "a",
    "_",
    "\u00e9",
    "A",
    "z",
    "B",
    "b",
    "0",
    "9",
    "~",
    "\u00c9",
    *[f"c{i:02d}" for i in range(28)],
]  # 40 ids; code-point order differs from natural and locale order

_pool_list = st.lists(st.sampled_from(FUSION_POOL), unique=True, max_size=30)
_distinct_pair = st.lists(
    st.sampled_from(FUSION_POOL), min_size=2, max_size=2, unique=True
)


def fusion_lists() -> st.SearchStrategy[list[list[str]]]:
    """Three ranked lists of 0 to 30 distinct ids drawn from one shared pool of 40."""
    return st.lists(_pool_list, min_size=3, max_size=3)


@st.composite
def tied_fusion_lists(draw: st.DrawFn) -> list[list[str]]:
    """Three lists that always contain an exact fused-score tie.

    Two distinct ids p and q are removed from every list, then p is put at rank 1 of
    the first list and q at rank 1 of the second. Both score exactly 1/61.
    """
    base = draw(fusion_lists())
    p, q = draw(_distinct_pair)
    cleaned = [[x for x in ranked if x not in (p, q)] for ranked in base]
    cleaned[0] = [p, *cleaned[0]]
    cleaned[1] = [q, *cleaned[1]]
    return cleaned


@dataclass(frozen=True)
class TwoOfThreeCase:
    lists: list[list[str]]
    rank: int
    x_id: str
    y_id: str


@st.composite
def two_of_three_cases(draw: st.DrawFn) -> TwoOfThreeCase:
    """Lists built so X is at rank r in exactly two lists and Y at rank r in the third.

    Filler ids are unique across all lists, so neither X nor Y appears anywhere else.
    """
    rank = draw(st.integers(min_value=1, max_value=30))
    # X always has the code-point-larger id, so a tie in score would put Y first.
    y_id, x_id = sorted(draw(_distinct_pair))
    x_lists = draw(st.sampled_from([(0, 1), (0, 2), (1, 2)]))
    y_list = ({0, 1, 2} - set(x_lists)).pop()
    counter = 0
    lists: list[list[str]] = []
    for index in range(3):
        prefix = [f"fill{counter + n:03d}" for n in range(rank - 1)]
        counter += rank - 1
        if index in x_lists:
            lists.append([*prefix, x_id])
        else:
            assert index == y_list
            lists.append([*prefix, y_id])
    return TwoOfThreeCase(lists=lists, rank=rank, x_id=x_id, y_id=y_id)
