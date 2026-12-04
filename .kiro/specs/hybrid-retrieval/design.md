# Design Document: Hybrid Retrieval

## Overview

Hybrid Retrieval adds full-text (`tsvector`/`ts_rank`) and trigram (`pg_trgm`/`word_similarity`)
retrieval next to the existing cosine search of grounded-chat, and fuses the three ranked lists with
reciprocal rank fusion (RRF). Selection is a Settings value, `retrieval_mode` (`vector` default,
`hybrid` opt-in until the Eval_Gate of Requirement 6 passes). Everything is Postgres-only: one new
migration (`0003_add_lexical_indexes.sql`) adds a generated stored `tsvector` column and a `pg_trgm`
GIN index on `evidence_chunks.text`. No new service, no new Python dependency, no new top-level
package under `backend/src/recromancer/`.

Design principles, carried over from grounded-chat and applied here:

1. **Small, additive.** `EvidenceStore` gains one method, `search_hybrid`; `search` keeps its exact
   signature and behaviour (requirement 3.1). `AskService` gains a mode branch; every other pipeline
   step (prompting, one Chat_Model call, Claim_Parser, Max_Claims, Citation_Verifier, collapsing,
   citation building, error mapping, the answer format) is untouched code, not re-implemented.
2. **Fail closed, same contract.** The abstention contract is unchanged: a query whose evidence does
   not support an answer still abstains. In hybrid mode the Similarity_Floor becomes a query-level
   gate on `best_vector_similarity` (grounded-chat's per-chunk gate stays exactly as it was in vector
   mode) — this is a deliberate, requirements-mandated relaxation of *where* the floor applies, not a
   relaxation of *whether* a floor applies.
3. **Evidence is data.** `search_hybrid` receives the Question as `query_text`, a necessary and
   explicitly scoped exception to grounded-chat's "the Evidence_Store never sees the Question"
   boundary (requirement 4.5); the exception is one argument, never logged, never echoed in an error.
4. **One fusion algorithm, two callers.** The RRF Fuser is pure, stdlib-only, and the single
   implementation both the Postgres store and the Fake_Evidence_Store call — never two
   re-implementations that could silently diverge.

### Requirement coverage map

| Requirement | Covered in |
|---|---|
| R1 Retrieval Settings | `config.py` additions; Algorithms; Testing Strategy |
| R2 Schema and extensions in one migration | `db/migrations/0003_add_lexical_indexes.sql`; Algorithms A1; Risks |
| R3 Hybrid search and RRF | `EvidenceStore.search_hybrid`; `grounding/fusion.py`; Algorithms A2-A4; Properties 1-4 |
| R4 Abstention contract and ask behaviour per mode | `AskService`; Algorithm A5; Properties 5-6 |
| R5 Fusion properties and Mutation_Checks | `grounding/fusion.py`; Properties 1-4 |
| R6 Eval gate, golden questions, spec corrections | `scripts/eval_golden.py`, `scripts/golden_questions.json`; Algorithm A6; Property 7 |

## Fuser location (resolves design task 1 of the brief)

### The constraint

Requirement 3.5: the Fuser is pure, stdlib-only, and is **the one implementation** used by both
`PostgresEvidenceStore.search_hybrid` and `FakeEvidenceStore.search_hybrid`. Requirement 3.5 also
says: "no adapter package SHALL import another adapter package and no contract C1-C8 SHALL change."
`db` is an adapter (layer `llm | embed | retrieval | db`); `tests/fakes.py` is test code, not a
production adapter, but `FakeEvidenceStore` still has to call the exact same function `db` calls, or
requirement 3.5 is violated by construction.

### Candidate homes and why each is rejected or accepted

| Candidate | Verdict | Reason |
|---|---|---|
| `recromancer.retrieval` (a new module there, e.g. `retrieval/fusion.py`) | **Rejected** | `retrieval` is listed in C7 (`adapters-are-independent`) alongside `llm`, `embed`, `db` — it is an adapter package in the layer order (`llm \| embed \| retrieval \| db`). C7 forbids adapters importing each other, so `db` importing `recromancer.retrieval.fusion` is exactly the forbidden edge the brief's own text calls out ("`db` must not import `retrieval`", Decision 6 of requirements.md). Also: a fake in `tests/fakes.py` would then import an adapter module to reach the Fuser, and nothing stops `retrieval` from importing driver libraries (C7 does not forbid that), so pure-logic no longer has a stdlib-only guarantee. Rejected on both the explicit constraint and the stdlib-only requirement. |
| `recromancer.service` (e.g. `service/fusion.py`, called from `AskService`, store returns three raw lists) | **Rejected** | This would make the store's own ordering guarantee (requirement 3.4: "the Evidence_Store SHALL fuse... and return the first `k`") false — the requirement assigns fusion to the *store*, not the service. Moving it to `service` means `EvidenceStore.search_hybrid` cannot do what 3.2-3.4 says it must by itself, and the service would need to re-implement the per-list scope/tie-break logic the store already proves in its contract tests. Also layering: `service` already imports `grounding` (C4 does not forbid it, used by grounded-chat's verifier), so it *could* reach a `grounding`-hosted Fuser, which makes this option subsumed by the next one with none of its drawbacks. |
| `recromancer.grounding` (e.g. `grounding/fusion.py`) | **Accepted** | `grounding` is explicitly in the layer `grounding \| ingest`, sitting *below* every adapter (`llm \| embed \| retrieval \| db`) and below `service`, and C2 already permits `grounding` to import only `domain` and the standard library — exactly what a pure RRF function needs (it takes three lists of `Chunk_Id` strings and `k`, returns a list; no row types, no SQL, no domain dataclasses required even). `db` importing `recromancer.grounding.fusion` is a new edge, but it is **not** an adapter-to-adapter edge (`grounding` is not in C7's `modules` list, so C7 is not engaged at all), and it does not violate C6 (`only-bootstrap-wires-adapters` forbids `grounding` importing `llm`/`embed`/`retrieval`/`db` — the direction `db -> grounding` is the opposite direction and is not listed as forbidden anywhere). `tests/fakes.py` already imports from `recromancer.grounding.verifier` (see `tests/property/invariants.py`), so a fake importing `recromancer.grounding.fusion` is the same, already-established pattern. This also matches `grounding`'s existing charter in `structure.md` ("text utils, verifier — stdlib only"): RRF over chunk-id lists is exactly a text/identifier utility, not an evidence-domain concept. |
| `recromancer.domain` (e.g. `domain/fusion.py`) | **Rejected (but close)** | C1 forbids `domain` importing anything, which a pure function satisfies trivially, so this is not *forbidden*. It is rejected because `structure.md`'s one-line description of `domain` is "entities, ids, errors" — a ranking algorithm is not an entity, an id type, or an error type, and placing it there would require editing `structure.md`'s description with no compensating benefit over `grounding`, which already hosts exactly this class of pure, stdlib-only, cross-adapter-shared logic (the Citation_Verifier is the precedent: also pure, also stdlib-only, also called from both `service` and, via contract tests, exercised against two different stores' data). `grounding` is the closer-fitting, lower-risk home. |

### Decision

**The Fuser lives in `recromancer/grounding/fusion.py`.** New file, no new top-level package.

**`structure.md` must be updated** (criterion 3.13). Its `grounding/` line currently reads:

```
  grounding/   text utils, verifier               (stdlib only)
```

Criterion 3.13 requires it to become (only this line of `structure.md` changes, in the same task that
adds `grounding/fusion.py`):

```
  grounding/   text utils, verifier, rank fusion   (stdlib only)
```

This was Open Question O1 and is resolved by criterion 3.13 (see Resolved decisions).

### Every allowed import edge touched by this spec

| Module | May import (project) | May import (third party) | Contract that enforces it |
|---|---|---|---|
| `grounding/fusion.py` | nothing from the project | stdlib only | C2 |
| `db/evidence_store.py` (`search_hybrid`) | `domain`, `grounding.fusion`, `db.postgres` (private helpers) | stdlib, `psycopg`, `psycopg_pool`, `anyio` | C6 (reverse direction not forbidden), C7 (`grounding` not a C7 member), C4 (irrelevant, `db` is not a C4 source module) |
| `service/ask.py` (mode branch) | `domain`, `grounding.verifier`, `grounding.parser`, `service.ports`, `service.prompting` (unchanged) | stdlib | C4 (unchanged — `search_hybrid` is called only through the `EvidenceStore` port, `AskService` never imports `grounding.fusion` itself) |
| `config.py` | `domain` (unchanged) | stdlib, `pydantic`, `pydantic-settings` | C3 |
| `bootstrap.py` | unchanged set, already imports `db`, `service` | unchanged | C8 |
| `tests/fakes.py` (`FakeEvidenceStore.search_hybrid`) | `recromancer.grounding.fusion` (new; same pattern as the existing `recromancer.grounding.verifier` import) | stdlib | not covered by import-linter (test code); matches existing precedent |

**Indirect chains checked.**

- C1 (`domain` forbids everything): untouched, no edits to `domain`.
- C2 (`grounding`/`ingest` import `domain` and stdlib only): `grounding/fusion.py` imports neither
  `domain` nor anything else — it operates on plain `str` chunk ids and `int`/`float`, so it is, if
  anything, narrower than C2 requires. No violation.
- C4 (`service` forbids `llm`, `embed`, `retrieval`, `db`, ...): `AskService` calls
  `self._store.search_hybrid(...)` through the `EvidenceStore` Protocol it already depends on; it
  never imports `recromancer.grounding.fusion` directly (it has no reason to — fusion already
  happened inside the store by the time `AskService` sees the result). No new import added to
  `service`.
- C5 (`api`/`mcp`, `allow_indirect_imports=true`): `api.routes.ask` -> `service.ask` -> (`grounding`,
  `service.ports`) — unchanged chain, `search_hybrid`'s internal use of `grounding.fusion` is never
  reached from `api` because `api` never imports `db`.
- C6 (`only-bootstrap-wires-adapters`: `grounding`, `ingest`, `service`, `api`, `mcp`, `config`,
  `observability` forbid `llm`/`embed`/`retrieval`/`db`): the new edge is `db -> grounding`, the
  opposite direction from what C6 forbids (C6's `source_modules` do not include `db`). Not
  triggered.
- C7 (`llm`, `embed`, `retrieval`, `db` independent of each other): `db/evidence_store.py` now
  imports `recromancer.grounding.fusion`, not `recromancer.retrieval`, `recromancer.llm` or
  `recromancer.embed`. `grounding` is not one of C7's four `modules`, so this import does not
  engage C7 at all.
- C8 (layer order `... | service | llm | embed | retrieval | db | grounding | ingest | domain`):
  `grounding` sits below `db` in the printed order, so `db -> grounding` is a downward import,
  consistent with "never import upward." No edit to C8 needed.

## Architecture

### Module layout

```text
backend/src/recromancer/
  grounding/
    fusion.py           NEW  RRF Fuser: fuse(lists, k) -> list[str]
  db/
    migrations/
      0003_add_lexical_indexes.sql   NEW
    evidence_store.py    + PostgresEvidenceStore.search_hybrid, HybridResult import
  domain/
    evidence.py          + HybridResult dataclass
  service/
    ports.py              + EvidenceStore.search_hybrid method signature
    ask.py                + mode branch (vector | hybrid), retrieval_mode field in the log record
  config.py               + retrieval_mode, retrieval_list_size, trigram_threshold
  bootstrap.py             + mode passed into build_ask_service (no new adapter construction)
backend/tests/
  fakes.py                + FakeEvidenceStore.search_hybrid (in-memory tokeniser + trigram scorer)
  property/
    invariants.py          + RRF_Oracle helpers, hybrid-gate helpers
    test_fusion_properties.py       NEW
    test_search_hybrid_properties.py NEW
    test_hybrid_gate_property.py    NEW
scripts/
  golden_questions.json   + 4 Lexical_Questions (23 total)
  eval_golden.py          + --mode vector|hybrid|both
.kiro/
  steering/structure.md   + grounding/ description gains "rank fusion" (criterion 3.13)
```

No new top-level package. `grounding` already exists; this spec adds its second and third files
(`fusion.py` beside the existing `verifier.py` and `parser.py`).

### Data flow (hybrid mode)

```mermaid
flowchart LR
  API[api.routes.ask] --> ASK[service.ask.AskService]
  ASK -->|embed| EMB[Embedder port]
  ASK -->|search_hybrid vector, query_text, k, list_size, trigram_threshold| ST[EvidenceStore port]
  ST -->|three ranked Chunk_Id lists| FUSE[grounding.fusion.fuse]
  FUSE -->|Fused_Order chunk ids, truncated to k| ST
  ST -->|HybridResult: chunks in Fused_Order + best_vector_similarity| ASK
  ASK -->|gate: best_vector_similarity vs floor| ASK
  ASK -->|render, one call, parse, verify, cite| API
  ST --- PG[db.PostgresEvidenceStore: three SQL CTEs]
```

### Layers and allowed import edges — table repeated with full method-level detail

Unchanged from grounded-chat's table except for the one new edge (`db -> grounding.fusion`,
justified above) and the one new Settings surface (`config.py` gains three more scalar fields, same
mechanism as the existing seven). No other edge changes.

## Components and Interfaces

### `grounding/fusion.py` — the Fuser

```python
"""Reciprocal rank fusion over ranked Chunk_Id lists. Stdlib only; no domain import."""

RRF_K = 60  # fixed in code, never a Setting (requirement Glossary: RRF)


def fuse(lists: Sequence[Sequence[str]], k: int) -> list[str]:
    """Fuse 0 to N ranked lists of distinct chunk_id strings (each list has no
    duplicate within itself; a chunk_id may repeat across lists).

    Fused score of a chunk_id = sum over lists containing it of 1 / (RRF_K + rank),
    rank one-based within that list. Returns the first `k` chunk_ids of the
    Fused_Order: fused score descending, then chunk_id ascending in code-point
    order (Python's default `str` comparison, which is code-point order).

    Pure: no I/O, no randomness, no project import. Deterministic for equal input.
    """
```

`fuse` takes **chunk-id lists**, not `ScoredChunk` or `Chunk` objects — the only project-free,
stdlib-only representation of "a ranked list of records" is a list of their identifying strings;
every caller (both stores) already has the full chunk objects keyed by `chunk_id` and re-attaches
them after fusion. This keeps `grounding/fusion.py` free of any dependency on `domain.evidence`
(important: C2 technically permits a `domain` import, but zero project imports is strictly narrower
and makes the module trivially reusable and trivially property-testable with plain Python strings).

### Domain addition (`domain/evidence.py`)

```python
@dataclass(frozen=True)
class HybridResult:
    """The outcome of `EvidenceStore.search_hybrid`: the fused top-k chunks, each
    carrying its own vector Similarity, plus the best vector Similarity across the
    whole Vector_List (which may have been fused out of the returned chunks)."""

    chunks: tuple[ScoredChunk, ...]   # in Fused_Order; len <= k
    best_vector_similarity: float | None  # None iff the Vector_List was empty
```

`HybridResult.chunks` reuses `ScoredChunk` exactly as `search` returns it (same fields: `bundle_id`,
`chunk`, `embedding_model`, `title`, `similarity`) — for a chunk that is a Lexical_Only_Hit, its
`similarity` is still the chunk's own cosine similarity against the query vector (requirement 3.6),
computed by the same formula `search` uses (`1 - (embedding <=> vector)`, clamped to `[-1.0, 1.0]`),
never a lexical score. There is deliberately no separate "lexical score" field anywhere in
`HybridResult` or `ScoredChunk`: nothing downstream of the store (the Ask_Service, the prompt, the
Citation_Verifier) needs to know *why* a chunk was retrieved, only its vector Similarity and its
text — this keeps grounded-chat's prompt renderer and verifier completely unmodified (requirement
4.6).

### Port addition (`service/ports.py`)

```python
class EvidenceStore(Protocol):
    # ... existing four methods and `search`, unchanged ...

    async def search_hybrid(
        self,
        vector: Sequence[float],
        query_text: str,
        k: int,
        bundle_id: str,
        embedding_model: str,
        list_size: int,
        trigram_threshold: float,
    ) -> HybridResult:
        """Fuse vector, full-text and trigram ranking, same workspace/bundle/model
        scope as `search`. Returns the first `k` chunks of the Fused_Order plus the
        best vector Similarity over the whole (unfused) Vector_List.

        Raises RecromancerError(VALIDATION_ERROR) for invalid k, list_size,
        trigram_threshold, vector, or a query_text that is empty after stripping,
        before touching any stored data (criterion 3.9). Empty result (no chunk in
        any list), no error, when nothing matches; best_vector_similarity is then
        None (criterion 3.10).
        """
        ...
```

### SQL (`db/evidence_store.py` additions)

Real table and column names, taken from the existing `evidence_chunks`/`evidence_items` schema
(`db/migrations/0002_create_evidence_tables.sql`) and the existing `_SEARCH_SQL` pattern. The three
lists are built in one round trip with CTEs (best vector Similarity is derived from the vector list, see below); only the final `SELECT`
that assembles the joined row data runs once per returned chunk_id (standard CTE materialisation),
and all parameters are bound (`%(name)s` style, matching the existing `_SEARCH_SQL`/`_vector_literal`
convention — never f-string interpolation of `query_text` or the vector).

```python
_SEARCH_HYBRID_SQL = """
WITH vector_list AS (
    SELECT c.chunk_id,
           row_number() OVER (
               ORDER BY c.embedding <=> %(vector)s::vector ASC, c.chunk_id COLLATE "C" ASC
           ) AS rank
    FROM evidence_chunks c
    WHERE c.workspace_id = %(workspace_id)s AND c.bundle_id = %(bundle_id)s
      AND c.embedding_model = %(embedding_model)s
    ORDER BY c.embedding <=> %(vector)s::vector ASC, c.chunk_id COLLATE "C" ASC
    LIMIT %(list_size)s
),
fulltext_list AS (
    SELECT c.chunk_id,
           row_number() OVER (
               ORDER BY ts_rank(c.text_tsv, websearch_to_tsquery('english', %(query_text)s)) DESC,
                        c.chunk_id COLLATE "C" ASC
           ) AS rank
    FROM evidence_chunks c
    WHERE c.workspace_id = %(workspace_id)s AND c.bundle_id = %(bundle_id)s
      AND c.embedding_model = %(embedding_model)s
      AND c.text_tsv @@ websearch_to_tsquery('english', %(query_text)s)
    ORDER BY ts_rank(c.text_tsv, websearch_to_tsquery('english', %(query_text)s)) DESC,
             c.chunk_id COLLATE "C" ASC
    LIMIT %(list_size)s
),
trigram_list AS (
    SELECT c.chunk_id,
           row_number() OVER (
               ORDER BY word_similarity(%(query_text)s, c.text) DESC,
                        c.chunk_id COLLATE "C" ASC
           ) AS rank
    FROM evidence_chunks c
    WHERE c.workspace_id = %(workspace_id)s AND c.bundle_id = %(bundle_id)s
      AND c.embedding_model = %(embedding_model)s
      AND %(query_text)s <%% c.text
    ORDER BY word_similarity(%(query_text)s, c.text) DESC, c.chunk_id COLLATE "C" ASC
    LIMIT %(list_size)s
)
SELECT c.chunk_id, c.position, c.start_offset, c.end_offset, c.text,
       c.embedding_model, c.item_id,
       i.kind, i.author, i.occurred_at, i.title, i.url, i.path,
       1 - (c.embedding <=> %(vector)s::vector) AS similarity,
       vector_list.rank AS vector_rank,
       fulltext_list.rank AS fulltext_rank,
       trigram_list.rank AS trigram_rank
FROM evidence_chunks c
JOIN evidence_items i
  ON i.workspace_id = c.workspace_id AND i.bundle_id = c.bundle_id
 AND i.item_id = c.item_id
LEFT JOIN vector_list ON vector_list.chunk_id = c.chunk_id
LEFT JOIN fulltext_list ON fulltext_list.chunk_id = c.chunk_id
LEFT JOIN trigram_list ON trigram_list.chunk_id = c.chunk_id
WHERE c.workspace_id = %(workspace_id)s AND c.bundle_id = %(bundle_id)s
  AND c.embedding_model = %(embedding_model)s
  AND (vector_list.rank IS NOT NULL OR fulltext_list.rank IS NOT NULL
       OR trigram_list.rank IS NOT NULL)
"""

_SET_TRIGRAM_THRESHOLD_SQL = (
    "SELECT set_config('pg_trgm.word_similarity_threshold', %(t)s, true)"
)
```

**Index usability (requirement 2.6).** A predicate of the form `word_similarity(q, text) >= t`, and an
`ORDER BY` on that function, cannot use a `gin_trgm_ops` index; only the `<%` operator can. The
trigram list therefore filters with `%(query_text)s <%% c.text` (the `%%` is psycopg's escape for a
literal `%` in a query that also uses `%(name)s` placeholders) and still ranks by
`word_similarity(...) DESC`, then `chunk_id COLLATE "C"`. The `<%` operator compares against the
session setting `pg_trgm.word_similarity_threshold`, so the Trigram_Threshold is applied first with
`SELECT set_config('pg_trgm.word_similarity_threshold', %(t)s, true)`. `SET LOCAL` cannot take bind
parameters, so `set_config` is used with a bound text parameter (`t = repr(float(trigram_threshold))`,
already validated finite and within 0.0 to 1.0 by A2, so it never carries user text). The third
argument `true` makes the setting transaction-local, and `search_hybrid` runs both statements inside
one `with conn.transaction():` block on the same pooled connection, so the value never leaks to the
next borrower of that connection.

**Why there is no shared `scope` CTE.** Postgres 12 and later inline a CTE only when it is referenced
once; a CTE referenced by several parts of the query is materialized by default, which hides the base
table from the planner and prevents the GIN indexes from being chosen. The design therefore has each
of the three list CTEs reference `evidence_chunks c` and its scope predicates directly (the
`text_tsv @@ ...` and `<%` predicates sit on `evidence_chunks` columns), and repeats the three scope
predicates in each list and in the final select. The alternative, `scope AS NOT MATERIALIZED (...)`,
would also work but adds a join to `evidence_items` inside the fenced CTE, so the direct form is used.
Scope is identical in all four places, which Property 3 and the criterion 3.12 scope test check.

`search_hybrid`'s Python body: (1) validate inputs (Algorithm A2, before any connection is opened);
(2) inside one `conn.transaction()` run `_SET_TRIGRAM_THRESHOLD_SQL`, then `_SEARCH_HYBRID_SQL`, and
rebuild `Chunk`/`ScoredChunk` for every returned row exactly as `search` does; (3) extract the three
rank-ordered id lists from the same result set (order each by its own `*_rank` column, skipping
`NULL` ranks; the result set holds at most `3 * list_size` rows); (4) call
`grounding.fusion.fuse([vector_ids, fulltext_ids, trigram_ids], k)`; (5) return the fused ids' rows in
fused order.

**Best_Vector_Similarity.** Requirement 3.7 and the Glossary define the Vector_List as the top
`list_size` chunks by Similarity, so `best_vector_similarity = max(similarity for rows with a non-null
vector_rank)`, or `None` when no row has one. It is computed from the same rows the gate's list was
ranked from, in one round trip, so the number the gate checks and the list that was ranked cannot
drift apart. The Fake_Evidence_Store takes the max of its own `list_size`-truncated vector list.

### Fake store (`tests/fakes.py` additions)

```python
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenise(text: str) -> list[str]:
    """Lower-case; split on runs of characters outside [a-z0-9]. No stemming, no
    stopword removal — stated difference from Postgres `english` tsvector (see
    "Known differences" below)."""
    return _TOKEN_RE.findall(text.lower())


def _fulltext_score(query_tokens: Sequence[str], chunk_tokens: Sequence[str]) -> float:
    """Count of query tokens present in chunk_tokens (each query token counted at
    most once), 0.0 when no query token is present (chunk excluded from the list)."""
    present = set(chunk_tokens)
    return float(sum(1 for t in set(query_tokens) if t in present))


def _trigrams(text: str) -> set[str]:
    """Character 3-grams of f" {text.lower()} " (leading/trailing padding, matching
    pg_trgm's own padding convention for word boundaries)."""
    padded = f" {text.lower()} "
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def _word_similarity(query: str, text: str) -> float:
    """Python word_similarity: for the best-matching contiguous word window of
    `text` against `query`'s trigram set, |intersection| / |query trigrams|, the
    same asymmetric ratio word_similarity uses (query-relative, not Jaccard)."""
    query_grams = _trigrams(query)
    if not query_grams:
        return 0.0
    words = text.split()
    best = 0.0
    for start in range(len(words)):
        for end in range(start + 1, len(words) + 1):
            window_grams = _trigrams(" ".join(words[start:end]))
            if not window_grams:
                continue
            score = len(query_grams & window_grams) / len(query_grams)
            best = max(best, score)
    return best
```

`FakeEvidenceStore.search_hybrid` builds three Python lists from its own in-memory dict (same
`(workspace, bundle, chunk)` scope filter `search` already uses), ranks each by its own score
descending then `chunk_id` ascending (`sorted(..., key=lambda c: (-score, chunk_id))`), truncates
each to `list_size`, extracts the ordered id lists, and calls the **same**
`recromancer.grounding.fusion.fuse` the Postgres store calls. `best_vector_similarity` is the max
similarity among the (already `list_size`-truncated) vector list, or `None` when empty — identical
rule to the Postgres path.

**Known differences between the fake and Postgres, stated per requirement 3.8:**

| Aspect | Postgres (`ts_rank`/`word_similarity`) | Fake (Python) |
|---|---|---|
| Full-text tokenisation | PostgreSQL's `english` configuration: stemming (Snowball), stop-word removal, ligature/accent folding | `_tokenise`: lower-case, `[a-z0-9]+` runs only, no stemming, no stop-word removal |
| Full-text ranking | `ts_rank` weights term frequency, document length and lexeme positions | `_fulltext_score`: a plain count of distinct matching query tokens (0 or a small positive integer) |
| Full-text matching | `websearch_to_tsquery` supports phrases, `OR`, `-exclusion` | `_tokenise`-based set intersection only; no phrase or boolean operators |
| Trigram similarity | `pg_trgm`'s C implementation, locale- and version-pinned | `_word_similarity`: a direct Python transcription of the documented word_similarity algorithm (best contiguous word window), not byte-identical to the C implementation's internal normalisation |
| Score magnitude | Both scales are internal to RRF's rank-only fusion, so magnitude never crosses into the fused score — only each list's *order* matters, and RRF only ever sees ranks, not raw scores |

Because only *rank*, never the raw score, crosses into `fuse`, these differences cannot make the fake
and Postgres disagree on the Fuser's output *for the same ranked-list input* — they can only make the
two stores *produce different lists* for the same text, which is exactly why requirement 3.8
mandates: "no contract test SHALL depend on a lexical score being equal across stores (only on
membership and order for inputs whose lexical ranks are unambiguous)." The contract suite therefore
uses only cases where a token/trigram either clearly matches (present verbatim, unambiguous rank 1)
or clearly does not (absent from the text entirely), never a case whose relative order depends on
stemming or on the C implementation's exact trigram boundary handling.

### `AskService` mode branch (`service/ask.py`)

```python
RetrievalMode = Literal["vector", "hybrid"]

class AskService:
    def __init__(
        self,
        *,
        embedder: Embedder,
        store: EvidenceStore,
        chat_model: ChatModel,
        bundle_id: str,
        k: int,
        similarity_floor: float,
        max_tokens: int,
        clock: Clock,
        retrieval_mode: RetrievalMode = "vector",   # NEW, defaults to today's behaviour
        retrieval_list_size: int = 20,                # NEW; unused when mode == "vector"
        trigram_threshold: float = 0.3,               # NEW; unused when mode == "vector"
    ) -> None: ...

    async def ask(self, question: str, *, request_id: str) -> AskResult:
        # ... unchanged preamble (started, counters, try) ...
        vectors = await _stage("embed", self._embedder.embed([question]))
        if self._mode == "vector":
            scored = await _stage("search", self._store.search(
                vectors[0], self._k, self._bundle_id, self._embedder.model_id
            ))
            retrieved = sorted(
                (s for s in scored if s.similarity >= self._floor),
                key=lambda s: (-s.similarity, s.chunk.chunk_id),
            )[: self._k]
        else:  # hybrid
            result = await _stage("search", self._store.search_hybrid(
                vectors[0], question, self._k, self._bundle_id,
                self._embedder.model_id, self._list_size, self._trigram_threshold,
            ))
            best = result.best_vector_similarity
            if best is None or best < self._floor:
                status = "abstained"
                return AskResult("abstained", ABSTENTION_MESSAGE, ())
            retrieved = list(result.chunks)   # Fused_Order, unmodified: no re-sort, no per-chunk filter
        retrieved_count = len(retrieved)
        if not retrieved:
            status = "abstained"
            return AskResult("abstained", ABSTENTION_MESSAGE, ())
        # ... unchanged: render_user_prompt, one chat_model.complete call, parse_claims,
        #     verify_claim, collapse, build citations, answer composition ...
```

Every line after the `if self._mode == "vector" / else` block — prompt rendering, the Chat_Model
call, `parse_claims`, `MAX_CLAIMS` truncation, `verify_claim`, `_collapse`, `_build_citation`, the
answer string, the error-mapping `_stage`/`_stage_sync` helpers, and the single `finally`-block log
call — is the existing grounded-chat code, completely unedited, operating on whatever `retrieved`
list the two branches produced (requirement 4.6). The vector branch is a byte-for-byte copy of the
current body, so requirement 4.1 ("no change in behaviour") holds by construction, not by a
regression test alone (though one is still written, Algorithm A5 / Property-adjacent example 4.8(d)).

The empty-`retrieved`-after-gate-pass case, `if not retrieved:`, only differs from
`if not retrieved` being unreachable: once `best >= floor` in hybrid mode, `result.chunks` is
non-empty whenever `best_vector_similarity` is non-`None` (there is at least one chunk in the
`vector_list` that produced that maximum), so the second `if not retrieved` check is unreachable
*in practice* but is kept as defence-in-depth matching grounded-chat's own style (`AskService`
re-validates what it is given rather than trusting the port's documented behaviour unconditionally,
grounded-chat Decision 10).

### Logging field (resolves design task 5's open decision: yes, `retrieval_mode` joins the log record)

**Decision: add `retrieval_mode` to the one INFO record per ask.** Requirement 4.7 makes this
explicitly conditional ("WHERE the design adds the Retrieval_Mode to that record...") — this design
exercises that option because: (a) it costs nothing (one more constant-valued field, no new log
call); (b) without it, an operator reading `ask_completed` records cannot tell which code path
produced a given `retrieved`/`verified` count, which defeats half the point of instrumenting the ask
pipeline while a gradual `vector` -> `hybrid` rollout is in flight (Requirement 6's whole premise);
(c) the field is a fixed two-value string, never free text, so it cannot violate the no-question-text
rule. This makes `retrieval_mode` a new criterion-4.7 field, and the existing sentinel test
(grounded-chat criterion 8.4, `test_ask_logs_exclude_question_evidence_and_model_output` /
`LOG_FIELDS` set in `test_ask_service.py`) is extended with this one field name, per requirement 4.7's
own instruction.

```python
_log.info(
    "ask_completed",
    request_id=request_id,
    question_len=len(question),
    retrieved=retrieved_count,
    claims=claims_count,
    verified=verified_count,
    status=status,
    model_id=self._chat_model.model_id,
    retrieval_mode=self._mode,          # NEW
    elapsed_ms=elapsed_ms,
    **fields,
)
```

### Wiring (`bootstrap.py`, `config.py`)

```python
# config.py additions
retrieval_mode: Literal["vector", "hybrid"] = "vector"
retrieval_list_size: int = 20
trigram_threshold: float = 0.3
```

Validators follow the existing pattern exactly: `retrieval_list_size` via a `_check_range`-style
validator (1 to 200 inclusive, same bool-rejection guard as `retrieval_k`/`anthropic_max_tokens`
already apply, since `isinstance(True, int)` is `True` in Python and would otherwise silently accept
`RECROMANCER_RETRIEVAL_LIST_SIZE=true` as `1`); `trigram_threshold` via the same finite-range pattern
`similarity_floor` already uses (chained comparison rejects `nan`); `retrieval_mode` is a `Literal`,
so pydantic's own enum-style validation already rejects any value other than the two literals and
raises through the existing `ValidationError` -> `ConfigError` path with no new code needed beyond
registering the field (same mechanism `log_level`'s `Literal["DEBUG", ...]` already uses).

```python
# bootstrap.py: build_ask_service gains the three new keyword arguments, all sourced
# from settings exactly like the seven existing AskService constructor arguments.
def build_ask_service(
    settings: Settings, *, store: EvidenceStore, embedder: Embedder,
    chat_model: ChatModel, clock: Clock,
) -> AskService:
    return AskService(
        embedder=embedder, store=store, chat_model=chat_model,
        bundle_id=settings.chat_bundle_id, k=settings.retrieval_k,
        similarity_floor=settings.similarity_floor,
        max_tokens=settings.anthropic_max_tokens, clock=clock,
        retrieval_mode=settings.retrieval_mode,              # NEW
        retrieval_list_size=settings.retrieval_list_size,     # NEW
        trigram_threshold=settings.trigram_threshold,         # NEW
    )
```

`bootstrap.py` is the only reader of `settings.retrieval_mode` anywhere in
`backend/src/recromancer/` (requirement 1.5); it passes the value straight through to the
`AskService` constructor and never branches on it itself (no "build a different store for hybrid
mode" logic — `PostgresEvidenceStore` already implements `search_hybrid`, so the same store instance
serves both modes, matching requirement 1.5's "wire the real Evidence_Store in both modes, never a
fake").

## Data Models

One new domain type (`HybridResult`, shown above), no new table, one new migration altering an
existing table.

### Migration file: `backend/src/recromancer/db/migrations/0003_add_lexical_indexes.sql`

Numbering follows the existing two files exactly (`NNNN_lowercase_name.sql`, four-digit, the next
integer after `0002`; `db/runner.py`'s `discover()` enforces the `_NAME_PATTERN` regex and rejects
duplicate or out-of-order numbers, so `0003` is the only legal next name). Idempotency follows the
existing runner's own mechanism exactly — `run()` records each applied filename with its SHA-256
checksum in `_schema_migrations` and skips any filename already recorded (criterion 2.2's "idempotent
... applied to a database that already has it ... changes nothing and raises no error" is the
runner's existing behaviour, not new code in this migration file). The one thing *this file* must
still get right on its own is being safe to run inside the runner's single transaction
(`PostgresMigrationStore.apply` wraps every migration's SQL in `conn.transaction()`), which rules out
`CREATE INDEX CONCURRENTLY` (already true of `0002`, same comment carried over) and favours
`IF NOT EXISTS` on the extension statement for defence in depth even though the runner's own
checksum-skip already prevents a second real execution.

```sql
-- Facts from memory, verified by the first task that applies this migration against the
-- Compose_Image (pgvector/pgvector:pg16) and recorded in task notes (Risk table below):
--   pg_trgm ships as a contrib extension in postgres:16-based images (verify with
--   `SELECT * FROM pg_available_extensions WHERE name = 'pg_trgm';`).
--   word_similarity requires pg_trgm >= 9.6 semantics (ships by default in any
--   supported pg_trgm build).
--   Generated STORED columns require PostgreSQL 12+; the image is pg16.
-- No CREATE INDEX CONCURRENTLY: this file runs inside the runner's single transaction.

CREATE EXTENSION IF NOT EXISTS pg_trgm;

ALTER TABLE evidence_chunks
    ADD COLUMN text_tsv tsvector
    GENERATED ALWAYS AS (to_tsvector('english', text)) STORED;

CREATE INDEX evidence_chunks_text_tsv_gin ON evidence_chunks USING gin (text_tsv);

CREATE INDEX evidence_chunks_text_trgm_gin ON evidence_chunks USING gin (text gin_trgm_ops);
```

This satisfies requirement 2.1 exactly: one transaction (the runner's own `conn.transaction()`
wrapper), `CREATE EXTENSION IF NOT EXISTS pg_trgm`, a generated stored `tsvector` column using the
`english` configuration, a GIN index on that column, and a GIN index with `gin_trgm_ops` on the chunk
text — in that order, in one file, with no other statement. Requirement 2.3 ("leave every existing
row, column, index and extension unchanged") holds because every statement here is additive
(`CREATE EXTENSION IF NOT EXISTS`, `ADD COLUMN`, two `CREATE INDEX`); nothing is dropped, altered in
place, or renamed. Existing rows get `text_tsv` populated automatically by Postgres as part of the
generated-column mechanism — no `UPDATE`, no re-ingestion (requirement 2.3's "rows ingested before
the migration are searchable... without re-ingestion").

### `HybridResult` and the three intermediate id lists

No new persisted schema beyond the migration above. `vector_list`/`fulltext_list`/`trigram_list` are
query-time, in-memory lists of `chunk_id` strings (Postgres: extracted from the CTE result columns;
fake: built directly in Python), never written anywhere.

## Algorithms

### A1. Migration (schema change only; see SQL above)

Applying `0003_add_lexical_indexes.sql` is the only task of this spec that writes the `public` schema
of the shared local database, exactly as requirement 2.5 requires it to state. The task notes record
the result of the `pg_available_extensions`/`pg_extension` check (criterion 2.4) and the `EXPLAIN`
check (criterion 2.6), together with the date.

### A2. `search_hybrid` input validation (mirrors `_validate_search`, extended)

```text
validate_search_hybrid(vector, query_text, k, list_size, trigram_threshold):
  if type(k) is not int or not 1 <= k <= 50:
      raise VALIDATION_ERROR("k must be an int from 1 to 50")
  if type(list_size) is not int or not 1 <= list_size <= 200:
      raise VALIDATION_ERROR("list_size must be an int from 1 to 200")
  if isinstance(trigram_threshold, bool) or not isinstance(trigram_threshold, (int, float)):
      raise VALIDATION_ERROR("trigram_threshold must be a number")
  if not math.isfinite(trigram_threshold) or not 0.0 <= trigram_threshold <= 1.0:
      raise VALIDATION_ERROR("trigram_threshold must be finite and from 0.0 to 1.0")
  # vector: identical checks to _validate_search (dimensions, finite, non-zero)
  validate_search(vector, k)   # reused as-is, raises the same messages
  if query_text.strip() == "":
      raise VALIDATION_ERROR("query_text must not be blank")
```

Every check runs before any connection is opened or any in-memory dict is scanned (criterion 3.9:
"SHALL NOT query any stored data"), matching `_validate_search`'s existing placement at the very top
of `search` before `_vector_literal` is even computed.

### A3. `fuse` (the Fuser; `grounding/fusion.py`)

```text
fuse(lists, k):
  scores: dict[str, float] = {}
  for lst in lists:
      for rank, chunk_id in enumerate(lst, start=1):       # rank is one-based
          scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
  ordered = sorted(scores, key=lambda cid: (-scores[cid], cid))
  return ordered[:k]
```

`RRF_K = 60` is a module-level constant, not a parameter and not read from Settings (Glossary: "The
constant 60 is fixed in code and is not a setting"). `sorted` with a `(-score, chunk_id)` key gives
fused-score-descending, then `chunk_id`-ascending-in-code-point-order (Python's default string
comparison *is* code-point order, so no `locale`/`COLLATE` concern exists on the Python side — this
is the reason the SQL CTEs above explicitly use `COLLATE "C"` for their own `ORDER BY`, to match
Python's code-point behaviour on the Postgres side too, same convention `_SEARCH_SQL` already uses).

### A4. `search_hybrid` (Postgres): assembling three ranked id lists and fusing

```text
search_hybrid(vector, query_text, k, bundle_id, embedding_model, list_size, trigram_threshold):
  validate_search_hybrid(vector, query_text, k, list_size, trigram_threshold)
  with transaction():
      execute(_SET_TRIGRAM_THRESHOLD_SQL, {t: repr(float(trigram_threshold))})   # set_config(..., true)
      rows = execute(_SEARCH_HYBRID_SQL, {vector, workspace_id, bundle_id, embedding_model,
                                           query_text, list_size})
  by_id = {row.chunk_id: build_scored_chunk(row) for row in rows}   # same field mapping as search()
  vector_ids = [r.chunk_id for r in sorted(rows, key=rank(r.vector_rank)) if r.vector_rank is not None]
  fulltext_ids = [r.chunk_id for r in sorted(rows, key=rank(r.fulltext_rank)) if r.fulltext_rank is not None]
  trigram_ids = [r.chunk_id for r in sorted(rows, key=rank(r.trigram_rank)) if r.trigram_rank is not None]
  fused_ids = fuse([vector_ids, fulltext_ids, trigram_ids], k)
  best_vector_similarity = max((by_id[cid].similarity for cid in vector_ids), default=None)
  return HybridResult(tuple(by_id[cid] for cid in fused_ids), best_vector_similarity)
```

The Fake store's `search_hybrid` is the same five-step shape in pure Python: build the in-scope dict
(same filter `search` uses), rank each of the three lists with the fake's own scorer
(`cosine_similarity` for vector — already in `tests/fakes.py` — `_fulltext_score`/`_tokenise` and
`_word_similarity` for the other two), truncate each to `list_size`, call the shared `fuse`, resolve
ids back to `ScoredChunk` objects, compute `best_vector_similarity` from the vector list the same way.

### A5. `AskService.ask` — mode dispatch (full pipeline shown in Components above)

Summarised as a decision table:

| Mode | Retrieval call | Gate | Retrieved_Set construction |
|---|---|---|---|
| `vector` | `store.search(vector, k, bundle_id, model_id)` | per-chunk: `similarity >= floor`, dropped individually | sorted by `(-similarity, chunk_id)`, truncated to `k` — identical to pre-spec code |
| `hybrid` | `store.search_hybrid(vector, question, k, bundle_id, model_id, list_size, trigram_threshold)` | query-level: abstain iff `best_vector_similarity is None or best_vector_similarity < floor` | `result.chunks` used exactly as returned (Fused_Order), no re-sort, no per-chunk drop |

### A6. Eval_Script `--mode` (vector / hybrid / both)

```text
parse --mode (default "both"):
  if value not in {"vector", "hybrid", "both"}:
      print one redacted line to stderr; exit 2

run(mode):
  for each question:
      if mode in ("vector", "both"):
          vector_row = evaluate_in_vector_mode(question)   # forces AskService(retrieval_mode="vector")
      if mode in ("hybrid", "both"):
          hybrid_row = evaluate_in_hybrid_mode(question)    # forces AskService(retrieval_mode="hybrid")
      if mode == "both":
          print one line: id, top_vector_similarity, vector_status, vector_pass/fail,
                           hybrid_status, hybrid_pass/fail
      else:
          print one line: id, top_similarity (vector run's own top, in single-mode runs
                           "top_similarity" is simply that mode's own best/top value),
                           status, pass/fail

  if mode == "both":
      print "vector passed=<n> failed=<n> total=<n>"
      print "hybrid passed=<n> failed=<n> total=<n>"
      gate = (hybrid_passed_original19 superset-or-equal of vector_passed_original19)
             and (count(hybrid_passed_lexical) > count(vector_passed_lexical))
      print f"gate={'pass' if gate else 'fail'}"
      exit 0 if gate else 1          # criterion 6.6: in both mode, exit 0 iff the Eval_Gate passes
  else:
      print f"{mode} passed=<n> failed=<n> total=<n>"
      exit 0 if all pass else 1
```

Each question is still run through the real `AskService.ask`; the only change from the current
single-mode script is that a `both`-mode run constructs **two** `AskService` instances up front
(one with `retrieval_mode="vector"`, one with `retrieval_mode="hybrid"`, both sharing the same
`Embedder`, `EvidenceStore` and `ChatModel` instances — the store, embedder and chat model are mode-
agnostic collaborators; only `AskService.ask`'s internal branch differs) and evaluates every question
against both, exactly once each, in the same process run (requirement 6.4: "once in vector mode and
once in hybrid mode on the same data in the same run"). `live_builders` (the `Builders` context
manager) is extended to yield both `AskService` instances (or the script simply calls
`bootstrap.build_ask_service` twice with the two `Settings` objects that differ only in
`retrieval_mode`, reusing the same `store`/`embedder`/`chat_model`).

### Exit-code rule in `both` mode

Criterion 6.6 states the rule directly: in `both` mode the exit code is 0 if and only if the
Eval_Gate passes, and 1 otherwise. The gate (criterion 6.5) already requires that hybrid passes every
Original_19 question that vector passes, so no separate regression check exists in the script. In
single-mode runs the exit code is 0 when no question fails in that mode and 1 otherwise; usage,
configuration, file and dependency errors exit 2 with one redacted stderr line and no summary line.
Property 13 and the `eval_golden` unit tests (EG) cover the equivalence of `gate=pass` and exit 0.
Formerly Open Question O2, resolved by criterion 6.6 (see Resolved decisions).

## Error Handling

| Failure | Raised where | Code | Notes |
|---|---|---|---|
| Invalid `k`, `list_size`, `trigram_threshold`, vector, or blank `query_text` | `search_hybrid` (both stores) | `VALIDATION_ERROR` | names the invalid field only, never a value; no query/scan runs first (A2) |
| No chunk in any of the three lists | `search_hybrid` | — | empty `HybridResult.chunks`, `best_vector_similarity = None`, no error (criterion 3.10) |
| `retrieval_mode`/`retrieval_list_size`/`trigram_threshold` blank, unparseable, out of range | `Settings.from_env` | `CONFIG_INVALID` | message names the variable, never the value (same mechanism as existing Settings fields) |
| `store.search_hybrid` raises `RecromancerError` (ask path, hybrid mode) | `AskService` | `DEPENDENCY_UNAVAILABLE`, stage `search` | identical mapping to the existing `search`-stage mapping (`_STAGE_KIND["search"] == "store_failed"`); no new stage name needed since `search_hybrid` plays the same pipeline role as `search` |
| `--mode` value other than `vector`/`hybrid`/`both` | `eval_golden.py` argument parsing | n/a (CLI) | exit 2, exactly one redacted stderr line, no summary line (criterion 6.3) |
| Usage, configuration, golden-file, or dependency error in the eval script | `eval_golden.py` | n/a (CLI) | exit 2, one redacted line, no summary (unchanged from grounded-chat criteria 10.6/10.8) |

Safe defaults: production and demo mode use the identical code path and the identical default
(`retrieval_mode = "vector"`) until the Eval_Gate passes (criterion 1.4); `bootstrap.py` never
constructs a different `EvidenceStore` implementation for either mode (criterion 1.5) — the only
difference between the two modes anywhere in the running system is which method `AskService.ask`
calls on the one real store it already has.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a
system—essentially, a formal statement about what the system should do. Properties serve as the
bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Prework summary

The prework tool classified every acceptance criterion of Requirements 1-6 (recorded in the design
session). Criteria classified **PROPERTY** map to the eight properties below (criteria 4.3 and 4.9
are the same gate behaviour with one stated Mutation_Check and are merged into Property 6, per the
redundancy-elimination guidance below: 4.9's property is 4.3 restated with its Mutation_Check
attached, not a materially different assertion). Criteria classified **EXAMPLE**, **EDGE_CASE**, **INTEGRATION** or
**SMOKE** map to named unit/contract/integration tests in the Testing Strategy table below, not to a
Hypothesis property.

### Redundancy elimination across properties

- Requirement 3.2's per-list ordering (Fake store) and Requirement 3.6's lexical-only-hit similarity
  computation are **not** merged: one asserts list *order* against an independent re-ranking oracle,
  the other asserts a *value* (the cosine similarity number) against the same `cosine_similarity`
  helper already used by grounded-chat's search property — different assertion shapes, kept separate
  (Property 1, Property 2).
- Requirement 3.3 (scope isolation across all three lists) is its own property (Property 3) and is
  not folded into Property 1, because Property 1's generator deliberately stays single-scope (it is
  about *within-list* ordering correctness) while Property 3's generator deliberately constructs
  cross-scope collisions (it is about *leakage*) — conflating the two generators would weaken both
  (a single generator trying to do both jobs would need to draw out-of-scope data on every example,
  diluting the ordering assertion's signal, per the same reasoning grounded-chat's own search
  properties already kept separate for the single-list case).
- Requirement 3.7 (Best_Vector_Similarity) is its own property (Property 4) rather than folded into
  Property 1, because it is a single scalar derived from the *untruncated* vector list rather than a
  statement about the fused order; the two oracles (a `max()` vs. a `sorted()` comparison) test
  different code paths even though both read from the same `vector_list`.
- Requirement 4.3 and 4.9 are merged into one property (Property 6) as described above.
- Requirement 4.4 (Fused_Order used verbatim, including low-similarity Lexical_Only_Hits, once the
  gate passes) is its own property (Property 7), not merged with Property 6, because Property 6 is
  entirely about the *abstain-or-proceed* boolean decision while Property 7 is about what happens to
  the *chunk list itself* once the decision is "proceed" — a mutation that breaks one does not
  necessarily break the other (e.g. re-sorting `retrieved` after a correct gate decision breaks only
  Property 7).
- Requirement 5.1-5.5 (RRF_Oracle equality, determinism, subset, two-list, tie-break) are five
  textually distinct universal statements about the Fuser and are kept as five separate properties
  (Properties 1-5 of the Fuser's own test module... note: numbered independently below as the
  document's Property 1 is reused for the Fake store's own list-ordering property, so the Fuser's
  five properties are presented as Property 8 in this document's single sequential numbering, with
  sub-parts 8a-8e, to avoid colliding with Requirement 3's Property 1 — see numbering note below).
  Each is independently falsifiable by a distinct Mutation_Check named in requirement 5.7, which is
  itself evidence they are not redundant (a single mutation that fails all five simultaneously would
  suggest consolidation; requirement 5.7's four distinct Mutation_Checks each target a different one
  of the five, confirming each earns its place).

**Numbering note:** to keep one flat, sequentially numbered list (as the format requires) while
preserving the above reflection's grouping logic, the Fuser's five sub-properties are written as
Properties 8-12 below (not "8a-8e"), immediately following the six store/service properties numbered
1-7. Property 13 covers the Eval_Gate boolean (requirement 6.5/6.6).

### Property 1: The fake store's own lexical lists match an independent re-ranking oracle

*For any* 0 to 15 chunk texts (ASCII letters, digits and spaces only, so tokenisation is unambiguous)
stored in one in-scope bundle, and any query text built from words drawn from the same stored texts
(so at least some overlap is guaranteed by construction), the `fulltext_list` and `trigram_list`
`FakeEvidenceStore.search_hybrid` builds are each equal, as ordered lists of `chunk_id`, to an
independent re-implementation written directly in the test module (a second `_tokenise`/`_trigrams`
pair, hand-coded from the English description in the Glossary, not imported from `tests/fakes.py`).

**Oracle.** The test's own second tokeniser/scorer, built independently from the same prose
specification, not a call into the production fake's helpers.
**Generators.** Chunk texts drawn from `st.text(alphabet=string.ascii_lowercase + " ", min_size=1,
max_size=60)`; the query text is built by `st.sampled_from` over words extracted from the drawn chunk
texts, concatenated with extra random filler words, so both "exact match" and "no match" cases occur
across 100 examples without being filtered out.
**Boundary cases.** Empty chunk set; a chunk text identical to the query; a chunk text sharing no
token with the query; two chunks tied in score (same token-overlap count) — asserted to appear in
`chunk_id` ascending order.
**Mutation_Check.** Break the tie-break rule (sort by insertion order instead of `chunk_id`): this
property fails on the forced-tie boundary case.
**Validates: Requirements 3.2, 3.8**

### Property 2: A Lexical_Only_Hit's similarity is its true cosine similarity, never a lexical score

*For any* set of stored chunks and any query vector, for every chunk_id present in the fake store's
`fulltext_list` or `trigram_list` but absent from its `vector_list`, the `similarity` field of that
chunk's `ScoredChunk` in the returned `HybridResult.chunks` (when that chunk_id survives fusion into
the top `k`) equals `cosine_similarity(query_vector, stored_vector)` from the same helper
grounded-chat's own search property already uses, clamped to `[-1.0, 1.0]`.

**Oracle.** `tests/fakes.cosine_similarity`, the same brute-force helper the existing
`test_search_similarity_matches_brute_force_cosine` test already trusts (pytest.approx, rel=1e-6).
**Generators.** A composite that first builds a chunk guaranteed to score in the lexical lists (its
text contains the exact query text as a substring, forcing a top trigram/full-text rank) but whose
vector is drawn to be nearly orthogonal to the query vector (dot product near 0), so it is
constructively excluded from a small `list_size`'s `vector_list` — built this way, not by filtering,
so the Lexical_Only_Hit case is always present.
**Boundary cases.** `list_size = 1` (forces most chunks to be lexical-only for the vector list);
a chunk exactly at the trigram threshold; a chunk whose vector is exactly orthogonal (similarity
0.0).
**Mutation_Check.** Return a placeholder/lexical score (e.g. the trigram score) in the `similarity`
field for Lexical_Only_Hits instead of the true cosine value: this property fails immediately since
the two numbers are drawn from unrelated scales.
**Validates: Requirements 3.6**

### Property 3: No list contains an out-of-scope chunk, under any of the three rankings

*For any* in-scope chunk and three out-of-scope chunks (another workspace, another bundle, another
embedding model — the exact triple grounded-chat's own isolation test already seeds) whose **text is
set to be identical to the query text and whose vector is set to be identical to the query vector**
(the strongest possible false-positive bait for all three lists at once), none of `vector_list`,
`fulltext_list` or `trigram_list`, nor the fused `HybridResult.chunks`, contains any out-of-scope
chunk_id.

**Oracle.** Direct membership assertion: every returned chunk_id's `(workspace, bundle, model)` tuple
equals the query's scope tuple, checked against the test's own scope-tagging of each constructed
chunk (not re-deriving scope from the store).
**Generators.** The out-of-scope chunks are constructed, not filtered, to be *maximally* likely to
leak (identical text and vector to the query) — this is a stronger adversarial construction than a
random generator would reliably produce, matching the same "constructed, not filtered" discipline
grounded-chat requirement 1.9's isolation test and this spec's own criterion 3.12 scope test use.
**Boundary cases.** Exactly one in-scope chunk and one of each out-of-scope kind; `list_size = 1`
(the smallest window in which a leak would be most visible, since it leaves no room for a correct
match to "dilute" a wrongly-included one).
**Mutation_Check.** Drop the `bundle_id` filter from the fulltext or trigram CTE's `scope` source
only (leave the vector CTE's filter intact): this property fails because the bundle-scoped
out-of-scope chunk (identical text) now appears in that one list and survives fusion.
**Validates: Requirements 3.3, 3.12**

### Property 4: Best_Vector_Similarity equals the true maximum over the (list_size-bounded) Vector_List

*For any* set of stored in-scope chunks, any query vector, and any `list_size` from 1 to 200,
`HybridResult.best_vector_similarity` equals `max(cosine_similarity(query, v) for v in the top
list_size vectors by that same similarity)`, or `None` when no chunk is in scope, computed
independently in the test by sorting all in-scope vectors by brute-force cosine similarity, taking
the first `list_size`, and taking their max.

**Oracle.** `max()` over an independently sorted-and-truncated list, built with the same
`cosine_similarity` helper, never calling `search_hybrid` to produce the comparison value.
**Generators.** 0 to 60 in-scope chunks with vectors drawn as random unit vectors (same construction
as grounded-chat's Property 1 generator); `list_size` from `st.integers(1, 200)`, deliberately
including values both smaller and larger than the number of stored chunks.
**Boundary cases.** Zero in-scope chunks (`best_vector_similarity is None`); `list_size` exactly
equal to the chunk count; `list_size` far smaller than the chunk count (so the untruncated maximum
over *all* chunks could differ from the `list_size`-bounded maximum — the generator deliberately
includes a case where the single best-matching vector would be truncated out of a small
`list_size`'s window, to prove the design's "bounded by list_size" semantics rather than "true global
max" semantics).
**Mutation_Check.** Compute the max over every in-scope chunk regardless of `list_size` (a global maximum
instead of the `list_size`-bounded one): this property fails on the deliberately
included small-`list_size` boundary case.
**Validates: Requirements 3.7**

### Property 5: The fusion-vs-identity relationship — fused result is empty iff every list is empty

*For any* set of stored chunks, query vector and query text, `HybridResult.chunks` is empty if and
only if `vector_list`, `fulltext_list` and `trigram_list` are all empty, and in that empty case
`best_vector_similarity` is `None`.

**Oracle.** A direct `and`/`or` over the three lists' own emptiness, computed in the test from the
same three lists the test independently builds for Properties 1-4, not from re-running
`search_hybrid`.
**Generators.** A composite that can independently choose, per list, whether it is empty (by
choosing a query/threshold combination known to produce zero matches for that one ranking) or
non-empty, covering all eight boolean combinations across repeated runs.
**Boundary cases.** All three empty (no stored chunks at all, or a query/threshold combination that
matches nothing in any list); exactly one list non-empty (each of the three in turn).
**Mutation_Check.** Return a non-empty `HybridResult.chunks` with a default/placeholder chunk when
all three lists are empty instead of truly returning nothing: this property fails on the
all-three-empty case.
**Validates: Requirements 3.10**

### Property 6: The hybrid gate depends only on Best_Vector_Similarity versus the floor

*For any* stored chunks, query vector, query text and floor, if `best_vector_similarity` is `None` or
strictly less than the floor, then `AskService.ask` in hybrid mode returns `status="abstained"` with
`answer == ABSTENTION_MESSAGE` and empty citations, **and** the Fake_Chat_Model's `complete` is never
called — regardless of what the lexical lists contain, including a deliberately constructed case
where a lexical list contains a chunk whose text is an exact, unambiguous match for the question
(the "lexical rescue" attempt named in criterion 4.8(a)). Conversely, when `best_vector_similarity`
equals the floor exactly, the gate passes (does not abstain for this reason alone).

**Oracle.** Two direct assertions: the returned `AskResult`'s shape, and `FakeChatModel.calls == []`
(call-count assertion, not a re-implementation of the gate logic — the gate's *definition* is the
property itself, so the test checks the two observable consequences the requirement names, not a
parallel recomputation of "should it abstain").
**Generators.** A composite that first decides `best_vector_similarity`'s relationship to the floor
(strictly below, exactly equal, strictly above) by constructing the stored vectors to realise that
case exactly (not by drawing randomly and filtering), then independently decides, for the
strictly-below and exactly-equal cases, whether to also plant a lexically-perfect-match chunk (the
rescue attempt) — so the "floor gates regardless of lexical content" claim is exercised with and
without a maximally tempting lexical distractor on every run.
**Boundary cases.** `best_vector_similarity is None` (empty Vector_List, e.g. zero stored chunks, or
`list_size` so small combined with a scope filter that nothing survives); exactly at the floor;
one ULP below the floor (float boundary).
**Mutation_Check (named in requirement 4.9, reused here).** Apply the floor per-chunk on the fused
list instead of as a single query-level gate on `best_vector_similarity` (i.e. revert to
vector-mode-style filtering inside hybrid mode): this property fails on the planted-lexical-rescue
case, because the per-chunk mutation would let the lexically-perfect chunk through even though
`best_vector_similarity` is below the floor, while this property demands abstention and zero
Chat_Model calls in that exact case.
**Validates: Requirements 4.3, 4.9**

### Property 7: Once the gate passes, the Retrieved_Set is the store's Fused_Order, unmodified

*For any* stored chunks and query such that `best_vector_similarity >= floor`, including a
deliberately planted Lexical_Only_Hit chunk whose own vector similarity is below the floor, the list
of chunks `AskService` passes to `render_user_prompt` in hybrid mode is identical, element-for-element
in order, to `HybridResult.chunks` as returned by the store — no re-sort by similarity, no removal of
the low-similarity Lexical_Only_Hit, no truncation beyond what the store already applied.

**Oracle.** Direct list identity comparison (`==`, dataclasses are equality-comparable) against the
exact `HybridResult.chunks` the test's `FakeEvidenceStore.search_hybrid` call returns, captured
before `AskService.ask` is invoked, via a thin store wrapper that records what it returned (the same
"capture collaborator arguments/returns" technique `ListStore` already uses in
`test_ask_service.py`).
**Generators.** A composite that plants at least one chunk which is a Lexical_Only_Hit (present in a
lexical list, absent from the vector list within `list_size`) with a similarity deliberately drawn
below the floor, alongside enough other chunks that the Fused_Order is non-trivial (not a
single-element list, so "no re-sort" is actually exercised rather than vacuously true).
**Boundary cases.** The Lexical_Only_Hit ranked first in the Fused_Order; ranked last; the only chunk
in the whole Retrieved_Set (degenerate single-element case, kept as a boundary alongside the
non-trivial main case, not replacing it).
**Mutation_Check.** Re-sort `retrieved` by `(-similarity, chunk_id)` before use in hybrid mode (the
vector-mode behaviour, accidentally applied to the hybrid branch): this property fails because the
planted low-similarity Lexical_Only_Hit moves to the end (or is excluded entirely by a floor-filter
mutation), changing both its position and, under a filter mutation, its presence.
**Validates: Requirements 4.4**

### Property 8: `fuse` equals the RRF_Oracle

*For any* three lists, each 0 to 30 distinct `chunk_id` strings drawn from a shared pool of 40
(so cross-list repeats are common, exercising real fusion rather than three disjoint lists), including
`chunk_id` values whose characters make code-point order differ from a locale-aware sort (e.g. mixing
`"Z"`, `"a"`, `"_"`, and a non-ASCII code point such as `"é"`), and any `k` from 1 to 50, `fuse(lists,
k)` equals an RRF_Oracle written directly in the test (recomputing the same sum-of-reciprocal-ranks
definition from the Glossary's prose, not importing `grounding.fusion`).

**Oracle.** The hand-written RRF_Oracle, independently coded from the Glossary text.
**Generators.** `st.lists(st.sampled_from(pool), unique=True, max_size=30)` for each of the three
lists, drawn from one shared 40-item pool so overlaps are frequent; `k` from `st.integers(1, 50)`.
**Boundary cases.** All three lists empty (`fuse` returns `[]`); one list only; `k` larger than the
total distinct id count across all lists; every id appearing in all three lists at the same rank.
**Mutation_Check.** Change `RRF_K` from 60 to 1: this property fails on any fixture with more than
one id (the relative weighting of early vs. late ranks shifts enough that at least one ordering pair
flips across 100 random examples).
**Validates: Requirements 5.1**

### Property 9: `fuse` is deterministic and invariant to pool renaming that preserves code-point order

*For any* three lists and `k`, two separate calls to `fuse` with the same inputs return the same
output (determinism); and if every `chunk_id` in the pool is replaced by a new string such that the
relative code-point order of the renamed ids matches the original pool's order exactly (an
order-preserving bijection), then `fuse` on the renamed lists returns the renaming applied to the
original `fuse` output, in the same positions.

**Oracle.** Direct equality between two calls (determinism half); for the renaming half, the oracle
is "apply the same bijection to the first call's output" — an operation defined entirely in the test,
not by calling `fuse` twice and comparing.
**Generators.** Same list/pool generator as Property 8; the renaming bijection is built by sorting
the original pool, assigning each element a fresh unique string in the same relative order (for
example zero-padded integers as strings, which sort identically to their integer order and
differently from the original pool's natural order, deliberately decoupling the two orderings except
for the preserved relative order).
**Boundary cases.** A pool of size 1 (trivial bijection); a renaming that maps ASCII ids to ids
containing non-ASCII code points while preserving order (stresses that `fuse`'s tie-break genuinely
uses code-point comparison, not byte length or locale).
**Mutation_Check.** Introduce incidental non-determinism (e.g. iterate over a `set` instead of
preserving list order when building the `scores` dict — in CPython this is usually stable, but
sorting ties by insertion order instead of explicit `chunk_id` comparison breaks under the renaming
check): this property fails on the renaming sub-case because tie order would then depend on
iteration/hash order of the original strings, not their replacement.
**Validates: Requirements 5.2**

### Property 10: `fuse`'s output is a deduplicated, size-bounded subset of the union of the lists

*For any* three lists and `k` from 1 to 50, `fuse(lists, k)` contains no duplicate id, every id it
returns appears in at least one of the three input lists, it has at most `k` entries, and it has
exactly `min(k, size of the union of the three lists)` entries.

**Oracle.** `len(set(fuse(...))) == len(fuse(...))` (no duplicates); `set(fuse(...)) <= union` (subset);
`len(fuse(...)) == min(k, len(union))` (exact count) — three independent checks, each computed
directly from the input lists in the test, no re-implementation of RRF needed for this property.
**Generators.** Same as Property 8.
**Boundary cases.** `k` greater than the union size (every result from the union, no padding); `k`
smaller than the union size; the three lists pairwise disjoint (union size is the simple sum); the
three lists identical (union size equals one list's size).
**Mutation_Check.** Concatenate the three lists and truncate to `k` without deduplicating: this
property fails immediately whenever a `chunk_id` repeats across lists (which the shared-pool
generator makes common), since the concatenation would contain duplicates and therefore have more
than `min(k, union size)` *distinct* ids missing or an outright duplicate present.
**Validates: Requirements 5.3**

### Property 11: A chunk ranked in two lists at rank r outranks a chunk ranked in one list at rank r

*For any* three lists constructed so that chunk X appears in exactly two of the three lists at the
same rank `r` in each, and chunk Y appears in exactly one of the three lists at rank `r` (and neither
X nor Y appears anywhere else), `fuse`'s output places X strictly before Y, and X's fused score is
strictly greater than Y's.

**Oracle.** Direct score comparison: X's score is `2 / (RRF_K + r)`, Y's is `1 / (RRF_K + r)` — both
computed directly from the RRF definition in the test, then compared with `>`, plus a positional
assertion on `fuse`'s output list.
**Generators.** A composite that **constructs** the three lists directly to realise this shape — it
places X at index `r - 1` (zero-based) in exactly two of the three lists (chosen by
`st.sampled_from` over the three ways to choose 2-of-3 lists) and fills the remaining positions
up to `r` with distinct filler ids so X is genuinely at rank `r`, then places Y at rank `r` in
the one remaining list with its own distinct filler prefix — never built by drawing random lists and
filtering for this shape (requirement 5.4's explicit instruction).
**Boundary cases.** `r = 1` (both at the top of their lists); a large `r` (e.g. 30, the max list
length;) all three 2-of-3 list combinations for X.
**Mutation_Check.** Sum only a chunk's first-encountered list contribution instead of every list it
appears in: this property fails because X's score would then equal Y's score exactly
(`1 / (RRF_K + r)` each), violating the strict inequality.
**Validates: Requirements 5.4**

### Property 12: Ties in fused score break by Chunk_Id ascending code-point order

*For any* three lists, every pair of chunk_ids with exactly equal fused scores appears in `fuse`'s
output (when both are within the first `k`) in `chunk_id` ascending code-point order, and this holds
in particular for the forced-tie case where two ids never appear in any list at all (both score 0.0,
excluded from the output rather than compared — a zero/zero "tie" is not actually returned, since
`fuse` only returns ids present in at least one list; this boundary is asserted as "absent from
output", not as an ordering claim).

**Oracle.** `all(a < b for a, b in zip(tied_in_output, tied_in_output[1:]))` restricted to the subset
of `fuse`'s output whose score (recomputed independently by the test's own RRF_Oracle) is exactly
equal across consecutive entries.
**Generators.** Same shared-pool generator as Property 8, with an added forced-tie construction:
duplicate the same list twice with two different ids swapped into the same rank position across two
separate `fuse` calls, so at least one exact-score tie is present in most examples (ties occur
naturally often enough with a 40-id pool and up to 30-length lists that no filtering is needed, but
the swap construction guarantees at least one tie is present every single run rather than
probabilistically).
**Boundary cases.** Two ids tied for the very last kept position (`k` cuts off right after the tied
pair — order still must be correct even though only one of the tied pair might survive truncation,
in `chunk_id` order); a three-way tie.
**Mutation_Check.** Break ties by reversed `chunk_id` order (descending) instead of ascending: this
property fails on every example containing a tie, which the construction guarantees.
**Validates: Requirements 5.5**

### Property 13: The Eval_Gate boolean is exactly its stated definition

*For any* assignment of pass/fail outcomes to the 19 Original_19 questions and the 4
Lexical_Questions under both vector and hybrid mode (23 x 2 independent booleans), the Eval_Script's
printed `gate=pass`/`gate=fail` line equals `pass` if and only if (a) for every Original_19 question
that passed under vector mode, it also passed under hybrid mode, and (b) the count of Lexical_Questions
passing under hybrid mode is strictly greater than the count passing under vector mode.

**Oracle.** The same two-clause boolean expression, computed directly from the generated pass/fail
assignment in the test (not by invoking `eval_golden.py`'s gate logic a second time under a different
name — the test constructs the assignment, feeds it through the actual `_evaluate_all`-adjacent gate
function under test, and separately recomputes clauses (a) and (b) by hand from the same assignment
dict to compare).
**Generators.** `st.dictionaries` mapping each of the 23 question ids to a `(vector_passed,
hybrid_passed)` boolean pair, drawn independently per question — deliberately including the
all-combinations case rather than only "realistic" improvement patterns, since the gate's definition
must hold for any input, not just plausible eval runs.
**Boundary cases.** Every Original_19 question passes under both modes and every Lexical_Question
passes under neither (gate fails on clause (b) alone); one Original_19 question passes under vector
but fails under hybrid (gate fails on clause (a) alone, regardless of clause (b)); hybrid passes
exactly one more Lexical_Question than vector (gate passes, boundary of the strict inequality); equal
Lexical_Question pass counts (gate fails on clause (b), boundary of "strictly greater").
**Mutation_Check.** Change clause (b)'s strict `>` to `>=`: this property fails on the
equal-Lexical_Question-pass-count boundary case, which the generator always includes as one of its
explicit boundary examples.
**Validates: Requirements 6.5, 6.6**

## Testing Strategy

PBT applies to the thirteen properties above, each a pure-logic or fake-store-backed universal claim.
It does not apply to: the migration file itself (schema change, one-shot, INTEGRATION — Risk table
below); the `EXPLAIN`/extension-availability checks (INTEGRATION/SMOKE, single run against the real
Compose_Image); the Postgres side of `search_hybrid`'s own ranking (contract-level, membership/order
on unambiguous fixtures only, per requirement 3.8 — never exact-score equality against the fake); the
Eval_Script's CLI argument parsing and output formatting (EXAMPLE, mirrors existing `test_eval_golden.py`
patterns); and the golden-questions file schema additions (EXAMPLE, mirrors existing
`test_golden_questions_file.py`). Each property test runs at least 100 examples (the repo's `default`
Hypothesis profile) and carries a comment `# Feature: hybrid-retrieval, Property N: <title>`.

### Test files

| Code | File | Kind |
|---|---|---|
| FL | `tests/property/test_fusion_properties.py` (Properties 8-12) | property |
| FLU | `tests/unit/test_fusion.py` (examples: all-empty, one-list-only, hand-computed score with constant 60, first-in-one-vs-second-in-all-three — requirement 5.6) | unit |
| SH | `tests/property/test_search_hybrid_properties.py` (Properties 1-5) | property |
| SHC | `tests/contract/test_evidence_store_contract.py` (extended: `search_hybrid` cases per criteria 3.2-3.4, 3.6, 3.7, 3.9, 3.10, run against fake always and Postgres where configured) | contract |
| SHU | `tests/unit/test_evidence_store_hybrid.py` (edge cases: invalid k/list_size/trigram_threshold/vector/blank query_text per criterion 3.9; leak test per criterion 3.11) | unit |
| GT | `tests/property/test_hybrid_gate_property.py` (Property 6) | property |
| FO | `tests/property/test_fused_order_property.py` (Property 7) | property |
| AS2 | `tests/unit/test_ask_service.py` (extended: four named examples of criterion 4.8, vector-mode-matches-pre-spec regression, hybrid wiring example of criterion 4.2) | unit |
| LOG2 | `tests/unit/test_ask_service.py` (extended: `LOG_FIELDS` gains `retrieval_mode`; one assertion per mode value) | unit |
| CFG2 | `tests/unit/test_config.py` (extended: bounds/blank/non-numeric for `retrieval_mode`, `retrieval_list_size`, `trigram_threshold`; `log_safe_summary` lists all three; criterion 1.6) | unit |
| MIG | `tests/integration/test_migration_0003.py` (NEW: extension availability skip-aware per criterion 2.4; idempotent re-apply; existing rows/columns/indexes unchanged; `EXPLAIN` usability per criterion 2.6) | integration |
| EG | `tests/unit/test_eval_golden.py` (extended: `--mode` argument parsing, `both`-mode table/summary format, exit-code boundary cases) | unit |
| GQ2 | `tests/unit/test_golden_questions_file.py` (extended: count 23, `lex-` prefix count >= 4, expected ids exist in bundle) | unit |
| GATE | `tests/property/test_eval_gate_property.py` (Property 13) | property |
| IC2 | `tests/unit/test_import_contracts.py` (unchanged; the new `db -> grounding.fusion` edge needs no contract edit per the layering analysis above, so this file's existing assertions continue to pass unmodified, plus `test_lint_imports_passes_on_real_tree` re-run) | unit |

### Mutation_Check and SHA-256 recording (requirement 5.8)

Before each task that introduces Properties 8-12 (the Fuser) and Property 6 (the hybrid gate,
requirement 4.9's own named Mutation_Check) is marked complete, the implementer applies the stated
mutation to `grounding/fusion.py` or `service/ask.py`, records `Get-FileHash -Algorithm SHA256
<file>` before the mutation, runs the named test and confirms it fails, reverts the mutation, records
the hash again (must equal the first), and records both hashes and the failing test's name in the
task notes — the same discipline requirement 5.8 specifies, applied to exactly the five Mutation_Checks
of requirement 5.7 plus requirement 4.9's gate Mutation_Check.

### Traceability

| Criterion | Component | Test |
|---|---|---|
| R1.1 | `config.py` fields, `.env.example` | CFG2 |
| R1.2 | `ConfigError`, message excludes value | CFG2 |
| R1.3 | default unset -> vector, pre-spec behaviour | AS2 (regression example) |
| R1.4 | default stays vector pre-gate | CFG2 (default assertion) |
| R1.5 | bootstrap sole reader, real store in both modes | manual review; `bootstrap.py` (no fake wiring, matches existing C6/criterion 9.11-style review) |
| R1.6 | bounds/blank/non-numeric test coverage | CFG2 |
| R1.7 | DEV_SETUP documentation | task (docs edit, not a test) |
| R1.8 | `log_safe_summary` lists new settings | CFG2 |
| R2.1 | migration SQL shape | A1; MIG |
| R2.2 | idempotent re-apply | MIG; existing `test_migration_properties.py` generic idempotency property (unchanged, still covers this migration as one more fixture) |
| R2.3 | existing rows/columns/indexes unchanged, no re-ingestion | MIG |
| R2.4 | extension availability, skip reason | MIG |
| R2.5 | task notes: sole `public`-schema write | task notes |
| R2.6 | `EXPLAIN` usability | MIG |
| R2.7 | no new service/dependency/module | manual review; IC2 (`test_lint_imports_passes_on_real_tree`) |
| R3.1 | `search_hybrid` signature, `search` unchanged | SHC; existing `test_evidence_store_contract.py` search tests (unchanged, still pass) |
| R3.2 | three lists, tie-break | Property 1 (SH); SHC (Postgres, unambiguous cases) |
| R3.3 | scope filter on all three lists | Property 3 (SH); SHC |
| R3.4 | fuse with Fuser, first k of Fused_Order | SHC (wiring example); Properties 8-12 (FL) prove the Fuser itself |
| R3.5 | Fuser pure, stdlib-only, shared, no contract change | manual review; IC2; Fuser location analysis above |
| R3.6 | Lexical_Only_Hit similarity, clamped | Property 2 (SH) |
| R3.7 | Best_Vector_Similarity over whole Vector_List | Property 4 (SH) |
| R3.8 | fake's lexical lists, stated differences, no cross-store score equality | Property 1 (SH); "Known differences" table above |
| R3.9 | invalid-input validation, no query | SHU |
| R3.10 | empty-result shape | Property 5 (SH); SHU (example) |
| R3.11 | no query/vector/text leakage | SHU (sentinel, mirrors existing leak test) |
| R3.12 | contract suite coverage, scope test | SHC |
| R4.1 | vector mode unchanged | AS2 (regression example, criterion 4.8(d)) |
| R4.2 | hybrid mode calls `search_hybrid` with Question | AS2 (wiring example) |
| R4.3 | query-level gate, floor-equal passes | Property 6 (GT) |
| R4.4 | Fused_Order used verbatim once gate passes | Property 7 (FO) |
| R4.5 | Question reaches only embed/search_hybrid/prompt; sentinel extended | AS2 (extends existing `test_question_text_reaches_only_embedder_and_chat_model`) |
| R4.6 | every other pipeline step unchanged | existing grounded-chat property/unit tests (regression, unmodified) |
| R4.7 | Decision: `retrieval_mode` joins the ask log record (fixed two-value string); sentinel log test extended; no Question text | LOG2 |
| R4.8 | four named example cases (a)-(d) | AS2 |
| R4.9 | gate property + Mutation_Check | Property 6 (GT), merged with R4.3 |
| R5.1 | RRF_Oracle equality | Property 8 (FL) |
| R5.2 | determinism, renaming invariance | Property 9 (FL) |
| R5.3 | subset, no duplicates, size bound | Property 10 (FL) |
| R5.4 | two-list-beats-one-list at equal rank | Property 11 (FL) |
| R5.5 | tie-break by Chunk_Id ascending | Property 12 (FL) |
| R5.6 | four named example cases | FLU |
| R5.7 | Mutation_Checks recorded and run | task notes; Properties 8-12's own Mutation_Check fields |
| R5.8 | SHA-256 hash recording | task notes |
| R5.9 | existing tests unchanged, coverage >= 85%, lint/type/import gates | CI gate (unchanged mechanism); IC2 |
| R6.1 | golden file grows to 23, `lex-` prefix, valid expected ids | GQ2 |
| R6.2 | test file extended with new assertions | GQ2 (same item as R6.1) |
| R6.3 | `--mode` parsing, invalid value exit 2 | EG |
| R6.4 | `both`-mode output format, two summary lines | EG |
| R6.5 | `gate=pass`/`gate=fail` line, Eval_Gate definition | Property 13 (GATE) |
| R6.6 | `both` mode: exit 0 iff Eval_Gate passes (Algorithm A6); single mode: exit 0 iff no failure; exit 2 on usage/config/file/dependency errors; no Question, evidence, model text or key in either stream | Property 13 (GATE); EG (exit codes, exit-2 paths, redaction sentinel) |
| R6.7 | MANUAL marking, no Kiro task calls Anthropic or reads `.env` | task notes; Manual Steps section |
| R6.8 | default change on gate pass/fail, task notes | deferred (outcome-dependent manual step, see Manual Steps) |
| R6.9 | task notes record gate interpretation | task notes |
| R6.10 | grounded-chat floor-default correction in exactly the listed sections (requirements.md 9.3, 10.11, Decisions entry 2; design.md item 2 verify-only, Decisions entry 2, Manual Steps step 5) | "Grounded-chat correction" section; task notes (changed-line list grouped by section) |
| R6.11 | SHA-256 before/after of both files, changed-line list, statement that every changed line states the floor default; Settings default 0.60 asserted | CFG2 (`test_defaults` asserts `similarity_floor == 0.60`); task notes for hashes and line list |
| R3.13 | `structure.md` `grounding/` line names rank fusion, no other line changes | task notes (diff of that one line) in the task that adds `grounding/fusion.py`; manual review |

## Grounded-chat correction (Requirement 6.10/6.11)

"Design item 2" in criterion 6.10 is the code block of `### Settings additions (config.py) and
.env.example` in `.kiro/specs/grounded-chat/design.md` (the numbered Decisions list is a different,
later section). Its text at the time of this design is:

```python
anthropic_model_id: str = "claude-sonnet-5-5"            # Settings value, never a constant (R2.3, Decision 27)
anthropic_base_url: str = "https://api.anthropic.com"
anthropic_timeout_seconds: float = 30.0                  # 1.0 to 120.0 inclusive
anthropic_max_tokens: int = 1024                          # 64 to 4096 inclusive
chat_bundle_id: str = "ledgerline"                        # non-empty
retrieval_k: int = 8                                      # 1 to 50 inclusive
similarity_floor: float = 0.60                            # -1.0 to 1.0 inclusive; safety margin, not a separator (task 2.7)
```

**This code block already shows `0.60`, not `0.0`** (corrected by grounded-chat task 3.4, which also
set the `config.py` default, `.env.example`, `docs/DEV_SETUP.md` and the config tests). Criterion 6.10
makes design item 2 verify-only: the implementer checks that the block says 0.60 and edits it only if
it does not.

**Exact edit surface (criterion 6.10; every other byte of both files stays identical).** The user
accepted the proposal that this list, and nothing broader, is the scope:

| File | Section | Action |
|---|---|---|
| `grounded-chat/requirements.md` | criterion 9.3 | replace the statement of 0.0 / "provisional" as the default with 0.60 |
| `grounded-chat/requirements.md` | criterion 10.11 | same |
| `grounded-chat/requirements.md` | Decisions entry 2 | same |
| `grounded-chat/design.md` | item 2 (Settings additions code block) | verify only; edit only if it does not already say 0.60 |
| `grounded-chat/design.md` | Decisions entry 2 | replace the statement of 0.0 / "provisional" as the default with 0.60 |
| `grounded-chat/design.md` | Manual Steps step 5 | same |

Historical narrative about calibration that states no default value stays unchanged, and so does any
other mention of 0.0 that is not a statement of the default `similarity_floor`.

**Recording (criterion 6.11).** In the task notes, the implementer records for each of the two files
the SHA-256 before and after the edit (`Get-FileHash -Algorithm SHA256 <file>`), the changed line
numbers grouped by the section names in the table above, and a statement that every changed line
states the floor default. The Settings default of `similarity_floor` is already 0.60 in code and
`test_config.py::test_defaults` already asserts it (CFG2 keeps that assertion), so no code change
is needed for 6.11.

## Manual Steps

All commands run from `backend/` with the venv active, PowerShell, one at a time.

**1. Apply the migration against the local Compose database:**

```powershell
docker compose up -d
python -m recromancer.db.migrate
```

This is the one `public`-schema write of this spec (criterion 2.5); confirm `pg_trgm` now appears in
`pg_extension` (criterion 2.4) using the command pattern `0002`'s own header comment already used:

```powershell
docker exec recromancer-db-1 psql -U recromancer -d recromancer -At -c "SELECT extname FROM pg_extension WHERE extname = 'pg_trgm';"
```

**2. Run the golden-question evaluation in `both` mode** (first embedding download and live model
calls can exceed 60 seconds; requires `RECROMANCER_ANTHROPIC_API_KEY` set in `.env`):

```powershell
python ..\scripts\eval_golden.py --mode both
```

**3. Record the Eval_Gate result** (Requirement 6.7-6.9): paste the printed table and the three
summary lines (`vector passed=...`, `hybrid passed=...`, `gate=...`) into the task notes. If
`gate=pass`, a follow-up task changes `retrieval_mode`'s default to `hybrid` in `config.py`,
`.env.example` and `docs/DEV_SETUP.md` (criterion 6.8) and records the date; if `gate=fail`, the
default stays `vector` and the task notes record "gate failed" with the printed lines.

**4. Ask a question in hybrid mode manually** (optional sanity check, mirrors grounded-chat's own
manual ask step):

```powershell
$env:RECROMANCER_RETRIEVAL_MODE = "hybrid"
uvicorn recromancer.bootstrap:app_factory --factory --host 127.0.0.1 --port 8000
```

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/ask -ContentType 'application/json' -Body '{"question":"What does the Idempotency-Key header do?"}'
```

```powershell
Remove-Item Env:RECROMANCER_RETRIEVAL_MODE
```

## Resolved decisions

No open questions remain. The three questions raised during design were resolved by the user
("accept all three proposals") and are now stated by requirements.md:

1. **`structure.md` edit (was O1).** Criterion 3.13: the task that adds `grounding/fusion.py` also
   changes the `grounding/` line of `.kiro/steering/structure.md` to
   `text utils, verifier, rank fusion (stdlib only)` and changes no other line.
2. **`both`-mode exit code (was O2).** Criterion 6.6: in `both` mode the exit code is 0 if and only if
   the Eval_Gate passes. Algorithm A6 and the "Exit-code rule in `both` mode" section follow it, with no
   separate regression check.
3. **Grounded-chat floor correction scope (was O3).** Criterion 6.10 lists the exact sections:
   requirements.md criterion 9.3, criterion 10.11 and Decisions entry 2; design.md item 2
   (verify-only), Decisions entry 2 and Manual Steps step 5. Criterion 6.11 requires the hash and
   changed-line record. The "Grounded-chat correction" section follows it.
4. **Ask log field (criterion 4.7).** Decision: `retrieval_mode` is added to the single INFO record per
   ask (see "Logging field"), and the sentinel logging test is extended to expect it.
5. **Trigram operator.** Decision: the trigram list filters with `<%` and a transaction-local
   `pg_trgm.word_similarity_threshold`, so criterion 2.6's EXPLAIN check can pass (see SQL and Risk 10).

## Risks (facts from memory)

Each is verified by the first task that uses it; the task note records the result.

| # | Risk | First task that verifies it |
|---|---|---|
| 1 | `pg_trgm` ships as a contrib extension available in the `pgvector/pgvector:pg16` image (confirmed available via `pg_available_extensions`, same way `0002`'s header comment already verified the `vector` extension's version) | first migration task, via `SELECT * FROM pg_available_extensions WHERE name = 'pg_trgm';` against the compose database, recorded in task notes with the output and date |
| 2 | `word_similarity` exists in the `pg_trgm` version bundled with that image (the function ships with `pg_trgm` from PostgreSQL 9.6 onward; pg16's bundled version is expected to include it) | same migration task, via `SELECT word_similarity('a', 'a');` after `CREATE EXTENSION`, confirming the function resolves and returns a float |
| 3 | `websearch_to_tsquery('english', ...)` is a built-in function requiring no extension beyond core Postgres full-text search (available since PostgreSQL 11) | same migration task, via a direct `SELECT websearch_to_tsquery('english', 'test');` smoke query |
| 4 | Generated `STORED` columns (`GENERATED ALWAYS AS (...) STORED`) are supported in PostgreSQL 12 and later; pg16 supports them | same migration task; the `ALTER TABLE ... ADD COLUMN ... GENERATED ALWAYS AS (...) STORED` statement succeeding is itself the verification (it would raise a syntax/version error otherwise) |
| 5 | `gin_trgm_ops` is the correct opclass name for a GIN trigram index (not `gist_trgm_ops`, which is for GiST) | same migration task; `CREATE INDEX ... USING gin (text gin_trgm_ops)` succeeding and the `EXPLAIN` check (criterion 2.6) confirming the planner recognizes it as usable |
| 6 | The planner can use the new GIN indexes on the small Ledgerline-scale table only when forced (`enable_seqscan = off` or a large enough seeded fixture) — criterion 2.6 checks usability, not that the planner chooses them unforced, matching the same caveat grounded-chat's own HNSW-index Decision 8 already recorded for the vector index at this scale | first migration task, via the `EXPLAIN` check seeded with enough synthetic rows (or `enable_seqscan`/`enable_bitmapscan` session settings off) per criterion 2.6, recorded in task notes |
| 7 | `psycopg`'s sync `ConnectionPool` plus `anyio.to_thread` (the existing pattern `db/postgres.py` already uses, documented in that module's own docstring: "psycopg's async API refuses the default Windows `ProactorEventLoop`") continues to be the correct approach for `search_hybrid`, since it issues no new async-driver code, only a new SQL string executed through the same `self._run("search_hybrid", work)` wrapper `search` already uses | no new verification needed — `search_hybrid` reuses the exact `_run`/worker-thread mechanism `search` already has, confirmed by reading `evidence_store.py`; recorded as a risk only because the brief explicitly asked for it, not because new doubt exists |
| 8 | Python's default string comparison (`<`, `sorted()`) is code-point order, matching `COLLATE "C"` on the Postgres side, for every `chunk_id` the ingestion pipeline can produce (ids are `<item_id>#NNNN`, ASCII-only per the existing chunking code's `f"{item.id}#{index:04d}"` format) | Property 9's renaming-invariance generator, which deliberately includes non-ASCII code points to confirm the comparison still agrees at the Python level; the Postgres side is covered by the existing `0002`-era convention already verified in grounded-chat (same `COLLATE "C"` clause, same reasoning) |
| 9 | `pytest-cov`'s 85 percent floor still holds with the new small modules (`grounding/fusion.py`, the `search_hybrid` method, three new Settings fields, the `AskService` mode branch, `eval_golden.py`'s `--mode` handling) | every task boundary (existing CI gate, unchanged mechanism) |
| 10 | `word_similarity(q, text) >= t` and `ORDER BY word_similarity(...)` cannot use a `gin_trgm_ops` index; only the `<%` operator can, and it reads `pg_trgm.word_similarity_threshold`. `set_config('pg_trgm.word_similarity_threshold', <text>, true)` with third argument `true` is transaction-local, accepts a bound parameter (unlike `SET LOCAL`), and must run on the same connection and transaction as the search query. The design assumes `<%` matches when the score is at least the threshold (same semantics as criterion 3.2) | first migration/store task, via the criterion 2.6 EXPLAIN test on the trigram query (expects a Bitmap Index Scan on `evidence_chunks_text_trgm_gin`, with `enable_seqscan` off or enough seeded rows), plus a Postgres contract case with a chunk scoring exactly at the threshold; the result is recorded in task notes. If `<%` proves strict (greater than), the design adds a second predicate `word_similarity(...) >= t` after the indexed `<%` filter with the threshold lowered by one ULP |
| 11 | A CTE referenced more than once is materialized by default (PostgreSQL 12+), which hides the base table from the planner. The list CTEs therefore reference `evidence_chunks` directly instead of a shared `scope` CTE | same EXPLAIN test as Risk 11, applied to the full-text query (expects an index scan on `evidence_chunks_text_tsv_gin`) |
| 12 | The full default `pytest` run (property tests at the `default` profile, 100 examples each) stays within the existing ~46-50 s budget after adding thirteen new property tests; if at risk, the Fuser's five properties (Properties 8-12, each drawing from a 40-id pool with lists up to 30 long) are the first candidates to move to `ci`-profile-only, mirroring grounded-chat Risk 10's own stated fallback order | measured in the first property task of this spec |
