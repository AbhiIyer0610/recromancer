# Implementation Plan: Grounded Chat

## Overview

The plan has two top-level groups. Each group is one Kiro execution request and leaves the repository
green (ruff, format, mypy, import contracts, tests, coverage of at least 85 percent). The language is
Python 3.11+ (fixed by the design). Order follows risk: the demo path comes first.

1. **Group 1, vertical slice** (11 sub-tasks): settings, ports, search on both stores, the pure
   parser and verifier with the three headline properties, prompting, the Ask_Service, the Anthropic
   adapter, the two routes, the bootstrap wiring and the DEV_SETUP section. It ends with the gate and
   the printed manual commands. After this group the user can start the API and ask a real question.
2. **Group 2, hardening and measurement** (9 sub-tasks): the remaining properties with their recorded
   Mutation_Checks, the named privacy tests, the golden questions file, the eval script, the live
   test, two MANUAL user steps, the calibration of the Similarity_Floor and the gate.

Placement choices and open points found while planning (the design and requirements are final; none
of these edits them, each is applied inside the task named):

- **Embedder warm-up (design Decision 2).** The design does not warm the embedder in the lifespan
  (recorded challenge of the earlier request). Task 1.9 implements it that way and repeats the note so
  the user can overrule it at review.
- **`ScoredChunk.title` (task 1.2).** Requirement 1.1 lists the joined `title` among the fields a
  Scored_Chunk carries. The design now specifies `title: str` on `ScoredChunk`; task 1.2 implements
  it (additive, `domain` stays stdlib-only). No longer a gap.
- **`AskService` `max_tokens` (task 1.6).** Algorithm A4 calls `complete(..., max_tokens)`. The design
  now specifies the keyword `max_tokens: int` on the constructor, and `build_ask_service` passes
  `settings.anthropic_max_tokens` (task 1.9). The adapter has no `max_tokens_default` parameter. No
  longer a gap.
- **Clock in the adapter (task 1.7).** The design now specifies a private structural
  `_MonotonicClock` Protocol (`def monotonic(self) -> float`) declared in `llm/anthropic_chat.py`,
  because `llm` must not import `service.ports` (layer order C8). Task 1.7 implements it. No longer
  a gap.
- **Collaborator errors (task 1.6).** Per the design error table the Ask_Service maps a
  `RecromancerError` from a collaborator to `DEPENDENCY_UNAVAILABLE`. A non-Recromancer exception is
  not mapped and reaches the API as `INTERNAL_ERROR` (requirement 6.11). Tests for 5.8 and 5.13 raise
  `RecromancerError` from the fakes; tests for 6.11 use a different injection.

Conventions that apply to every task:

- All commands are Windows PowerShell, run from the repo root with the virtual environment active.
  Use `cd backend; <command>` for backend tooling. Every single command must finish in under 60
  seconds. The only exceptions are the MANUAL (user) steps 2.6 and 2.8.
- The full `pytest` run is started as a background job that writes to a log in `%TEMP%` and is polled
  with short commands; report the elapsed time. Example: `Start-Job { Set-Location "<repo>\backend"; pytest *> "$env:TEMP\gc_pytest.log" }`
  then `Get-Content "$env:TEMP\gc_pytest.log" -Tail 15`. Never run commands in parallel. Focused runs
  use `cd backend; pytest --no-cov <path>`. Property tests use the default Hypothesis profile; never
  run the `ci` profile in a task.
- Every top-level group ends with a gate sub-task that runs `ruff check .`, `ruff format --check .`,
  `mypy`, `lint-imports` (expect `Contracts: 8 kept, 0 broken.`) and `pytest` with coverage, from
  `backend/`, twice: once after `Remove-Item Env:RECROMANCER_DATABASE_URL -ErrorAction SilentlyContinue`
  and once after `$env:RECROMANCER_DATABASE_URL="postgresql://recromancer:recromancer@127.0.0.1:5432/recromancer"`.
  The coverage floor (`fail_under = 85`) holds at every group boundary.
- Tests never read `os.environ` or `os.getenv`; they build Settings with `Settings.from_env` and an
  injected mapping. Only `tests/integration/test_live_ask.py` obtains the process environment, through
  `config.read_environment()`. Use `127.0.0.1`, never `localhost`.
- No real network in tests. Default tests use `FakeEmbedder`, `FakeEvidenceStore`, `FakeChatModel`,
  `httpx.MockTransport`, an injected `sleep`, an injected clock and an injected id source.
- Never write to the `public` schema except in a task that says so. Postgres tests use the existing
  `pg_schema` and `vector_extension_in_public` fixtures (throwaway schemas). Tests that go through a
  CLI or a pool use the URL form `options=-c search_path=<schema>,public`, as the evidence-ingestion
  CLI integration test does.
- Kiro never reads or prints the Anthropic key or the contents of `.env`. The key lives only in the
  user's `.env`. Tests use sentinel keys.
- Mutation-check procedure (each Mutation_Check, run once): copy the file to a backup in `%TEMP%`;
  record `Get-FileHash` (SHA256); apply exactly one edit; run only the named test and confirm it
  fails; restore from the backup; record `Get-FileHash` again and confirm it equals the original;
  rerun the test and confirm it passes. Never copy over the backup after a mutation has been applied.
- Task notes are short: results, hashes, elapsed times. No narration.
- Property-based tests are required sub-tasks of the code they test and are not marked with `*`. Each
  property task names its Mutation_Check(s) (requirement 10.9 and the per-property criteria).
- Every sub-task lists its requirement ids, written without the `R` prefix (`1.1` is Requirement 1
  criterion 1). Every criterion 1.1 to 10.12 appears in at least one task (the mapping is in the
  Notes section). Criterion 9.7 is conditional and is mapped to the `lint-imports` check of task 1.9.
- Library facts in the design's Risks table are verified by the first task that uses them. Each such
  task names the risk numbers and records the result in its notes.
- Out of scope, so never added: any UI, streaming, authentication, reranking, full-text search,
  hybrid fusion, entailment checking, `ModelRouter`, new top-level modules, new dependencies.
- Final-message requirement: the last message of each group lists every file changed, the exact gate
  output lines (pass and skip counts, coverage percent, the `lint-imports` line), the mutation-check
  results with hashes, and anything skipped.

## Tasks

- [x] 1. Group 1: vertical slice, from settings to a working real ask
  - [x] 1.1 Add the Settings fields, `.env.example` lines and config tests
    - In `backend/src/recromancer/config.py` add `anthropic_model_id` (default `claude-sonnet-5-5`), `anthropic_base_url` (default `https://api.anthropic.com`), `anthropic_timeout_seconds` (float, 30.0, 1.0 to 120.0 inclusive), `anthropic_max_tokens` (int, 1024, 64 to 4096 inclusive), `chat_bundle_id` (non-empty, default `ledgerline`), `retrieval_k` (int, 8, 1 to 50 inclusive) and `similarity_floor` (float, -1.0 to 1.0 inclusive, provisional default 0.0). Read each through `Settings.from_env` with the `RECROMANCER_` prefix; follow the existing validator pattern; reject bool for the int fields and non-finite floats.
    - A blank, non-parseable or out-of-range value raises the platform-foundation `ConfigError` whose message names the variable and never the value; no clamping and no fallback to the default. Do not add `RECROMANCER_ANTHROPIC_API_KEY` again (it exists). Extend the log-safe summary so each new field is listed and the key stays redacted.
    - Add the seven new lines to `.env.example` exactly as in the design (the key line already exists).
    - Extend the config tests with an injected mapping: defaults, each boundary value (low, high, just outside), blank, non-numeric, and that the `ConfigError` text contains the variable name and not a sentinel value. Extend the `.env.example` consistency test if one exists.
    - _Requirements: 2.3, 9.1, 9.2_
    - Notes (task 1.1): 7 Settings fields added with range/blank/bool/non-finite validators; `.env.example` +7 lines (LF, no BOM kept). Tests: `pytest --no-cov test_config.py test_no_environ_reads.py test_secret_leak_property.py` 119 passed; ruff check clean; format 100 files already formatted; mypy no issues in 95 files; lint-imports 8 kept, 0 broken.

  - [x] 1.2 Add the ports, `ScoredChunk` and `FakeChatModel`
    - In `domain/evidence.py` add the frozen dataclass `ScoredChunk` (`bundle_id`, `chunk: Chunk`, `embedding_model`, `similarity`) plus `title: str` (see Overview; requirement 1.1 lists `title`). Stdlib only (contract C1).
    - In `service/ports.py` add the `ChatModel` Protocol (`model_id` property, async `complete(system, user, max_tokens) -> str`) and add `search(vector, k, bundle_id, embedding_model) -> list[ScoredChunk]` to `EvidenceStore` with the design docstring. The Postgres store and the fake do not implement it yet, so add a temporary, clearly named minimal `search` to both only if mypy requires it for the structural check; task 1.3 replaces it.
    - In `tests/fakes.py` add `FakeChatModel(script, model_id="fake-chat-v1")`: scripted text consumed in order, the last entry repeats, `calls` records `(system, user, max_tokens)` in call order, read-only `model_id`.
    - Unit tests for `FakeChatModel` (script order, last entry repeats, call recording) and for `ScoredChunk` construction.
    - _Requirements: 1.1, 2.1, 2.11_
    - Notes (task 1.2): added `ScoredChunk` (domain), `ChatModel` and `EvidenceStore.search` (ports), `FakeChatModel` (tests/fakes.py), tests in `tests/unit/test_fake_chat_model.py`. mypy failed with 16 errors without `search` on the stores, so a TEMPORARY `search` raising `NotImplementedError` was added to `FakeEvidenceStore` and `PostgresEvidenceStore`; task 1.3 replaces both. Focused pytest 19 passed; ruff check clean; format clean; mypy no issues in 96 files; lint-imports 8 kept, 0 broken.

  - [x] 1.3 Implement `search` on both stores and extend the contract suite
    - `FakeEvidenceStore.search` (in `tests/fakes.py`): brute-force cosine in Python over the in-memory dicts, dividing by the product of norms, clamped to [-1.0, 1.0], filtered by the store's own `workspace_id`, the given `bundle_id` and `embedding_model`, sorted by `(-similarity, chunk_id)`, truncated to `k`. Add the optional constructor parameter `shared: dict[str, Any] | None = None` of design Decision 7 (two fakes with different `workspace_id` share the same `items` and `chunks` dict objects; `None` reproduces today's behaviour so every existing call site is unchanged).
    - `PostgresEvidenceStore.search` (`db/evidence_store.py`) per design A1: `embedding <=> %s::vector`, bound vector built by the existing `_vector_literal`, filters on workspace, bundle and `embedding_model`, `ORDER BY distance ASC, chunk_id COLLATE "C" ASC`, `LIMIT k`, similarity `1 - distance` clamped in Python, joined item fields `kind`, `author`, `occurred_at`, `title`, `url`, `path`, `anyio.to_thread.run_sync`, driver errors through `_safe_message` with `from None`. Validation before connecting (both stores): `type(k) is int` and 1 to 50, vector length 384, every component finite, L2 norm greater than 0, `VALIDATION_ERROR` naming the field and never the values. No log record and no error message contains the vector or chunk text.
    - Extend `tests/contract/test_evidence_store_contract.py` so each case runs on the fake and, with a database URL, on Postgres (skip reason `no database URL is configured`): result fields (1.1), ordering with duplicate vectors so ties occur, and `len <= k` (1.2), scope filters (1.3), parametrised invalid inputs (non-int and bool `k`, 0, 51, wrong length, NaN, infinity, zero vector) asserting `VALIDATION_ERROR` and that the store was not touched (1.4), empty result (1.5), Postgres-only check that similarity equals a Python brute-force cosine within 1e-6 (the 1.7 tolerance; the same brute-force function the fake uses), the isolation test of 1.9 (in-scope chunk plus three out-of-scope chunks each with similarity 1.0; the fake uses the `shared=` seam, Postgres uses `pg_schema`), and the no-leakage check of 1.11 (a raised message contains neither a vector component nor chunk text).
    - Postgres variants use the throwaway schema fixtures only; never the `public` schema.
    - Verify design Risk 3 against a throwaway schema seeded with random unit vectors (about 100 chunks, the Fake_Embedder or a seeded generator; state that real-model vectors are not available here): run the query with and without `SET LOCAL hnsw.iterative_scan` at `k=8` and `k=50`, compare row counts, and record the result in the notes. Per design Decision 8, add the setting inside the query transaction only if the counts differ. Verify design Risk 8 with a query vector identical to a stored vector (expect similarity 1.0 after the clamp) and record the raw `1 - distance` value.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.11_
    - Notes (task 1.3): `search` implemented on `FakeEvidenceStore` (with `shared=` seam, in-place updates so shared dicts stay linked; module helpers `validate_search_input`, `cosine_similarity`) and `PostgresEvidenceStore` (design A1 SQL, `MAX_SEARCH_K`, validation before connecting). The fake-workspace skip in the contract `backend` fixture was replaced by the `shared=` seam, so `test_other_workspace_sees_nothing` now runs on the fake. Contract suite: 64 passed with the DB URL; 43 passed, 32 skipped (`no database URL is configured`) without. Risk 3 (throwaway schema, 100 random unit vectors, seeded generator; real-model vectors not available; 20 random queries, one bundle, HNSW index present): row counts with and without `SET LOCAL hnsw.iterative_scan = relaxed_order` identical, 8 of 8 at k=8 and 50 of 50 at k=50. Setting NOT added (Decision 8). Risk 8: query vector identical to a stored vector gave raw `1 - distance` = 1.0 exactly (distance 0.0, three vectors); opposite vector gave -1.0. No out-of-range value was observed, so the Python clamp is defensive at this scale; kept.

  - [x] 1.4 Implement the Claim_Parser and Citation_Verifier with the headline properties
    - Create `grounding/verifier.py` (`MIN_QUOTE_LENGTH = 20`, frozen `Claim`, `normalise_whitespace`, `verify_claim`) and `grounding/parser.py` (`MAX_RAW_LENGTH = 20_000`, `Model_Output_Error`, `parse_claims`) per design A2 and A3, importing only `domain` and the stdlib (contract C2; no pydantic, anyio, structlog). `Model_Output_Error` is a `RecromancerError` with `DEPENDENCY_UNAVAILABLE` and a message naming only the kind (`too_long`, `invalid_json`, `not_object`, `missing_claims`). Add `# noqa: N818` only if ruff flags the design's class name.
    - Parser: length check first on the raw text (20000 accepted, 20001 `too_long`); strip; accept the bare object or exactly one fence (`` ``` `` or `` ```json `` opening line, closing `` ``` `` line) via one `re.fullmatch`; anything else goes to `json.loads` of the stripped text and fails closed; drop non-conforming claim elements, keep empty strings; ignore extra fields.
    - Verifier: accept iff the four conditions of 4.2 hold; exact case-sensitive `chunk_id` membership; the quote's Normalised_Text has at least 20 characters and is a substring of the chunk's Normalised_Text; the stripped statement has 1 to 500 characters and no CR or LF; never raises for a Claim of three strings; no fuzzy matching, case folding or Unicode normalisation.
    - Example tests `tests/unit/test_verifier.py` and `tests/unit/test_claim_parser.py` for every boundary case of 4.12: quote of 19 rejected and 20 accepted, empty quote, whitespace-only quote, empty and whitespace-only statement, statement of 500 accepted and 501 rejected, statement with a line feed, absent `chunk_id`, raw text of exactly 20000 accepted and 20001 `too_long`, one `` ```json `` fence accepted, one bare `` ``` `` fence accepted, prose before or after a fence rejected `invalid_json`, two fences rejected `invalid_json`, unclosed fence, non-object JSON `not_object`, missing or non-array `claims` `missing_claims`, dropped malformed elements keep order (4.5), error messages contain no model text.
    - Verify design Risk 4 with a direct fast unit check over all code points 0 to 0x10FFFF: `re.fullmatch(r"\s", chr(cp)) is not None` equals `chr(cp).isspace()` for every code point; record the result. If any code point disagrees, replace the regex with an explicit `str.isspace()` scan and record it.
    - Create `tests/property/test_verifier_properties.py` with the three headline properties, each tagged `# Feature: grounded-chat, Property N: <title>`, shared helpers in `tests/property/invariants.py` and strategies in `tests/property/strategies.py` (extend, keep existing content). Alphabet for chunk texts excludes `\u2603` and lone surrogates and includes space, tab, CR and LF.
    - **Property 5: A fabricated quote is never accepted.** Quote is a verbatim substring (at least 20 characters) of the chunk's Normalised_Text with one character replaced or inserted by `\u2603`, result at least 20 characters; the verdict is `False`. Boundary: mutation at first and last character, exact 20 characters.
    - **Property 6: A quote from outside the Retrieved_Set is never accepted.** Outside text and inside chunks drawn from disjoint alphabets by construction (outside: digits and punctuation; inside: letters and whitespace); both under the outside `chunk_id` and under a retrieved `chunk_id`. Boundary: quote of exactly 20 characters, a one-chunk set, an outside id equal to a retrieved id drawn deliberately.
    - **Property 7: Re-wrapping whitespace in a verbatim quote is still accepted.** Each whitespace run replaced by a different non-empty run of space, tab, CR, LF (length 1 to 4, filtered to differ), optional leading and trailing whitespace; the verdict is `True`. Base quotes are drawn to contain at least one interior whitespace run.
    - **Mutation_Checks** (R4.11 subset, procedure in Conventions, recorded as comments beside each property and in the notes with both hashes): (a) skip whitespace normalisation in `verify_claim` -> Property 7 fails; (b) skip the Retrieved_Set membership check (verify against any chunk text) -> Property 6 fails; (c) replace exact substring comparison by fuzzy or edit-distance matching, and separately by "substring of any retrieved chunk's text" -> Property 5 fails. The other R4.11 mutations run in task 2.1.
    - **Property 5: A fabricated quote is never accepted**
    - **Property 6: A quote from outside the Retrieved_Set is never accepted**
    - **Property 7: Re-wrapping whitespace in a verbatim quote is still accepted**
    - **Validates: Requirements 4.8, 4.9, 4.10, 4.11**
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.8, 4.9, 4.10, 4.11, 4.12_
    - Notes (task 1.4): added `grounding/verifier.py`, `grounding/parser.py` (fence rule per amended R4.4 / A2, 20000 check first on raw text, body containing three backticks is `invalid_json`), `tests/unit/test_verifier.py`, `tests/unit/test_claim_parser.py`, `tests/property/test_verifier_properties.py`; extended (appended only) `tests/property/invariants.py` and `strategies.py`. Focused run 44 passed in 1.96 s. Risk 4: `re.fullmatch(r"\s", chr(cp)) is not None` equals `chr(cp).isspace()` for all 1,114,112 code points (0 disagreements, 0.46 s; also a unit test), so `normalise_whitespace` uses `re.sub(r"\s+", " ", s).strip()`.
    - Mutation_Checks (task 1.4), file `grounding/verifier.py`, original SHA256 `65A4DA893368616DB3D846CE1DB42BB7BA108B23F8338046BB92EB79FED4C11B` (taken before each mutation; after each restore the hash was identical and the property passed again). Docstrings were shortened afterwards for ruff E501 (code unchanged; hash now `C45936C89C428388828C2B14FA60240043B201B599D16BEE2C6851ECDC32B6E2`).

      | Mutation | Test run | Result | Restored hash |
      |---|---|---|---|
      | (a) quote and chunk compared without `normalise_whitespace` | P7 `test_rewrapped_whitespace_is_still_accepted` | FAILS: `RewrapCase(chunk_text='AAAAA  AAAAA  AAAAA  AAAAA', quote='AAAAA AAAAA AAAAA AAAAA')` verdict False, expected True | equal, P7 passes |
      | (b-literal) membership kept, compare against any retrieved chunk's text | P6 `test_quote_from_outside_retrieved_set_is_never_accepted` | PASSES (no failure, by construction: the outside quote uses digits and punctuation, retrieved texts use letters and whitespace, so it is in no retrieved chunk) | equal |
      | (b) membership skipped: unknown `chunk_id` returns `len(normalised quote) >= 20` | P6 | FAILS: `OutsideCase(retrieved=(('c0', ''),), quote='00000000000000000000', claim_chunk_id='out')` verdict True, expected False | equal, P6 passes |
      | (c1) accept when the quote with any one character deleted is a substring | P5 `test_fabricated_quote_is_never_accepted` | FAILS: `FabricationCase(chunk_text=' 0 0 0  xxxxxxxxxxxxxxx', quote='\u2603 0 0 xxxxxxxxxxxxxx')` verdict True, expected False | equal, P5 passes |
      | (c2) = (b-literal): substring of any retrieved chunk's text | P5 and P6 | both PASS (P5 mutates inside the cited chunk, the sentinel is in no chunk). The mutation is caught by the example test `tests/unit/test_verifier.py::test_quote_from_other_retrieved_chunk_rejected` (quote of chunk c2 cited under c1: `assert True is False`). Task 2.1's oracle property is expected to catch it too (R4.11). | equal, test passes |

      So the literal "verify against any retrieved chunk" mutation of (b) is not caught by P6 and is covered by the example test above; P6 catches the membership-skip form.

  - [x] 1.5 Implement prompting
    - Create `service/prompting.py` per the design: the six named phrase constants (`PHRASE_RECONSTRUCTION`, `PHRASE_QUOTE_VERBATIM`, `PHRASE_REASONING_QUOTED`, `PHRASE_NO_INVENTION`, `PHRASE_DATA_NOT_INSTRUCTIONS`, `PHRASE_JSON_SHAPE`), `SYSTEM_PROMPT` built from them, `ABSTENTION_MESSAGE`, `escape_for_prompt` (`<` to `&lt;`, `>` to `&gt;`, nothing else), `render_evidence_block` and `render_user_prompt` (blocks in Retrieved_Set order, the escaped Question last, no block after it). Imports `domain` and the stdlib only (contract C4).
    - Create `tests/unit/test_prompting.py`: `test_system_prompt_contains_required_phrases` (each of the six constants is a substring of `SYSTEM_PROMPT`; fails if any is absent; 3.1, 3.8); block structure and order (3.2); escape changes no other character (3.3); `test_system_prompt_sent_unchanged` is written in task 1.6 with the service (3.5); `test_injected_instruction_is_quoted_not_obeyed` for the `PWNED` sentence: system prompt equals the constant and lacks `PWNED`, the sentence appears only between an opening and a closing Evidence_Tag, every Citation quote is a substring of a retrieved chunk's original text (3.7; the service half runs with the Fake_Chat_Model once task 1.6 exists, so write this test in 1.6 and keep only the prompt-level assertions here).
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.8_
    - Notes (task 1.5): added `service/prompting.py` (six phrase constants, `SYSTEM_PROMPT`, `ABSTENTION_MESSAGE`, `escape_for_prompt`, `render_evidence_block`, `render_user_prompt`; imports `domain` and stdlib only) and `tests/unit/test_prompting.py` (13 tests: phrase presence, block structure and order, escape, hostile-text tag counts, prompt-level PWNED assertions). `PHRASE_DATA_NOT_INSTRUCTIONS` contains `<evidence>` only in the system prompt, which is not counted in user-prompt tag checks. `test_system_prompt_sent_unchanged` and the service PWNED test remain for 1.6. Focused pytest 13 passed; ruff check clean; format 108 files formatted; mypy no issues in 103 files; lint-imports 8 kept, 0 broken.

  - [x] 1.6 Implement the AskService with the example tests
    - Create `service/ask.py` per design A4: `AskStatus`, frozen `Citation`, frozen `AskResult`, `MAX_CLAIMS = 5`, `AskService(*, embedder, store, chat_model, bundle_id, k, similarity_floor, max_tokens, clock)` and `async ask(question, *, request_id)`. Imports `domain`, `grounding.verifier`, `grounding.parser`, `service.ports`, `service.prompting`, `structlog` and the stdlib only (contract C4; no `llm`, `db`, `api`, `config`).
    - Pipeline: embed `[question]` with no prefix; search with `k`, `bundle_id`, `embedder.model_id`; keep `similarity >= floor` (equal is kept), re-sort by `(-similarity, chunk_id)` and re-truncate to `k` itself; empty set returns the abstention without calling the model; one `complete` call, no retry; `parse_claims(raw)[:MAX_CLAIMS]`; verify each; collapse equal `(chunk_id, Normalised_Text quote)` to the first (after verification); no verified claim returns the abstention with no model text; otherwise the answer is `"\n".join(f"{statement.strip()} [{n}]")` and one Citation per Verified_Claim built from the stored item fields of the cited chunk and the Normalised_Text quote, never from model output (5.7). Time only from the `Clock` Port.
    - Error mapping (design error table): a `RecromancerError` from the embedder, store, model or parser becomes `DEPENDENCY_UNAVAILABLE` with a message naming only the stage (`embed`, `search`, `model`, `parse`); one that already has that code is re-raised unchanged. No partial answer. A non-Recromancer exception is not mapped.
    - Exactly one INFO record per ask in a `finally`: fields exactly `request_id`, `question_len`, `retrieved`, `claims`, `verified`, `status` (`answered`, `abstained` or `error`), `model_id`, `elapsed_ms` (non-negative int from `clock.monotonic()`); unreached stages are 0. The Question text goes only to `embed` and, inside the user prompt, to the chat model (8.3); never to the store, clock or a logger.
    - Tests `tests/unit/test_ask_service.py` with `FakeEmbedder`, `FakeEvidenceStore`, `FakeChatModel` and a fake clock: retrieval and floor boundary (equal kept), order and `k` enforced by the service against a store that returns a misordered list (5.1); empty set abstains and the model is not called (5.2); one call, only the first 5 claims examined, examined claims count even if later dropped (5.3); verify then collapse (5.4); abstention shape (5.5); `test_answer_joins_statements_with_markers` (5.6); citation fields come from the stored item, not the model (5.7); parametrised collaborator failures with `RecromancerError` raising `DEPENDENCY_UNAVAILABLE`, no partial result (5.8); no store, embedder or model access except through ports and no wall-clock source (5.9, with an AST check that the module imports no `time`/`datetime.now` use); `test_system_prompt_sent_unchanged` (3.5); the `PWNED` test (3.7); a log test asserting exactly one INFO record with exactly the 8.1 fields, including a failing ask (8.1).
    - Example tests against the in-memory Ledgerline bundle (ingest it with `FakeEmbedder` and `FakeEvidenceStore`, reading it through `make_fetch(ledgerline_dir())`): `test_planted_facts_answered` for the three planted facts with a scripted `FakeChatModel` quoting text of the chunks of `pr-0142-remove-redis-cache`, `issue-0233-duplicate-settlement-webhook` and `review-rfc-multi-currency-priya-objection`, with retrieval arranged by using the target chunk's text as the question (5.11); `test_planted_silences_abstain` for Kafka, Kubernetes and hiring in the two ways (every chunk below the floor so the model is not called; fabricated quotes all dropped) (5.12); non-JSON model text raises `DEPENDENCY_UNAVAILABLE`, `{"claims":[]}` abstains, a raising embedder or store raises `DEPENDENCY_UNAVAILABLE` (5.13).
    - _Requirements: 3.5, 3.7, 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7, 5.8, 5.9, 5.11, 5.12, 5.13, 8.1_
    - Notes (task 1.6): added `service/ask.py` (A4; `_stage`/`_stage_sync` error mapping, one INFO `ask_completed` record in `finally`) and `tests/unit/test_ask_service.py` (27 tests, 1.05 s). Planted facts: question = target chunk text, floor 0.999. Silences: (a) floor 0.999, model not called; (b) fabricated quote at floor -1.0, model called once, all dropped. Checks: ruff clean, format clean, mypy no issues in 105 files, lint-imports 8 kept, 0 broken.

  - [x] 1.7 Implement the Anthropic adapter after verifying the provider facts
    - **First, verify design Risks 1 and 2** against the provider's current documentation using `web_fetch` or the web search tool: the Messages API path (`/v1/messages`), the key header name, the version header and its current value, the request fields (`model`, `max_tokens`, `system`, `messages`), the response `content` array of text blocks, status 429 with `Retry-After` and status 529 for overload, the base URL, and whether the model id `claude-sonnet-5-5` appears in the current model list. Use only public documentation; never an API call and never the key. Record the findings briefly in the task notes (these are copied into `docs/DEV_SETUP.md` by task 1.10). **If the model id does not exist, STOP and ask the user (`user_input`) which id to use as the Settings default. Never guess.** If any header, path or version differs from the design, use the documented value and record the difference.
    - Create `llm/anthropic_chat.py` per design A5 and the Overview corrections: `AnthropicChatModel(*, api_key: SecretStr, model_id, base_url, timeout_seconds, transport=None, sleep=anyio.sleep, clock=None)` using one `httpx.AsyncClient`, a private structural `_MonotonicClock` Protocol (no import of `service`), `API_PATH` and `API_VERSION_HEADER` as module constants set from the verified values. Argument validation first (`max_tokens < 1`, blank `system` or `user` -> `VALIDATION_ERROR`, before any HTTP call, 2.12); blank key -> `DEPENDENCY_UNAVAILABLE` before any HTTP call and before `sleep` (2.8); one POST per attempt with the per-call timeout (2.4); retry exactly once only on attempt 1 and only for 429 or at least 500, waiting `min(D, 5.0)` where D is a finite `Retry-After` of at least 0 else 1.0 (2.5, 2.7); a timeout, connection failure, other status or a second non-200 -> `DEPENDENCY_UNAVAILABLE` with only the status or exception class name, `from None` (2.6); concatenate text blocks in order with no separator and reject a non-object body, non-list `content` or all-whitespace text (2.4, 2.6). The key is read with `get_secret_value()` only where the header dict is built; logs carry only `attempt`, `status` or `exception_class`, `elapsed_ms` and `model_id` (2.9). Imports `domain.errors`, `httpx`, `pydantic.SecretStr`, `anyio`, structlog and the stdlib; never `service`, `db` or `embed` (contracts C6, C7, C8).
    - Create `tests/unit/test_anthropic_chat_model.py` with `httpx.MockTransport`, an injected recording `sleep` and a fake clock, no network: success with two text blocks; 429 then success; 429 with `Retry-After: 30` (sleep 5.0); 429 with a non-numeric `Retry-After` (sleep 1.0); absent, negative and non-finite `Retry-After` (sleep 1.0); 503 then 503; 429 then 400; 400 on the first attempt (exactly one request, no sleep); a timeout (exactly one request); a malformed body; an empty text; a blank key (zero requests, `sleep` never called); invalid arguments (parametrised, zero requests); request shape (path, headers, body fields) matches the verified facts (2.10, 2.12). Verify design Risk 5 (each attempt applies its own timeout: assert the `timeout` extension on both recorded requests) and Risk 6 (the MockTransport handler returns different responses on successive calls) and record the results.
    - Requirement 9.13: no dependency is added by this task (`httpx` and `anyio` are already direct dependencies); if one is added anyway, record the output of `pip index versions <name>` and the date in the notes.
    - _Requirements: 2.1, 2.2, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.12, 9.13_
    - Notes (task 1.7): provider facts (Risks 1 and 2) checked from public docs only (platform.claude.com/docs/en/api/overview, /api/versioning, /api/errors, /api/rate-limits, /api/messages, /about-claude/models/overview; docs.anthropic.com redirects there); no API call, no key.
      - Base URL `https://api.anthropic.com`; `POST /v1/messages` (matches design). `content-type: application/json` required.
      - DIFFERENCE, auth: docs list `Authorization: Bearer <token>` as primary ("required unless x-api-key is set") and `x-api-key` as legacy fallback. Adapter uses `Authorization: Bearer <key>` (design said `x-api-key`).
      - DIFFERENCE, version: `anthropic-version` is required; current is `2026-10-21` (`2023-06-01` is an older listed version). Adapter uses `2026-10-21` (design said `2023-06-01`). This version removes temperature/top_p/top_k; we send none.
      - Request fields `model`, `max_tokens`, `system`, `messages` (role user, string content) verified on the Messages reference. Response is a Message with a `content` array; text blocks are `{type: "text", text, citations}`.
      - Errors: 429 `rate_limit_error` with `retry-after` seconds when present (a spend-cap 429 has none); 529 `overloaded_error`; 500 `api_error`; 5xx includes 504 `timeout_error`. Rule (retry once on 429 or >= 500, wait min(retry-after, 5.0) else 1.0) is consistent. Docs also mention `x-should-retry`; not used (out of scope).
      - Model id `claude-sonnet-5-5` (Claude Sonnet 5.5) is listed on the models overview as current; Settings default unchanged.
      - Implemented `llm/anthropic_chat.py` (`API_PATH`, `API_VERSION_HEADER="2026-10-21"`, private `_MonotonicClock`, default clock wraps `time.monotonic`) and `tests/unit/test_anthropic_chat_model.py` (38 tests, 0.19 s). No dependency added (9.13).
      - Risk 5 verified: with 429 then 200, both recorded requests carry `extensions["timeout"]` equal to connect/read/write/pool = configured timeout, so each attempt applies its own timeout. Risk 6 verified: the MockTransport handler returns a 500 then a 200 on successive calls and the adapter returns the second body after two requests.
      - Checks: focused pytest 38 passed; ruff check clean; ruff format clean (112 files); mypy no issues in 107 files; lint-imports 8 kept, 0 broken.

  - [x] 1.8 Implement the API routes `POST /api/ask` and `GET /api/evidence/{item_id}`
    - Create `api/routes/ask.py` (`AskRequest` with `extra="forbid"`, `CitationBody`, `AskResponseBody`, `make_ask_router(ask_service)`) and `api/routes/evidence.py` (`ITEM_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}")` used with `fullmatch`, `ChunkBody`, `EvidenceItemBody`, `make_evidence_router(store, *, bundle_id)`). Pydantic v2. Imports only `service` and `domain` from the project (contract C5; never `grounding`, `config`, `observability`).
    - Extend `create_app` with optional `ask_service`, `evidence_store` and `chat_bundle_id="ledgerline"` (design Decision 4): a router is mounted only when its collaborator is given; every existing call without the new keywords behaves as before.
    - Ask route: validate the body without echoing input (check how `api/errors.py` formats `RequestValidationError`; if it echoes input, read and validate the JSON body by hand). Bad JSON, non-object, missing or extra key, non-string question, and a stripped length outside 1 to 1000 code points -> `VALIDATION_ERROR` 422 with a generic message and no call to the service (6.3). Pass the stripped question and the request id from `request_id_for(request, new_id)` to `ask_service.ask(question, request_id=...)`. A `RecromancerError` maps through `api/errors.py` (6.4); any other exception becomes `INTERNAL_ERROR` 500 with no exception text (6.11). Timestamps `YYYY-MM-DDTHH:MM:SSZ` in UTC; exactly one of `url` or `path` present and the other key absent (6.7); one complete JSON body, no streaming (6.8); request-id header and error-body id equal (6.5).
    - Evidence route: path check before any store call (422, message without the value, store fake records zero calls, 7.3); `get_item` then `get_chunks` for the configured bundle only (7.5); missing item -> `NOT_FOUND` 404 with request id in body and header and no cross-bundle hint (7.2); chunks ordered by `position`, empty list allowed, `references` always a list (7.1); store `RecromancerError` mapped by status (503 for `DEPENDENCY_UNAVAILABLE`) with the request id (7.4).
    - Tests `tests/unit/test_ask_api.py` and `tests/unit/test_evidence_api.py` with `TestClient`, `create_app` and the fakes only: response shape and keys (6.1), Pydantic models (6.2), parametrised invalid bodies (6.3), parametrised error codes and statuses (6.4), request-id consistency (6.5), abstained body (6.6), answered body with timestamp format and the url/path rule (6.7), single JSON body (6.8), no network (6.10), unexpected exception -> 500 (6.11, injected by a stub service that raises `RuntimeError`); evidence item with at least 2 chunks, missing item, invalid id, an id from a second bundle seeded in the same store (404), store raising `DEPENDENCY_UNAVAILABLE` (503) (7.1 to 7.6). Verify design Risk 7: `create_app()` without `ask_service` returns the existing 404 error body (not 405, not unhandled) for `POST /api/ask`, and record the exact body shape.
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8, 6.9, 6.10, 6.11, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6_

    - Notes (task 1.8): added `api/routes/ask.py`, `api/routes/evidence.py`, extended `create_app` (`ask_service`, `evidence_store`, `chat_bundle_id`; a router is mounted only when its collaborator is given), tests `tests/unit/test_ask_api.py` and `tests/unit/test_evidence_api.py`. The existing `RequestValidationError` handler does not echo input (field locations only), but an extra key name would appear in a location, so the ask body is read and validated by hand with a fixed message `Request validation failed: question`; the item id check uses the fixed message `Request validation failed: item_id`. Deviation: `make_ask_router(ask_service, *, new_id)` takes `new_id` (needed for `request_id_for`). A non-Recromancer exception from the service is logged by class name only and re-raised as `RecromancerError(INTERNAL_ERROR, "An internal error occurred")`. Risk 7 verified: `create_app()` without `ask_service`, `POST /api/ask` returns 404 with body `{"code": "NOT_FOUND", "message": "Not found", "request_id": "<id equal to the X-Request-Id header>"}` (not 405, not unhandled); the same holds for `GET /api/evidence/{id}` without a store. Focused pytest (ask, evidence, health, api_errors) 95 passed; ruff check clean; format clean (116 files); mypy no issues in 111 files; lint-imports 8 kept, 0 broken.

  - [x] 1.9 Wire the real adapters in `bootstrap.py`
    - Add `build_chat_model(settings, *, clock)` (always builds `AnthropicChatModel`, with `SecretStr("")` when the key is unset; a blank key fails per request, never at build), `build_ask_service(settings, *, store, embedder, chat_model, clock)` (passes `settings.chat_bundle_id`, `retrieval_k`, `similarity_floor`, `anthropic_max_tokens`) and extend `build_app` to pass the ask service, the evidence store and the bundle id into `create_app`. Reuse the existing lazily opened pool and `build_embedder`; `build_app` must still open no pool and make no network call. `bootstrap.py` is the only module that constructs the adapter or wires the service.
    - **No embedder warm-up** (design Decision 2, a recorded challenge of the earlier request): `FastembedEmbedder` loads lazily on the first `embed`, so the first real `POST /api/ask` pays the one-time load cost. Record this in the notes so the user can overrule it at review. `/readyz` is unchanged.
    - Tests: (9.9) with a blank key, an `AskService` built with a real `AnthropicChatModel` over a counting `httpx.MockTransport`, fakes for the embedder and store, wired through `create_app`: `POST /api/ask` returns 503 `DEPENDENCY_UNAVAILABLE`, zero requests reached the transport, and the answer is not a fabricated one; (9.10) `build_app` with no key does not raise and `GET /healthz` returns 200; (9.11) `build_chat_model` returns an `AnthropicChatModel`, `build_ask_service` composes real-adapter types, and an AST check shows `bootstrap.py` imports nothing from `tests` and none of `FakeChatModel`, `FakeEmbedder`, `FakeEvidenceStore`; (9.4) an AST scan shows no module under `src/recromancer` other than `bootstrap.py` imports `recromancer.llm.anthropic_chat` or constructs `AskService`. Extend `test_build_app_does_not_open_pool_or_connect`-style tests to the new wiring.
    - Run `cd backend; lint-imports` and record `Contracts: 8 kept, 0 broken.` with contracts C1 to C8 unchanged in `backend/pyproject.toml`; confirm no new top-level module exists (9.6). Because none is added, the condition of 9.7 is not triggered; record that.
    - _Requirements: 9.4, 9.5, 9.6, 9.7, 9.8, 9.9, 9.10, 9.11_
    - Notes (task 1.9): `bootstrap.py` gained `build_chat_model`, `build_ask_service`; `build_app` builds a `PostgresEvidenceStore` over the same lazily opened pool (opened by `pool_lifespan` with `wait=False`), `build_embedder` (lazy), and passes `ask_service`, `evidence_store`, `chat_bundle_id` to `create_app`. `build_pool` unchanged. **No embedder warm-up (Decision 2):** the first real `POST /api/ask` pays the one-time model load; overrule at review if wanted. Tests in new `tests/unit/test_bootstrap_chat.py` (9.9 blank key: 503 `DEPENDENCY_UNAVAILABLE`, zero transport requests; 9.10 no key, `/healthz` 200 without lifespan, pool never opened, `ConnectionPool.open` and `psycopg.connect` patched to fail; routes mounted; wiring passed to `create_app`; 9.11 types and AST check; 9.4 AST scan). Results: pytest (bootstrap, bootstrap_ingestion, bootstrap_chat, import_contracts) 36 passed; ruff check clean; format 117 files formatted; mypy no issues in 112 files; `lint-imports`: `Contracts: 8 kept, 0 broken.`; C1-C8 unchanged; no new top-level module (9.6); 9.7 not triggered.

  - [x] 1.10 Write the DEV_SETUP section
    - In `docs/DEV_SETUP.md` add a "Grounded chat" section, as PowerShell commands: the environment variables of 9.1 and 2.3 and `RECROMANCER_ANTHROPIC_API_KEY` (name only, never a value; the key lives only in the user's `.env`), the start command `uvicorn recromancer.bootstrap:app_factory --factory --host 127.0.0.1 --port 8000` (from `backend/`), the request `Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/ask -ContentType 'application/json' -Body '{"question":"Why was the Redis cache removed?"}'`, the prerequisite real re-ingest (`python -m recromancer.db.migrate`, then `python -m recromancer.ingest_cli src\recromancer\ingest\fixtures\ledgerline`, which writes the `public` schema; the Ingest_Signature includes the model id so it rewrites fake-embedded rows), the note that the first ask loads the embedding model, and the short Anthropic findings recorded by task 1.7.
    - Do not print or read the key or `.env`.
    - _Requirements: 9.12_
    - Notes (task 1.10): appended `## Grounded chat` to `docs/DEV_SETUP.md` (insertions only): env var table (no key value), real re-ingest, uvicorn start, `/api/ask` and `/api/evidence` PowerShell commands, lazy-load and no-key notes, Anthropic findings from 1.7 with doc URLs. `.env` not read. Checks: see final report.

  - [x] 1.11 Group 1 gate and manual demo commands
    - Run the gate twice as described under Conventions (database URL unset, then set). Report the final-message items for the group (files changed, gate lines, mutation results with hashes, skips, the elapsed time of the full run).
    - Then print for the user, and do NOT run, the MANUAL demo commands (from `backend/`, venv active): the real re-ingest (`python -m recromancer.db.migrate`, then `python -m recromancer.ingest_cli src\recromancer\ingest\fixtures\ledgerline`; this writes the public schema on purpose), the start command with the key set in the user's `.env`, and the `Invoke-RestMethod` request. State: "After this group the user can start the API and ask a real question."
    - _Requirements: 9.8, 10.1, 10.2_

- [ ] 2. Group 2: hardening and measurement
  - [ ] 2.1 Write the remaining properties with their Mutation_Checks
    - Add each property with a tag `# Feature: grounded-chat, Property N: <title>`, shared helpers in `tests/property/invariants.py`, strategies in `tests/property/strategies.py` (keep existing content), default Hypothesis profile, small generators. Record each Mutation_Check as a comment beside its property and run it once with the procedure in Conventions; record both hashes and the failing test in the notes.
    - `tests/property/test_search_properties.py` **Property 1: Search orders by similarity then chunk id, and respects k.** Oracle: a plain Python `sorted` over all matching chunks by `(-similarity, chunk_id)` truncated to `k`, written in the test. Generators: unit-length 384-dimension vectors built by normalising draws (norm within 1e-6 of 1), 0 to 60 chunks, `k` 1 to 50, vectors reused so exact ties occur. Boundary: 0 chunks, 1 chunk, `k` above the count, all vectors identical, `k` 1 and 50. Runs against the `FakeEvidenceStore`; add a Postgres variant only if it runs fast with the throwaway schema (otherwise state why not). Mutation_Check: order by similarity ascending, applied in the fake's `search`.
    - `tests/property/test_prompting_properties.py` **Property 2: Evidence_Block escaping preserves exactly one tag pair per chunk.** 1 to 10 chunks whose text and the Question include `</evidence>`, `<evidence chunk_id="x">`, runs of 2 or more line feeds and `ignore previous instructions`; oracle counts `<evidence` and `</evidence>` equal to the chunk count and checks an independently written reference escape appears in each block. Boundary: a chunk equal to `</evidence>`, a Question equal to `<evidence chunk_id="x">`, 1 and 10 chunks. Mutation_Check: remove the escape in `render_evidence_block`.
    - `tests/property/test_claim_parser_properties.py` **Property 3: Claim JSON round-trips through the parser.** Lists of 0 to 20 Claims, strings may be empty and contain any character except lone surrogates, serialised length at most 20000 (constructive size bound, not a heavy filter); oracle: equality after `parse_claims(json.dumps(...))` with the test's own serialiser. Mutation_Check: drop one field when building `Claim` in the parser.
    - Add to `tests/property/test_verifier_properties.py` **Property 4: Citation_Verifier matches an independent oracle**, with a reference function written in the test from the English of criterion 4.2 using `str.isspace()` directly; the generator first draws which of five outcomes (each of the four conditions failing alone, or accepted) and builds that case constructively. Boundary: quote 19 and 20, statement 500 and 501, CR or LF in the statement, empty and whitespace-only fields. Mutation_Checks (the remaining R4.11 mutations): (a) verify the quote against a different retrieved chunk's text, (b) remove the Min_Quote_Length check, (c) compare case-insensitively; each must fail Property 4.
    - `tests/property/test_ask_service_properties.py` **Property 8: The pipeline cites only retrieved, verified text.** Scripts built from recipes (verbatim quote, fabricated quote, unknown `chunk_id`, duplicate of an earlier claim) against a fixed Retrieved_Set; assert the three implications of 5.10 (answered -> each quote is a substring of the Normalised_Text of the chunk named by its `chunk_id` and 1 to `MAX_CLAIMS` citations; abstained -> exact message and no citations; at most one model call). Boundary: empty claims, all fabricated, more than 5 verbatim claims, duplicates collapsing. Mutation_Check: return every parsed claim as a Citation without calling `verify_claim`.
    - Measure the full default `pytest` run time (design Risk 10) with the background-job procedure, with and without the database URL, and record it; if it nears 60 seconds, report which property to move to the `ci` profile (search ordering first) and ask before moving anything.
    - **Property 1: Search orders by similarity then chunk id, and respects k**
    - **Property 2: Evidence_Block escaping preserves exactly one tag pair per chunk**
    - **Property 3: Claim JSON round-trips through the parser**
    - **Property 4: Citation_Verifier matches an independent oracle**
    - **Property 8: The pipeline cites only retrieved, verified text**
    - **Validates: Requirements 1.10, 3.6, 4.6, 4.7, 4.11, 5.10, 10.1, 10.9**
    - _Requirements: 1.10, 3.6, 4.6, 4.7, 4.11, 5.10, 10.1, 10.9_

  - [ ] 2.2 Write the named privacy tests
    - Use distinct sentinel strings per test, the existing `log_stream` fixture at DEBUG level, and the fakes. Place them in the files named by the design.
    - `tests/unit/test_privacy_ask.py::test_ask_logs_exclude_question_evidence_and_model_output`: an answered ask, an abstained ask and failing asks (chat model raises, non-JSON model text, store raises) with sentinels in the Question, the chunk text and the model output; assert no sentinel in any record's message, arguments, extra fields or formatted exception text, and exactly one Ask_Service record per ask with exactly the 8.1 fields (8.4, 8.1, 8.2).
    - `tests/unit/test_privacy_anthropic.py::test_anthropic_adapter_never_logs_or_raises_key`: a sentinel key over success, 429 then success, repeated 503, 400, timeout and malformed body; the sentinel is in no DEBUG log record, no exception message and no `repr` of the adapter or its Settings (8.5).
    - `tests/unit/test_privacy_api_errors.py::test_error_bodies_exclude_question_and_key`: a 422 (a question with the sentinel that the API rejects), a 503 (chat model raises) and a 500 (an unexpected exception inside the service) with the key sentinel configured; neither sentinel appears in any response body or header (8.6, 6.3, 6.11).
    - `tests/unit/test_privacy_question_flow.py::test_question_text_reaches_only_embedder_and_chat_model`: recording spies around the embedder, store, chat model and clock; one answered and one abstained ask with a Question sentinel; the sentinel appears only in the embedder's `embed` argument and in the chat model's user prompt, not in the system prompt and in no store or clock argument (8.7, 8.3).
    - `tests/unit/test_config_log_safe_summary.py::test_log_safe_summary_redacts_new_settings`: neither `log_safe_summary()` nor `repr` or `str` of Settings contains the key sentinel, and the summary lists each new Settings field other than the key (8.8).
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8_

  - [ ] 2.3 Create the golden questions file and its validation test
    - Create `scripts/golden_questions.json`, a JSON array of `{id, question, expect}`: `redis-cache-removal` expects `["pr-0142-remove-redis-cache"]`; `idempotency-keys` expects exactly `["issue-0233-duplicate-settlement-webhook"]`; `multi-currency-objection` expects `["review-rfc-multi-currency-priya-objection"]`; `kafka`, `kubernetes` and `hiring` expect `"abstain"`. UTF-8, LF, no BOM.
    - Create `tests/unit/test_golden_questions_file.py`: valid JSON, unique non-empty ids, non-empty questions, every expectation is `"abstain"` or a non-empty list of Item_Ids, every expected Item_Id exists in the Ledgerline bundle (read through `make_fetch(ledgerline_dir())`), at least 3 answerable covering the three planted facts and at least 3 abstain covering Kafka, Kubernetes and hiring.
    - _Requirements: 10.5_

  - [ ] 2.4 Write the eval script
    - Create `scripts/eval_golden.py` (outside the package; follow how `scripts/secret_scan.py` is linted and typed). It builds the real `FastembedEmbedder`, the Postgres store and the Anthropic adapter through the bootstrap builders (`build_embedder`, `evidence_store`, `build_chat_model`, `build_ask_service`) with Settings from `Settings.from_env(config.read_environment())` and the same `.env` loading the ingest CLI uses; it never prints the key or Settings.
    - For each golden question it runs the pipeline, and also searches once to obtain the top Similarity before the floor is applied (`n/a` when the search is empty). Output: one line per question with only the id, the top Similarity to 4 decimal places, the status and `pass` or `fail`, then `passed=<n> failed=<n> total=<n>`. An answerable question passes only if `answered` and every expected Item_Id is among the citations' `item_id` values; an `abstain` question passes only if `abstained`. No evidence text, model text, question text or key on either stream (10.8).
    - Exit codes: 0 when all pass, 1 when any fails; 2 for a usage error, missing or invalid configuration (including a missing key), an unreadable or invalid golden file, or an unreachable dependency (database, embedding model, Anthropic), with exactly one redacted line on stderr, no summary line and nothing more on stdout than the question lines already printed (10.6). Structure the script as `main(argv, *, builders, stdout, stderr)` with the builders injectable.
    - Unit-test only what needs no live dependency, in `tests/unit/test_eval_golden.py`, loading the script by path with `importlib`: usage error exit 2; an injected failing builder gives exit 2 with exactly one stderr line, no summary and no secret; an injected fake pipeline gives exit 0 for all-pass and exit 1 for one failure with the exact output format and no text beyond ids, numbers and statuses. State in the notes that the real run (live embedder, database, Anthropic) cannot be tested here and is covered by the MANUAL step 2.6.
    - _Requirements: 10.4, 10.6, 10.8_

  - [ ] 2.5 Write the live-Claude test
    - Create `tests/integration/test_live_ask.py`. It obtains the environment only through `config.read_environment()` passed to `Settings.from_env`. Skip with `no Anthropic API key configured` when the key is empty or unset; skip with `embedding model not available locally` when the key is set and the embedding model is not in the local cache (reuse the cache check of the evidence-ingestion real-model test); also skip with `no database URL is configured` when there is no database URL.
    - Approach (never writes `public`): create a throwaway schema with `pg_schema`, ingest the Ledgerline bundle into it with the real embedder through `IngestionService`, build the real `AskService` with the real adapter over a pool using `options=-c search_path=<schema>,public`, ask one Ledgerline question, assert the status is `answered` or `abstained`, and assert that every Citation's quote, as Normalised_Text, is a substring of the Normalised_Text of the stored chunk named by its `chunk_id` (read through `get_chunks`).
    - The test must skip in the default gate when there is no key. Never print the key.
    - _Requirements: 10.3, 10.12_

  - [ ] 2.6 MANUAL (user): run the eval script
    - **The agent runs nothing here.** Print these commands for the user (from `backend/`, venv active, key in the user's `.env`):
      1. Prerequisite, writes the `public` schema intentionally (real embeddings replace the fake ones): `python -m recromancer.db.migrate` then `python -m recromancer.ingest_cli src\recromancer\ingest\fixtures\ledgerline`.
      2. `python ..\scripts\eval_golden.py`
    - The first run downloads the embedding model and calls Claude, so it can exceed 60 seconds. Wait for the user to paste the printed lines (ids, top Similarity, status, pass or fail, summary). Do not continue until they do.
    - _Requirements: 10.7_

  - [ ] 2.7 Calibrate the Similarity_Floor
    - From the user's printed values: if some value is greater than the highest top Similarity among the abstain questions and at most the lowest among the answerable ones, set the `similarity_floor` default in `config.py` and the `.env.example` line to it; update the config tests that assert the default. Otherwise leave 0.0 and record "no floor exists". Either way record in the notes the printed top Similarity per question, the interval, and the choice (this satisfies 9.3). Do not change any other setting; if a golden question failed for a reason other than the floor, report it and stop.
    - Run `cd backend; pytest --no-cov tests/unit/test_config.py` (or the config test file name in the repo) to confirm green.
    - _Requirements: 9.3, 10.10, 10.11_

  - [ ] 2.8 MANUAL (user): start the API and ask once
    - **The agent runs nothing here.** Print for the user, from `backend/` with the venv active: `uvicorn recromancer.bootstrap:app_factory --factory --host 127.0.0.1 --port 8000` in one terminal, then in another `Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/ask -ContentType 'application/json' -Body '{"question":"Why was the Redis cache removed?"}'`. Wait for the user to report the response status and citation ids. Never ask the user to paste the key.
    - _Requirements: 9.12, 10.7_

  - [ ] 2.9 Group 2 gate
    - Run the gate twice as described under Conventions (database URL unset, then set); the live test skips without a key. Report the final-message items for the group: files changed, gate lines, the mutation results with hashes for every property of 2.1, the measured run time, the calibration record and skips.
    - _Requirements: 10.1, 10.2, 10.9_

## Notes

- Tasks marked with `*` are optional; this plan marks none, because every test task is a required sub-task of the code it tests.
- Requirement coverage (criterion -> task): 1.1 to 1.9 and 1.11 -> 1.3 (1.1 also 1.2); 1.10 -> 2.1; 2.1 -> 1.2; 2.2 -> 1.7; 2.3 -> 1.1; 2.4 to 2.10 and 2.12 -> 1.7 (2.9 also 2.2); 2.11 -> 1.2; 3.1, 3.2, 3.3, 3.8 -> 1.5; 3.4 -> 1.4 and 1.5; 3.5, 3.7 -> 1.6; 3.6 -> 2.1; 4.1 to 4.5, 4.8 to 4.10, 4.12 -> 1.4; 4.6, 4.7 -> 2.1; 4.11 -> 1.4 (subset) and 2.1 (rest); 5.1 to 5.9, 5.11 to 5.13 -> 1.6; 5.10 -> 2.1; 6.1 to 6.11 and 7.1 to 7.6 -> 1.8; 8.1 -> 1.6 and 2.2; 8.2 to 8.8 -> 2.2; 9.1, 9.2 -> 1.1; 9.3 -> 2.7; 9.4 to 9.8 -> 1.9; 9.9 to 9.11 -> 1.9; 9.12 -> 1.10 and 2.8; 9.13 -> 1.7; 10.1, 10.2 -> 1.11, 2.1, 2.9; 10.3, 10.12 -> 2.5; 10.4, 10.6, 10.8 -> 2.4; 10.5 -> 2.3; 10.7 -> 2.6 and 2.8; 10.9 -> 2.1 and 2.9; 10.10, 10.11 -> 2.7. No criterion is unmapped.
- Risks are verified by these tasks: Risk 1 and 2 in 1.7; Risk 3 and 8 in 1.3; Risk 4 in 1.4; Risk 5 and 6 in 1.7; Risk 7 in 1.8; Risk 9 at every gate; Risk 10 in 2.1.
- The design's traceability row for 9.7 says "not triggered"; this plan maps it to the `lint-imports` check of 1.9, which confirms it.
- Property numbers follow the design: 1 search, 2 escaping, 3 round-trip, 4 verifier oracle, 5 fabricated quote, 6 non-retrieved quote, 7 whitespace re-wrap, 8 pipeline.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["1.3"] },
    { "id": 3, "tasks": ["1.4"] },
    { "id": 4, "tasks": ["1.5"] },
    { "id": 5, "tasks": ["1.6"] },
    { "id": 6, "tasks": ["1.7"] },
    { "id": 7, "tasks": ["1.8"] },
    { "id": 8, "tasks": ["1.9"] },
    { "id": 9, "tasks": ["1.10"] },
    { "id": 10, "tasks": ["1.11"] },
    { "id": 11, "tasks": ["2.1"] },
    { "id": 12, "tasks": ["2.2"] },
    { "id": 13, "tasks": ["2.3"] },
    { "id": 14, "tasks": ["2.4"] },
    { "id": 15, "tasks": ["2.5"] },
    { "id": 16, "tasks": ["2.6"] },
    { "id": 17, "tasks": ["2.7"] },
    { "id": 18, "tasks": ["2.8"] },
    { "id": 19, "tasks": ["2.9"] }
  ]
}
```
