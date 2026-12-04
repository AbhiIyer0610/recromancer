# Recromancer

**Their code lives on. So does their reasoning.**

Recromancer lets your team ask a departed engineer questions in plain English. It answers only from what they left behind (commits, PR reviews, issues, design docs), shows the receipt for every claim, and when the record is silent it says so. For: engineering teams who just lost the one person who knew why.

The demo uses a fictional engineer (Priya Raman) and a fictional codebase (Ledgerline, 31 items). Every screen says "A reconstruction from the record, never the person".

## Try it live

https://200-97-177-69.sslip.io

The site is password-protected to protect the API key behind it. The login is given in the Devpost testing instructions.

Demo video: https://youtu.be/aGH8_qIFD8A?si=YfEuDcxYYZ9Gs-DW

## How it works

```mermaid
flowchart LR
  A[Ingest a bundle] --> B[Chunk]
  B --> C[Local bge-small embeddings]
  C --> D[(Postgres: pgvector + full-text + trigram)]
  Q[Question] --> C
  D --> E[Reciprocal rank fusion]
  E --> F[Claude returns JSON claims with exact quotes]
  F --> G{Deterministic citation verifier}
  G -->|quote found in cited chunk| H[Cited answer]
  G -->|nothing verified| I[Abstention]
```

Each record is split into chunks and embedded locally with `BAAI/bge-small-en-v1.5` (384 dimensions), then stored in Postgres next to a full-text column and a trigram index. A question is embedded the same way, and the vector, full-text and trigram rankings are merged by reciprocal rank fusion. If the best vector similarity is below a floor, the ghost abstains without calling the model. Otherwise Claude is asked for a short list of claims, each with a chunk id and an exact quote. A deterministic verifier keeps a claim only if its quote is found in the chunk it cites; if no claim survives, the answer is the fixed abstention message.

## Run it locally

Needs Python 3.11+, Docker and Node.js. Put your key in your own untracked `.env` at the repo root as `RECROMANCER_ANTHROPIC_API_KEY` (see `.env.example`). Never commit it.

From the repository root with the venv active:

```powershell
pip install -e "backend[dev]"
docker compose up -d
```

From `backend/`, apply the migrations and ingest the packaged Ledgerline bundle. The first ingest downloads the embedding model (about 64 MiB) and can take over a minute:

```powershell
python -m recromancer.db.migrate
python -m recromancer.ingest_cli src\recromancer\ingest\fixtures\ledgerline
```

Start the API from `backend/`:

```powershell
uvicorn recromancer.bootstrap:app_factory --factory --host 127.0.0.1 --port 8000
```

Ask a question and read a source, from a second PowerShell window:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/ask -ContentType 'application/json' -Body '{"question":"Why was the Redis cache removed?"}'
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/evidence/pr-0142-remove-redis-cache
```

For the web UI, run `npm install` and `npm run dev` in `frontend/`. The Vite dev server proxies `/api` to `127.0.0.1:8000`. The full setup notes, including the embedding cache and offline options, are in [docs/DEV_SETUP.md](docs/DEV_SETUP.md).

## Ask the ghost from Kiro (MCP)

A local stdio MCP server exposes two tools: `ask_priya` (a cited answer, or the fixed abstention) and `read_evidence` (the record behind a source line). Setup and troubleshooting are in the "Use the ghost from Kiro" section of [docs/DEV_SETUP.md](docs/DEV_SETUP.md).

## Run the tests

From `backend/` with the venv active:

```powershell
ruff check .
ruff format --check .
mypy
lint-imports
pytest
```

`ruff` and `mypy` run in strict mode as configured in `backend/pyproject.toml`. `lint-imports` checks the layer contracts. `pytest` enforces an 85 percent coverage floor. For the long property runs, set `$env:HYPOTHESIS_PROFILE="ci"` before `pytest`. Tests never touch the network. Frontend checks, from `frontend/`: `npm run lint`, `npm run typecheck`, `npm run test -- --run`.

## Built with Kiro

The `.kiro/` folder is committed:

- `specs/`: `byo-ghost`,`demo-hosting`, `evidence-ingestion`, `grounded-chat`, `hybrid-retrieval`, `platform-foundation`, `recromancer-mcp`, `seance-ui`.
- `steering/`: `product.md`, `tech.md`, `structure.md`, `spec-quality.md`.
- `hooks/`: `secret-scan-on-create.json` and `secret-scan-on-save.json`. When a tracked config or deploy file is created or saved, each hook asks the agent to scan that one file for secrets and report only the file and line, never the value.
- `settings/mcp.json`: registers the local MCP server for Kiro.
- Process and evidence: [docs/KIRO_USAGE.md](docs/KIRO_USAGE.md)

## Hybrid retrieval

Hybrid retrieval (vector + full-text + trigram, fused by reciprocal rank fusion) is the default; vector-only stays selectable with `RECROMANCER_RETRIEVAL_MODE=vector`. It was shipped behind a measured gate: on the 23-question golden set (`scripts/eval_golden.py --mode both`) the first run on 2026-12-04 scored vector 21 and hybrid 22, and the gate passed. A later re-run scored 22 and 22, so the gate's "strictly more" condition was not met on that run: this small set shows hybrid is no worse than vector, but not that it is better. The one miss in both modes is `lex-pr-142-review`: its best vector similarity is 0.5918, below the 0.60 floor, so the ghost abstains.

## Bring your own ghost

Turn any git repository and author into a ghost built from that person's commits. From the repository root, then from `backend/`:

```powershell
python scripts\git_to_bundle.py --repo . --author "Your Name" --out $env:USERPROFILE\Downloads\my-ghost --bundle-id my-ghost-git
python -m recromancer.ingest_cli $env:USERPROFILE\Downloads\my-ghost
$env:RECROMANCER_CHAT_BUNDLE_ID = "my-ghost-git"
```

Then start the API as above. Author emails are scrubbed. Commits are thin evidence (no reviews or issues), so answers are shorter and more often abstain; the UI still says "Priya". Details: [docs/BRING_YOUR_OWN_GHOST.md](docs/BRING_YOUR_OWN_GHOST.md).

## Honest limits

- The verifier checks that each quote appears in the cited chunk. It does not check that the sentence around the quote is faithful to it.
- The hosted copy has one demo bundle (Ledgerline).
- Answers are not streamed. You get the whole verified answer at once.
- The demo has one shared password and no per-user auth.
- The ghost name in the UI is fixed.
- A ghost built from git commits has only commit messages and file lists as evidence; it cannot answer from reviews or issues.

## Screenshots

![abstained](docs/img/abstained.png)

![case_file](docs/img/case_file.png)

![citation](docs/img/citation.png)

![citation_2](docs/img/citation_2.png)

![home_page](docs/img/home_page.png)

![how](docs/img/how.png)

![question_answered](docs/img/question_answered.png)

![summoning](docs/img/summoning.png)

## License

MIT. See [LICENSE](LICENSE).
