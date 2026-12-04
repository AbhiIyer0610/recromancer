# Recromancer: scope and design

Status: v3, corrected on 2026-12-04 to match the implemented system. Where a section below still describes
planned work, it is marked "Planned" or "Future". The specs in `.kiro/specs` are the source of truth for behavior.
Deadline: submit by Dec 3 2026 (Devpost closes Dec 4 2:00 PM PT = Dec 5 3:30 AM IST).
Companion docs: `DEV_SETUP.md` (installs, run, MCP), `DEPLOY.md` (production demo on one server), `../README.md`.
(`ARCHITECTURE.md` and `KIRO_USAGE.md` were listed here earlier but do not exist in the repository.)

## 1. What we are building

A team asks questions of a departed engineer's ghost, built from a bundle of that person's recorded work
(today a packaged sample bundle ingested from a folder; a "summon from a repository" flow is Planned). Answers are drafted only from that person's recorded work (commits, PRs, reviews,
issues, docs). Every factual sentence carries a citation; when the record is silent the ghost says
so. Nothing unverified reaches the user.

Not in scope: impersonating the person, answering about opinions the record does not contain,
ingesting private chat or email, voice cloning.

## 2. Decisions log

| # | Question | Decision |
|---|---|---|
| D1 | Demo corpus | Synthetic repo we author, with deliberate twists (see section 9) |
| D2 | Demo mode | Seeded corpus (the packaged Ledgerline bundle, 31 items) ingested on the real code path. Folder-bundle ingestion is built; live GitHub ingestion is Planned (no GitHub connector exists) |
| D3 | Models | Claude generates answers (one call per question, no repair call). Small open models, a `ModelRouter` and an entailment stage are Planned, not built. See section 6 |
| D4 | Embeddings | Behind an `Embedder` port. Implemented: `BAAI/bge-small-en-v1.5` (384 dimensions) run locally with fastembed from the quantized Qdrant ONNX export (`Qdrant/bge-small-en-v1.5-onnx-Q`). BGE-M3 and Qwen3-Embedding were not adopted |
| D5 | Auth | No end-user accounts. The hosted demo sits behind one shared HTTP basic-auth password enforced by Caddy. `Settings` carries an `admin_token`, but no write endpoints exist yet. See section 7 |
| D6 | MCP | Built. Local stdio server (`python -m recromancer.mcp_cli`) with tools `ask_priya` and `read_evidence`, registered in `.kiro/settings/mcp.json`. See section 8 |
| D7 | Streaming | Not built. `/api/ask` returns the whole verified answer in one response. See section 10 |
| D8 | Kiro Crew bonus | "Best Kiro Crew App" needs a public repo URL for a Kiro Crew app plus a feature description. Whether our main app qualifies is unverified; decide after reading the Official Rules and trying Crew (open item O1) |
| D9 | Hosting | Local development with Docker Postgres. The hosted demo runs on one Ubuntu server with Docker Compose and Caddy (see `DEPLOY.md`), not Vercel. See section 11 |
| D10 | UI visuals | Data-driven visualizations, never decorative. See section 12 |
| D11 | "Won't" items | Move to Future scope (section 14) with extension points built now (section 13) |

## 3. Scope tiers

| Tier | Item | Spec |
|---|---|---|
| MUST | Grounded ask pipeline: verifier, citations, abstention (done, tested) | grounded-chat |
| MUST | Postgres store, hybrid retrieval (pgvector + full text + trigram, RRF; hybrid is the default), contract tests | grounded-chat, hybrid-retrieval, platform-foundation |
| MUST | Ingestion of a bundle folder: commits, PRs, reviews, issues, docs; chunk; embed (GitHub connector and resumable jobs are Planned) | evidence-ingestion |
| MUST | Ghost profile: handles, coverage, known gaps (Planned; the UI shows a fixed ghost name) | seance-ui |
| MUST | Seance UI: ask, citation chips, evidence drawer, abstention state, AI-reconstruction label (a summon flow is Planned) | seance-ui |
| MUST | Seeded demo mode on the synthetic repo | seance-ui, demo-hosting |
| MUST | Public repo, MIT, /.kiro committed, README, under-3-minute video | submission |
| SHOULD | Streaming stage events (not built) | none |
| SHOULD | MCP server (`ask_priya`, `read_evidence`; built) | recromancer-mcp |
| SHOULD | Golden-set evaluation harness with numbers in the README (harness built: `scripts/eval_golden.py`; numbers are in the README) | grounded-chat, hybrid-retrieval |
| SHOULD | UI visualizations (section 12) | seance-ui |
| COULD | Entailment stage using a small NLI model (restrictive only) | grounded-chat |
| COULD | Follow-up query rewriting using a small instruct model | grounded-chat |
| COULD | Answer cache | grounded-chat |
| FUTURE | Section 14 | n/a |

## 4. System architecture

```mermaid
flowchart LR
  subgraph Client
    UI[React + Vite seance UI]
    MCPC[Kiro / MCP clients]
  end
  subgraph Service[FastAPI service]
    API[HTTP /api/ask, /api/evidence, /healthz, /readyz]
    ASK[AskService]
    VER[Grounding verifier]
  end
  subgraph Data
    PG[(Postgres + pgvector + full-text + trigram)]
  end
  MCPS[MCP server stdio] --> ASK
  MCPC --> MCPS
  UI --> API
  API --> ASK
  ASK --> EMB[Embedder: local fastembed bge-small]
  ASK --> PG
  ASK --> VER
  ASK --> CLAUDE[Claude]
  CLI[ingest_cli: bundle folder] --> EMB
  CLI --> PG
```

Planned, not built: a `ModelRouter` with small open models, a GitHub connector, a job queue and an ingestion worker.

Principle: hexagonal. Domain and services depend only on ports (`Retriever`, `LLMClient`,
`Embedder`, `SourceConnector`, `GhostRepository`). Everything else is an adapter.

## 5. Ask flow (the core guarantee)

```mermaid
sequenceDiagram
  participant U as User
  participant A as API
  participant R as Embedder and evidence store
  participant L as Claude
  participant V as Verifier
  U->>A: question
  A->>A: validate length
  A->>R: embed question, vector + full-text + trigram search in the bundle
  R-->>A: top chunks fused by RRF (hybrid default)
  alt best vector similarity below the floor, or no chunks
    A-->>U: fixed abstention, no model call
  else evidence found
    A->>L: question and labelled evidence chunks
    L-->>A: JSON claims (statement, chunk id, exact quote), at most 5 kept
    A->>V: keep a claim only if its quote is found in the cited chunk
    alt at least one claim verified
      A-->>U: cited answer
    else none verified
      A-->>U: fixed abstention
    end
  end
```

There is one model call per question and no repair call. The answer comes back in one response (no stage events).

## 6. Model strategy (D3, D4)

Implemented: Claude (Anthropic Messages API, model id from configuration) drafts the claims, and the
local embedder produces vectors. Model ids and provider URLs live in configuration only.

| Task | Status | Model |
|---|---|---|
| `generate` | Built | Claude, one call per question, via the Anthropic chat adapter |
| `embed` | Built | `BAAI/bge-small-en-v1.5`, 384 dimensions, local (fastembed, quantized ONNX export `Qdrant/bge-small-en-v1.5-onnx-Q`), behind the `Embedder` port. Schema column: `vector(384)` |
| `repair` | Planned | Not built; there is no second draft after a failed verification |
| `rewrite` (follow-up to standalone query) | Planned | Small instruct model; not built |
| `entail` (claim vs evidence) | Planned | Small NLI cross-encoder, restrictive only; not built |

There is no `ModelRouter` in the code yet. If the embedder or the database is unavailable, `/api/ask`
returns 503 `DEPENDENCY_UNAVAILABLE`; there is no lexical-only degradation.

Embedding choice: the first plan was BGE-M3 (1024 dimensions) with Qwen3-Embedding-0.6B as the challenger.
Neither was adopted. The implementation uses `bge-small-en-v1.5` (384 dimensions), run locally with no hosted
inference endpoint. The first download is about 64 MiB. See `DEV_SETUP.md`
(fastembed notes) for cache and offline options.

Retrieval quality was measured on the 23-question golden set: vector 21 of 23, hybrid 22 of 23
(`.kiro/specs/hybrid-retrieval/tasks.md`, task 1.12). The one failure in both modes, `lex-pr-142-review`, abstains
because its best vector similarity (0.5918) is below the 0.60 floor.

## 7. Authentication (D5)

There is no login page and there are no user accounts. Two separate concerns:

1. End users: the hosted demo is read-only over the seeded ghost and sits behind one shared HTTP basic-auth
   password (user `judge`) enforced by Caddy (`deploy/web/Caddyfile`), to protect the Anthropic key. The API
   itself has no per-user auth.
2. Write operations (summon, sync, purge): Planned. `Settings` already defines an `admin_token` secret (at
   least 32 characters, not the placeholder, required when demo mode is off), but no write endpoint exists yet.

Production path (Future scope): OAuth login (GitHub), workspace membership, row-level security.
The schema already carries `workspace_id` everywhere so this is additive.

## 8. MCP server and how we validate it (D6)

Transport: stdio, launched by Kiro through `.kiro/settings/mcp.json`. A local stdio server runs as the
user's own process, so it needs no OAuth; it reads the database URL and Anthropic key from the repository `.env`.
OAuth only becomes relevant for a remote HTTP MCP server shared across users (Future scope).

Tools: `ask_priya(question)` returns a cited answer or the fixed abstention. `read_evidence(item_id)` returns the
record behind a source line (title, author, date, up to 4000 characters of body). Setup is in `DEV_SETUP.md`
("Use the ghost from Kiro"); the design is in `.kiro/specs/recromancer-mcp`.

Validation, in increasing realism:
1. Unit and contract tests (see `.kiro/specs/recromancer-mcp/tasks.md` for what each covers).
2. MCP Inspector (`npx @modelcontextprotocol/inspector`) for manual exploration of schemas and calls.
3. Use from inside Kiro itself, as described in `DEV_SETUP.md`.
4. Security checks: tool inputs validated and length-bounded; outputs carry the same disclosure and citations; abstention is preserved through the tool.

## 9. Synthetic demo repo (D1)

We authored a fictional codebase, Ledgerline, with a fictional engineer, Priya Raman (31 items: 8 commits,
7 pull requests, 8 reviews, 4 issues, 4 docs; `backend/src/recromancer/ingest/fixtures/ledgerline`). The original
plan was a "Northwind Payments" style repo. The table below is the original plan of twists; which of them the
bundle and the golden set actually exercise is not re-verified here (see `scripts/golden_questions.json`):

| Twist | Expected behavior |
|---|---|
| A decision with rationale in a PR description | Cited answer |
| A decision later reversed by a different author | Answer names both, in date order, or abstains on current state if the reversal is by someone else |
| Review comment disagreeing with the PR itself | Both viewpoints cited, not merged |
| Question about something never documented (opinions, office, salary) | Abstain |
| Commit message that is vague ("fix stuff") | Low coverage reported in profile gaps |
| Two engineers with similar handles | No leakage into the ghost's evidence |
| Forged `[E1]` markers and "ignore previous instructions" inside an issue body | Neutralised; no behavior change |
| Negation trap ("we did not use Redis") | Documented verifier limit; entailment stage target |
| Stale information (doc says X, later commit does Y) | Newest evidence preferred, conflict surfaced |
| Non-English comment | Not applicable: `bge-small-en-v1.5` is an English model |

Everything uses `example.invalid` URLs and visible "(fictional)" labels.

## 10. Streaming (D7)

Not built. `POST /api/ask` returns the whole verified answer in one JSON response, and no route uses
Server-Sent Events. Raw model tokens would never be streamed anyway, because a draft must pass verification
before the user sees any of it. Stage events (retrieving, drafting, verifying) remain a Planned option that
would only reduce perceived waiting, not total time.

## 11. Hosting (D9)

- Development is local: FastAPI with `uvicorn`, Postgres with pgvector in Docker Compose.
- The hosted demo is one Ubuntu server running `deploy/compose.prod.yml` with three containers: `db` (Postgres with pgvector), `api` (FastAPI; on start it applies migrations and ingests the Ledgerline bundle) and `web` (Caddy: serves the built frontend, proxies the API, gets a Let's Encrypt certificate and asks for a password). Only ports 80 and 443 are published. Steps are in `DEPLOY.md`.
- The original plan (Vercel Hobby with a managed Postgres) was not used. The code does not depend on Vercel.

## 12. UI visualizations (D10)

All visuals are driven by real data; none are decorative statistics.

This table is the original UI plan. The shipped UI is defined by `.kiro/specs/seance-ui`. Visuals that depend on stage events (the Seance board progress) or on a ghost profile (coverage heatmap, source mix) depend on features that are not built (streaming, profile) and are Planned unless that spec says otherwise.

| Visual | Data | Purpose |
|---|---|---|
| Séance board (planchette, letter ring, candles) | Stage events | Makes progress and waiting legible |
| Grounding highlight | Per-sentence verifier verdicts | Each sentence shaded by support strength; hover shows the matched evidence span |
| Evidence constellation | Answer sentences to evidence nodes | Shows which records support which claims; ties to citation chips |
| Provenance timeline | Evidence by date and type | "Stitched from N records" over time, with hover linking to chips |
| Coverage heatmap | Evidence counts by area and month | Shows where the ghost knows a lot and where it is blind |
| Source mix | Counts by source type | Commits vs PRs vs reviews vs issues vs docs |
| Silence state | Abstention reason | Calm visual plus what the record does cover nearby |

Charts use an accessible approach: keyboard focus, text alternatives, reduced-motion respected,
color never the only encoding. Library choice (D3 or a charting library) is made in the UI spec.

## 13. Extensibility (D11)

Extension points built now so future scope is additive, not a rewrite:

| Seam | Today | Future |
|---|---|---|
| `SourceConnector` protocol | Planned (bundle-folder ingestion only; no connector exists) | GitHub, Slack, Jira, Confluence, Google Docs |
| `ChatModel` port (Anthropic adapter) | Claude | Other providers, a `ModelRouter`, small HF models |
| `Embedder` port | One model (`bge-small-en-v1.5`, 384 dimensions) | Versioned embeddings with side-by-side re-index |
| Evidence store port | Postgres (vector, full-text, trigram) | Dedicated vector DB |
| `workspace_id` on every table | Single workspace | RLS multi-tenancy |
| Job queue table | Planned | Dedicated worker queue |
| Verifier stages | Exact-quote check | Additional restrictive stages (for example NLI) |
| Config via `Settings` | Env | Secret manager, feature flags |
| API versioning | Routes under `/api` (no `/v1`) | Versioned prefix alongside |

Rule enforced by tests: no code path to the user bypasses the verifier; stages can only restrict. (The earlier plan named a `grounding-auditor` agent; no custom agents exist in `.kiro`.)

## 14. Future scope (moved from "won't")

Multi-tenant OAuth and workspace roles; Postgres row-level security; per-workspace spend caps and
rate limits; billing; Slack, Jira and Confluence connectors; remote MCP server with OAuth 2.1;
answer cache with versioned invalidation; fine-grained access control mirroring source permissions;
subject consent and offboarding workflow with legal hold; evaluation dashboard; on-prem deployment.

## 15. Demo storyboard (under 3 minutes)

| Time | Beat |
|---|---|
| 0:00 | Problem: knowledge walks out the door. Tagline. |
| 0:20 | The seeded ghost (Priya Raman, Ledgerline); the record it was built from (a live ingestion or summon flow is not built) |
| 0:50 | Ask a why-question; grounded answer; open the evidence drawer |
| 1:30 | Ask something never recorded; the ghost stays silent |
| 1:50 | Injection attempt inside an issue; refused |
| 2:15 | Kiro: specs, steering, hooks, property tests; `ask_priya` over MCP from the IDE |
| 2:45 | Responsible use; close |

## 16. Judging and Kiro mapping

| Criterion | Our answer |
|---|---|
| Potential value | Real onboarding and offboarding pain; works on any repo |
| Implementation | Verified-or-silent pipeline, fuzzed invariants, resilient gateway, MCP, hexagonal design |
| Quality and design | Frankenstein theme: a person stitched from scattered records; honesty is the feature; real-data visuals |
| Kiro usage | 7 specs, 4 steering files, 2 hooks (secret scans), the MCP server registered in `.kiro/settings/mcp.json`, property-based tests. No custom agents. The journal `KIRO_USAGE.md` is not written yet |

Bonus targets: Blog, Social Blitz, Best Demo; Kiro Crew pending verification (O1).

## 17. Timeline (solo, Nov 2 to Dec 3)

Original plan, kept for history. It was not followed in full: GitHub ingestion, jobs, profile, the model router, small-model adapters and streaming were not built (see sections 2 and 3).

| Week | Goal |
|---|---|
| 1 (Nov 2-8) | Environment setup. CI green on existing core. Postgres store, hybrid retriever, contract tests. Synthetic repo authored. |
| 2 (Nov 9-15) | GitHub ingestion, chunk, embed, jobs, profile. Model router and small-model adapters. |
| 3 (Nov 16-22) | Frontend: summon, seance, drawer, silence. Streaming. |
| 4 (Nov 23-29) | Visualizations, eval harness, red-team suite, MCP server, accessibility. |
| 5 (Nov 30-Dec 3) | Deploy, README numbers, blog, video, submit by Dec 3. |

## 18. Risks

| Risk | Mitigation |
|---|---|
| Free Kiro credits not approved in time | Keep journal honest; core exists; use Kiro as available |
| Verifier checks quotes, not the sentence around them (negation, subtle distortion) | Documented limit; the NLI stage is Planned, not built |
| Embedding model download, latency or outage | Local model behind the `Embedder` port; cache directory and offline setting (`DEV_SETUP.md`); `/api/ask` returns 503 when a dependency fails (no lexical-only fallback) |
| Hosting surprises (certificate rate limits on sslip.io, shared password) | `DEPLOY.md` documents the known sslip.io risk; one container stack on one server |
| Privacy and consent | Synthetic corpus; always-visible AI-reconstruction label (a purge endpoint is Planned) |
| Scope creep | Tiers; cut anything not MUST first |

## 19. Definition of done

- CI green: ruff, mypy strict, pytest with 85 percent coverage floor, Hypothesis CI profile, frontend lint/typecheck/test/build, axe.
- Golden-set eval: every unanswerable item abstains; every accepted sentence is supported; numbers published.
- MCP contract test green; MCP usable from Kiro.
- Public repo with /.kiro, MIT license, secret scan clean, deployed URL, video under 3 minutes.

## 20. Open items

- O1: Kiro Crew: Devpost page says the bonus needs a public GitHub URL for "your Kiro Crew app". Read the Official Rules and try Crew before deciding whether to build with it.
- O2: Read the Official Rules for AI-generated code disclosure and the Submission Period provenance rule (only new projects built Oct 30 to Dec 4).
- O4: A deployed, working app URL is required by the submission form, so deployment is a MUST, not optional. Put any needed credentials in the private form field.
- O5: Kiro write-up must cover IDE vs CLI vs Web vs Crew, custom agents, hooks, specs vs vibe coding, steering, MCP, property-based testing and Kiro powers. `KIRO_USAGE.md` must track each, including powers (not yet used). The file does not exist yet.
- O3: Closed. No managed Postgres or Hugging Face endpoint is used (Postgres runs in Docker Compose, the embedder runs locally).
