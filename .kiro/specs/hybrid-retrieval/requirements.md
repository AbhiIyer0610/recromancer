# Requirements Document

## Introduction

Hybrid Retrieval adds full-text and fuzzy (trigram) retrieval next to the existing vector search of the
grounded-chat feature, and fuses the three ranked lists with reciprocal rank fusion (RRF). It is
selected by a setting, `retrieval_mode`, with the values `vector` and `hybrid`. The default is
`hybrid` since the eval gate of Requirement 6 passed on 2026-12-04 (`vector` stays selectable). Everything is Postgres-only: one new migration adds a generated
`tsvector` column with a GIN index and a `pg_trgm` GIN index on chunk text. No new service and no new
dependency are added.

The abstention contract of grounded-chat does not change. Under `hybrid`, the Similarity_Floor is a
query-level gate on the best vector Similarity. A lexical-only hit never rescues a query whose best
vector Similarity is below the floor. Under `vector`, today's per-chunk filter stays unchanged.

This spec builds on grounded-chat (`Evidence_Store.search`, `AskService`, `Scored_Chunk`, Similarity,
Similarity_Floor, Retrieved_Set, Golden_Question, Eval_Script) and platform-foundation (`Settings.from_env`,
`ConfigError`, import-linter contracts C1-C8). It does not restate them. All commands are written for
Windows PowerShell 5.1, run one at a time from `backend/` with the venv active.

**Scope out:** reranking, a cross-encoder, query rewriting, languages other than English for full-text
search, new services, new dependencies, any UI change, and changes to the Citation_Verifier, the
Claim_Parser, the prompts or the Chat_Model.

## Glossary

- **Retrieval_Mode**: The Settings value `retrieval_mode`, one of `vector` or `hybrid`; default `hybrid` (was `vector` until the Eval_Gate passed on 2026-12-04).
- **Vector_List**: The top N chunks by Similarity (existing cosine search), N being List_Size.
- **Fulltext_List**: The top N chunks ranked by `ts_rank` of the chunk text against `websearch_to_tsquery('english', <query text>)`, restricted to chunks that match the query.
- **Trigram_List**: The top N chunks ranked by `word_similarity(<query text>, <chunk text>)` with a score greater than or equal to the Trigram_Threshold.
- **List_Size**: The Settings value `retrieval_list_size` (N); integer, default 20, range 1 to 200 inclusive.
- **Trigram_Threshold**: The Settings value `trigram_threshold`; float, default 0.3, range 0.0 to 1.0 inclusive.
- **RRF**: Reciprocal rank fusion. The fused score of a chunk is the sum, over the lists that contain it, of `1 / (60 + rank)`, with rank one-based within that list. The constant 60 is fixed in code and is not a setting.
- **Fuser**: The pure, framework-free function that takes the three ranked lists of Chunk_Ids and returns the fused order. It depends on the standard library only.
- **Fused_Order**: Chunks ordered by fused score descending, then by Chunk_Id ascending in code-point order (in SQL, `COLLATE "C"`).
- **Hybrid_Result**: The value returned by hybrid search: the top `retrieval_k` chunks in Fused_Order, each a Scored_Chunk carrying its own vector Similarity, plus `best_vector_similarity`.
- **Best_Vector_Similarity**: The highest Similarity in the Vector_List, or `None` when the Vector_List is empty. The fused list may omit that chunk.
- **Lexical_Only_Hit**: A chunk in the Fulltext_List or Trigram_List and not in the Vector_List. Its Similarity is still computed against the query vector (SQL `1 - (embedding <=> query)` in Postgres; cosine in Python in the fake).
- **Hybrid_Gate**: The rule that, in hybrid mode, the Ask_Service abstains without calling the Chat_Model when `best_vector_similarity` is `None` or below the Similarity_Floor.
- **RRF_Oracle**: An independent reference implementation of RRF written in the test code, not imported from the Fuser.
- **Lexical_Question**: A Golden_Question added by this spec to test exact identifiers or typos.
- **Original_19**: The 19 Golden_Questions in `scripts/golden_questions.json` before this spec.
- **Eval_Gate**: The rule of Requirement 6 that decides whether the default Retrieval_Mode may change to `hybrid`.
- **Hybrid_Migration**: The one new migration file of this spec under `backend/src/recromancer/db/`.
- **Compose_Image**: The Docker image `pgvector/pgvector:pg16` used by the local compose database.
- **Evidence_Store**, **Fake_Evidence_Store**, **Scored_Chunk**, **Similarity**, **Similarity_Floor**, **Retrieved_Set**, **Golden_Question**, **Eval_Script**, **Mutation_Check**, **Chunk_Id**, **ConfigError**, **Test_Suite**: As defined in grounded-chat.

---

## Requirements

### Requirement 1: Retrieval Settings

**User Story:** As an operator, I want to choose between vector and hybrid retrieval with validated settings, so that I can enable hybrid retrieval without code changes and a bad value fails at startup.

#### Acceptance Criteria

1. THE Settings SHALL provide `retrieval_mode` (`vector` or `hybrid`, default `hybrid` since the Eval_Gate passed on 2026-12-04), `retrieval_list_size` (integer, default 20, range 1 to 200 inclusive) and `trigram_threshold` (float, default 0.3, range 0.0 to 1.0 inclusive), each read only through `Settings.from_env` from the variable `RECROMANCER_` followed by the upper-case field name, and each listed in `.env.example`.
2. IF `retrieval_mode` is any value other than `vector` or `hybrid` (including blank), or `retrieval_list_size` or `trigram_threshold` is blank, not parseable as its type, not finite or outside its range, THEN `Settings.from_env` SHALL raise `ConfigError` whose message names the variable and never its value, and SHALL NOT substitute the default.
3. WHEN the process starts with `RECROMANCER_RETRIEVAL_MODE` unset, THE bootstrap SHALL wire hybrid mode (the default), and WHEN it is set to `vector`, THE bootstrap SHALL wire vector mode and the behaviour of `POST /api/ask` SHALL equal the behaviour before this spec.
4. WHERE the Eval_Gate has not passed, THE Settings default of `retrieval_mode` SHALL remain `vector`. The Eval_Gate passed on 2026-12-04 (task 1.12), so the default is `hybrid`.
5. THE bootstrap SHALL be the only module that reads `retrieval_mode` to select the retrieval path, and SHALL wire the real Evidence_Store in both modes, never a fake (consistent with grounded-chat criterion 9.11).
6. THE Test_Suite SHALL cover each default, each bound (lowest and highest accepted value and the nearest rejected value), a blank value and a non-numeric value for the three settings, and SHALL assert that the `ConfigError` message contains the variable name and not the supplied value.
7. THE `docs/DEV_SETUP.md` file SHALL list the three variables as PowerShell commands (for example `$env:RECROMANCER_RETRIEVAL_MODE = "hybrid"`) and the one-command way to return to vector mode.
8. THE `Settings.log_safe_summary()` SHALL list the three new settings and no secret.

---

### Requirement 2: Schema and Extensions in One Migration

**User Story:** As a maintainer, I want the lexical indexes created by one migration on the existing Postgres, so that hybrid search needs no new service or dependency.

#### Acceptance Criteria

1. THE Hybrid_Migration SHALL be the only new migration of this spec and SHALL, in one transaction, run `CREATE EXTENSION IF NOT EXISTS pg_trgm`, add a generated stored `tsvector` column on the chunk text using the `english` configuration, create a GIN index on that column, and create a GIN index with `gin_trgm_ops` on the chunk text.
2. THE Hybrid_Migration SHALL be idempotent: WHEN it is applied to a database that already has it, THE migration runner SHALL change nothing and raise no error.
3. THE Hybrid_Migration SHALL leave every existing row, column, index and extension unchanged, so that rows ingested before the migration are searchable by the new indexes without re-ingestion.
4. THE Test_Suite SHALL include a database test that queries `pg_available_extensions` and `pg_extension` and asserts that `vector` and `pg_trgm` are available in, and `pg_trgm` is installed after the migration on, the Compose_Image. WHERE `RECROMANCER_DATABASE_URL` is not configured, THE test SHALL skip with the reason "no database URL is configured".
5. THE task that applies the Hybrid_Migration SHALL be the only task of this spec that writes the `public` schema, SHALL state that in its text, and SHALL record the result of the criterion 2.4 test in the task notes together with the date.
6. THE Test_Suite SHALL assert, with `EXPLAIN` on the full-text query and the trigram query against a table seeded with enough rows for the planner to choose an index (or with `enable_seqscan` off), that the GIN indexes can be used, and SHALL record the result in the task notes.
7. THE Hybrid_Migration SHALL NOT add a new service, a new Python dependency or a new top-level module under `backend/src/recromancer/`.

---

### Requirement 3: Hybrid Search and Reciprocal Rank Fusion

**User Story:** As a new hire, I want exact identifiers and typos to find the right record as well as meaning does, so that questions naming `pr-0142` or `Idempotency-Key` retrieve the matching evidence.

#### Acceptance Criteria

1. THE Evidence_Store Port SHALL provide the async method `search_hybrid(vector, query_text, k, bundle_id, embedding_model, list_size, trigram_threshold)` returning a Hybrid_Result, and the existing `search` method SHALL keep its signature and behaviour.
2. WHEN `search_hybrid` is called, THE Evidence_Store SHALL build the Vector_List (top List_Size by Similarity), the Fulltext_List (top List_Size by `ts_rank` among chunks matching `websearch_to_tsquery('english', query_text)`) and the Trigram_List (top List_Size by `word_similarity(query_text, chunk text)` among chunks scoring at least the Trigram_Threshold). Within each list, ties SHALL break by Chunk_Id ascending in code-point order.
3. THE Evidence_Store SHALL apply the same scope to all three lists as `search` does (its own `workspace_id`, the given `bundle_id` and the given `embedding_model`), so that no list contains a chunk out of scope.
4. THE Evidence_Store SHALL fuse the three lists with the Fuser (RRF constant 60) and return the first `k` chunks of the Fused_Order.
5. THE Fuser SHALL be pure and framework-free, SHALL import the standard library only, and SHALL be the one implementation used by both the Postgres Evidence_Store and the Fake_Evidence_Store. THE Fuser SHALL live in `recromancer/grounding/fusion.py`, which imports the standard library only and no project module; the new edge `db -> grounding` is allowed by the existing contracts, no adapter package SHALL import another adapter package and no contract C1-C8 SHALL change.
6. THE Hybrid_Result SHALL carry, for every returned chunk, that chunk's own vector Similarity (clamped to [-1.0, 1.0]) and the fields `search` returns. WHEN a returned chunk is a Lexical_Only_Hit, THE Evidence_Store SHALL compute its Similarity against the query vector.
7. THE Hybrid_Result SHALL carry Best_Vector_Similarity computed over the whole Vector_List, whether or not that chunk is among the returned `k`.
8. THE Fake_Evidence_Store SHALL implement the same three lists in memory: the Fulltext_List SHALL be built by a simple English tokenisation defined in the fake, the Trigram_List SHALL use a Python implementation of `word_similarity` on trigrams, and the fake SHALL feed the same Fuser. The design phase SHALL state the known differences between the fake and Postgres in lexical scoring, and no contract test SHALL depend on a lexical score being equal across stores (only on membership and order for inputs whose lexical ranks are unambiguous).
9. IF `k` is not an integer or is outside 1 to 50, or `list_size` is outside 1 to 200, or `trigram_threshold` is not finite or is outside 0.0 to 1.0, or the vector is invalid under grounded-chat criterion 1.4, or `query_text` is empty after trimming, THEN THE Evidence_Store SHALL raise a RecromancerError with code `VALIDATION_ERROR` and SHALL NOT query any stored data.
10. WHEN no list contains a chunk, THE Evidence_Store SHALL return a Hybrid_Result with an empty chunk list and `best_vector_similarity` equal to `None`, and raise no error.
11. THE Postgres Evidence_Store SHALL pass the query text and the vector only as bound parameters, SHALL NOT write the query text, the vector or any chunk text to a log record, and SHALL NOT include any of them in an error message.
12. THE contract test suite SHALL run criteria 3.2 to 3.4, 3.6, 3.7, 3.9 and 3.10 against the Fake_Evidence_Store and, WHERE `RECROMANCER_DATABASE_URL` is configured, against the Postgres Evidence_Store, and SHALL skip the Postgres run with the reason "no database URL is configured" otherwise. It SHALL include a scope test that seeds one in-scope chunk and out-of-scope chunks (another workspace, another bundle, another embedding model) that match the query text exactly, and asserts that none is returned.
13. WHEN the Fuser is added, THE implementer SHALL update the `grounding/` line of `.kiro/steering/structure.md` to name rank fusion (`text utils, verifier, rank fusion (stdlib only)`) in the same task that adds `grounding/fusion.py`, and change no other line of that file.

---

### Requirement 4: Abstention Contract and Ask Behaviour per Mode

**User Story:** As a reader, I want the system to stay silent when the record is silent, so that a keyword coincidence never produces an answer for a question the record does not cover.

#### Acceptance Criteria

1. WHILE the Retrieval_Mode is `vector`, THE Ask_Service SHALL call `Evidence_Store.search` and form the Retrieved_Set exactly as grounded-chat criterion 5.1 defines (per-chunk filter `similarity >= Similarity_Floor`, order by Similarity descending then Chunk_Id ascending, at most `k`), with no change in behaviour.
2. WHILE the Retrieval_Mode is `hybrid`, THE Ask_Service SHALL call `Evidence_Store.search_hybrid` with the Question as `query_text` and the configured `k`, `retrieval_list_size` and `trigram_threshold`.
3. WHILE the Retrieval_Mode is `hybrid`, IF Best_Vector_Similarity is `None` or is below the Similarity_Floor, THEN THE Ask_Service SHALL return an abstained result whose answer is the Abstention_Message and whose citations are empty, without calling the Chat_Model, whatever the lexical lists contain (a Best_Vector_Similarity equal to the floor passes the gate).
4. WHILE the Retrieval_Mode is `hybrid`, WHEN Best_Vector_Similarity is at least the Similarity_Floor, THE Ask_Service SHALL use the returned chunks in Fused_Order as the Retrieved_Set, including Lexical_Only_Hits whose own Similarity is below the floor, SHALL NOT re-sort them by Similarity and SHALL NOT filter them per chunk by Similarity.
5. THE Ask_Service SHALL pass the Question text only to the Embedder's `embed` argument, to `search_hybrid` as `query_text` (hybrid mode only), and inside the user prompt to the Chat_Model. This SHALL replace the Evidence_Store exclusion of grounded-chat criterion 8.3 for `search_hybrid` only, and the sentinel test `test_question_text_reaches_only_embedder_and_chat_model` SHALL be extended to allow exactly that argument and no other collaborator argument.
6. THE Ask_Service SHALL keep every other step of the pipeline unchanged in both modes: prompt rendering, one Chat_Model call, Claim_Parser, Max_Claims, Citation_Verifier, collapsing, citation building, error mapping to `DEPENDENCY_UNAVAILABLE` and the answer format.
7. THE Ask_Service SHALL keep the single INFO log record per ask with the fields of grounded-chat criterion 8.1. WHERE the design adds the Retrieval_Mode to that record, THE field SHALL be named `retrieval_mode`, its value SHALL be `vector` or `hybrid`, and the sentinel logging test of grounded-chat criterion 8.4 SHALL be extended to expect exactly the fields of the record including it. No log record SHALL contain the Question text.
8. THE Test_Suite SHALL include these example tests for both stores through the Ask_Service: (a) a query whose chunks all lie below the floor in the Vector_List but whose text matches a chunk exactly abstains in hybrid mode and the Chat_Model is not called (the lexical-only rescue case); (b) a query whose best vector Similarity equals the floor passes the gate; (c) a query above the floor returns a Lexical_Only_Hit with Similarity below the floor in the Retrieved_Set in Fused_Order, not re-sorted; (d) vector mode behaviour equals the pre-spec behaviour on the same inputs.
9. THE Test_Suite SHALL include a Hypothesis property with the Fake_Evidence_Store: FOR ALL stored chunks, query texts and floors, IF the Vector_List's best Similarity is below the floor THEN the hybrid ask is abstained and the Fake_Chat_Model is not called. The Mutation_Check is applying the floor per chunk on the fused list only (gate removed), which the property SHALL fail.

---

### Requirement 5: Fusion Properties and Mutation Checks

**User Story:** As a maintainer, I want the fusion proven against an independent reference, so that a ranking bug cannot hide behind the fake store.

#### Acceptance Criteria

1. THE Test_Suite SHALL include an RRF_Oracle, written in the test code from the definition in the Glossary and not importing the Fuser, and a Hypothesis property that compares the Fuser's output with the oracle's for equality over generated triples of ranked lists (each of 0 to 30 distinct Chunk_Ids drawn from a shared pool of 40, with Chunk_Ids including characters whose code-point order differs from locale order).
2. THE Test_Suite SHALL include a determinism property: FOR ALL list triples, two calls with equal inputs return equal outputs, and the output is the same when the Chunk_Id pool is renamed without changing relative code-point order.
3. THE Test_Suite SHALL include a subset property: FOR ALL list triples and `k` from 1 to 50, the output is a subset of the union of the three lists, has no duplicates, has at most `k` entries, and has exactly `min(k, size of the union)` entries.
4. THE Test_Suite SHALL include a two-list property at equal ranks: FOR ALL list triples in which chunk X appears in exactly two lists and chunk Y in exactly one list, and X has the same rank r in each list where it appears and Y has rank r in the list where it appears, the fused score of X is strictly greater than the fused score of Y and X precedes Y in the Fused_Order. The generator SHALL construct such triples directly, not by filtering.
5. THE Test_Suite SHALL include a tie-break property: FOR ALL list triples, chunks with equal fused scores appear in Chunk_Id ascending code-point order.
6. THE Test_Suite SHALL include example tests for: the three lists all empty; one non-empty list only (output equals that list's order); a chunk ranked first in one list and absent from the others compared with a chunk ranked second in all three lists; and a hand-computed fused score for one chunk using the constant 60.
7. THE Test_Suite SHALL record, beside each property, a Mutation_Check and run each once before the task is marked complete: changing the constant 60 to 1 fails the oracle property; breaking ties by Chunk_Id descending fails the tie-break property; summing a chunk's contributions from only its first list fails the two-list property; returning the concatenation of the lists without deduplication fails the subset property.
8. FOR each Mutation_Check of criterion 5.7 and of criterion 4.9, THE implementer SHALL record in the task notes the SHA-256 hash of the file before the mutation, the name of the failing test, and the SHA-256 hash of the file after restoration, which SHALL equal the first hash; the notes SHALL state the hash command used (`Get-FileHash -Algorithm SHA256 <file>`).
9. THE Test_Suite SHALL leave the existing grounded-chat property tests unchanged and passing, and SHALL keep total line and branch coverage of `backend/src/recromancer` at or above 85 percent, with `ruff check`, `ruff format --check`, `mypy` and `lint-imports` each exiting with code 0 when a task is marked complete.

---

### Requirement 6: Eval Gate, Golden Questions and Spec Corrections

**User Story:** As a maintainer, I want hybrid retrieval to become the default only when a measured comparison shows it helps and breaks nothing, so that the default is evidence-based.

#### Acceptance Criteria

1. THE `scripts/golden_questions.json` file SHALL grow from 19 to 23 Golden_Questions by adding 4 Lexical_Questions with unique non-empty ids: one whose pull-request question names the PR in the form that occurs in chunk text (for example `PR 142`), one naming an exact header or identifier such as `Idempotency-Key`, one naming an exact configuration identifier taken from a commit body in the Ledgerline_Bundle (for example `RECONCILE_BATCH_SIZE`), because commit short ids occur only in urls and ids, which are not chunk text, and one question containing a single-word typo of a term in an expected chunk. Each Lexical_Question SHALL list expected Item_Ids that exist in the Ledgerline_Bundle.
2. THE `test_golden_questions_file.py` coverage assertions SHALL be extended to require 23 questions, to keep the existing minimums of grounded-chat criterion 10.5, to require at least 4 Lexical_Questions identified by an id prefix `lex-`, and to require that every expected Item_Id of those questions exists in the Ledgerline_Bundle.
3. THE Eval_Script SHALL accept an option `--mode` with the values `vector`, `hybrid` and `both`; WHERE `--mode` is absent, THE Eval_Script SHALL behave as `both`. IF `--mode` has any other value, THEN THE Eval_Script SHALL exit with code 2 and print exactly one redacted line to standard error.
4. WHEN `--mode both` runs, THE Eval_Script SHALL run every Golden_Question once in vector mode and once in hybrid mode on the same data in the same run, SHALL print one line per question containing its id, the top vector Similarity (4 decimal places, or `n/a`), the vector status and `pass` or `fail`, and the hybrid status and `pass` or `fail`, and SHALL print one final line `vector passed=<n> failed=<n> total=<n>` and one final line `hybrid passed=<n> failed=<n> total=<n>`.
5. THE Eval_Script SHALL print a final line `gate=pass` or `gate=fail` in `both` mode. The Eval_Gate SHALL pass if and only if hybrid mode passes every Original_19 question that vector mode passes AND hybrid mode passes strictly more Lexical_Questions than vector mode. The Eval_Gate SHALL NOT require a count of 19 of 19, because the last live eval passed 17 of 19.
6. THE Eval_Script SHALL keep the exit codes and redaction rules of grounded-chat criteria 10.6 and 10.8: exit 0 when no question fails in the evaluated mode set and 1 otherwise, except that in `both` mode the exit code SHALL be 0 if and only if the Eval_Gate passes (which already requires that no Original_19 question that vector passes fails under hybrid) and 1 otherwise, exit 2 on usage, configuration, file or dependency errors with one redacted standard-error line and no summary line, and no Question text, evidence text, model text or key SHALL be written to either stream.
7. THE task list SHALL mark the live eval as a MANUAL step run by the user with the command `python ..\scripts\eval_golden.py --mode both` from `backend/`, and no Kiro task SHALL make a real Anthropic API call or read `.env`. WHERE a task needs eval output, THE user SHALL paste the printed lines, and the implementer SHALL record them in the task notes.
8. IF the Eval_Gate passes, THEN a task SHALL change the `retrieval_mode` default to `hybrid` in `Settings`, `.env.example` and `docs/DEV_SETUP.md`, SHALL record the printed lines and the date in the task notes, and SHALL keep `vector` selectable. IF the Eval_Gate fails, THEN the default SHALL remain `vector` and the task notes SHALL record the printed lines and "gate failed".
9. WHEN the Eval_Gate result is recorded, THE task notes SHALL also record the interpretation of the gate used (criterion 6.5) as a decision superseding the literal wording "keeps 19 of 19".
10. THE grounded-chat spec SHALL be corrected, in `.kiro/specs/grounded-chat/requirements.md` and `.kiro/specs/grounded-chat/design.md`, so that every remaining statement of 0.0, "provisional" or "no floor" as the DEFAULT `similarity_floor` value becomes 0.60, in exactly these sections: in requirements.md, criterion 9.3, criterion 10.11 and Decisions entry 2; in design.md, item 2 (its code block already says 0.60 from grounded-chat task 3.4, and the implementer SHALL verify that and edit only if it does not), Decisions entry 2 and Manual Steps step 5. Historical narrative about calibration that states no default value SHALL stay unchanged, and everything else in both documents SHALL stay byte-identical.
11. THE implementer SHALL verify criterion 6.10 by recording, in the task notes, the SHA-256 of each of the two files before and after the edit, the list of changed line numbers grouped by the section names of criterion 6.10, and a statement that every changed line states the floor default; the Settings default of `similarity_floor` in code SHALL equal 0.60 if it is not already, and a Settings test SHALL assert it.

---

## Decisions and Open Questions

1. **Floor semantics (user choice: query-level gate).** In hybrid mode the floor gates the query on Best_Vector_Similarity; the fused top `k` is kept in RRF order, including Lexical_Only_Hits with low vector Similarity. The service no longer re-sorts by Similarity in hybrid mode. Vector mode is unchanged (criteria 4.1 to 4.4). Risk: a lexical-only hit with weak semantic relevance reaches the prompt once the query passes the gate; the Citation_Verifier and the model's empty `claims` list remain the safeguard, and the Eval_Script measures the effect.
2. **Ship gate interpretation (user choice).** "Keeps 19 of 19" is replaced by: hybrid passes every Original_19 question that vector passes and passes more Lexical_Questions than vector, on the same 23 questions in one run. Reason: the last live eval passed 17 of 19, so a literal 19 of 19 cannot be met by comparison. Recorded in criteria 6.5 and 6.9.
3. **Trigram ranking (user choice).** `word_similarity(query, chunk text)` with minimum 0.3, held as `trigram_threshold`. Reason: the query is shorter than chunk text, and `word_similarity` scores the best matching extent rather than the whole string. Risk: the default 0.3 is a proposal, not a measurement; revisit after the first live eval.
4. **Best vector similarity.** The store returns it with the fused list because the fused list can omit the best vector chunk (criteria 3.6, 3.7). Lexical-only hits get their own Similarity computed so every Scored_Chunk keeps a vector Similarity.
5. **Question text to the store.** Hybrid search needs the query text, so `search_hybrid` receives it. This relaxes grounded-chat criterion 8.3 for that one argument and requires an extension to the existing sentinel test (criterion 4.5). No log or error may carry it.
6. **Fuser location.** `recromancer/grounding/fusion.py`: pure, stdlib-only, no project import, shared by both stores (criterion 3.5). The new edge `db -> grounding` is allowed by C2, C6, C7 and C8 unchanged, and `db` does not import `retrieval`. The `structure.md` line for `grounding/` is updated in the same task (criterion 3.13).
7. **Fake versus Postgres lexical scoring.** The fake cannot match `ts_rank` and `word_similarity` exactly. Contract tests compare membership and order only where lexical ranks are unambiguous, and the fusion itself is proven by the RRF_Oracle (criteria 3.8, 5.1).
8. **Facts from memory, to verify (risks).** (a) `pg_trgm` ships as a contrib extension in the Compose_Image `pgvector/pgvector:pg16`; verified by the test of criterion 2.4. (b) `word_similarity` exists in the installed `pg_trgm` version (PostgreSQL 9.6 and later); verified by the same database test. (c) Generated stored `tsvector` columns require PostgreSQL 12 or later; the image is pg16. (d) The planner uses the GIN indexes on the small Ledgerline table only when forced; criterion 2.6 checks that the indexes can be used, not that they are chosen. (e) A predicate `word_similarity(q, text) >= threshold` cannot use a GIN trigram index; the index-usable form is the `<%` operator with `pg_trgm.word_similarity_threshold` set through `SET LOCAL` in the query's transaction, with the same semantics (score at least Trigram_Threshold); verified by the criterion 2.6 EXPLAIN test.
9. **Default mode in production versus demo.** Both use the same code path with the same default (`vector`) until the gate passes; demo mode is the Ledgerline_Bundle ingested through the real path, never a fake (criterion 1.5).
10. **Log record.** Adding `retrieval_mode` to the ask log record is optional and decided in design; if added it is a criterion-4.7 field and the sentinel test is extended.
11. **List size bounds.** 1 to 200 with default 20 is proposed, not measured. `retrieval_k` stays 1 to 50, so `list_size` can exceed `k`.
12. **Out-of-scope migration data.** Existing chunks need no re-ingestion; the generated column fills itself (criterion 2.3). Applying the Hybrid_Migration to the compose database is the only `public`-schema write of this spec (criterion 2.5).
13. **Grounded-chat edits.** Only statements of the default floor change to 0.60: requirements.md criteria 9.3 and 10.11 and Decisions entry 2; design.md item 2 (verified, since its code block is already corrected), Decisions entry 2 and Manual Steps step 5. Calibration narrative without a default value stays; verified by hashes and a changed-line list per section (criteria 6.10, 6.11).
14. **Lexical_Question substitutes (user decision 2026-12-04, task 1.8).** Chunk text is `title + "\n\n" + body`, so ids, `references` and `url` are not searchable. The literal `pr-0142` occurs in no title or body (the text form is `PR 142`), and no commit short id occurs in any title or body. The user accepted two substitutes: the pull-request question names `PR 142`, and the commit question names the configuration identifier `RECONCILE_BATCH_SIZE` taken from a commit body. Recorded in criterion 6.1.
15. **Default switched to hybrid (user-run live eval, 2026-12-04, task 1.12).** The Eval_Gate passed (`gate=pass`): vector passed 21 of 23, hybrid passed 22 of 23. All Original_19 questions pass in both modes. `lex-typo-invalidation` fails in vector and passes in hybrid, which is the gain. `lex-pr-142-review` fails in both modes: its best vector similarity is 0.5918, below the 0.60 floor, so the query-level gate abstains. This is Decision 1 working as designed and is recorded as a known limitation. The `retrieval_mode` default is now `hybrid` in `Settings`, `.env.example` and `docs/DEV_SETUP.md`; `vector` stays selectable with `RECROMANCER_RETRIEVAL_MODE=vector`.
