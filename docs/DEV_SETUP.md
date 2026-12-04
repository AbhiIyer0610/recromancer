# Development setup checklist

Everything needed on your machine before coding starts. Tick as you go.
Versions are minimums; newer is fine unless noted.

## Required tools

| Done | Tool | Version | Why | Check |
|---|---|---|---|---|
| [ ] | Git | 2.40+ | Version control | `git --version` |
| [ ] | Python | 3.11+ (3.12 recommended) | Backend (`requires-python >=3.11`) | `python --version` |
| [ ] | uv (or pip + venv) | latest | Fast installs and lockfile | `uv --version` |
| [ ] | Node.js LTS | 20 or 22 | Frontend build, MCP Inspector | `node --version` |
| [ ] | npm (ships with Node) or pnpm | 10+ | Frontend packages | `npm --version` |
| [ ] | Docker Desktop (or Docker Engine) | recent | Runs Postgres with pgvector without a native install | `docker --version` |
| [ ] | PostgreSQL client tools (`psql`) | 16 or 17 | Quick SQL from the terminal | `psql --version` |
| [ ] | pgAdmin 4 | latest | GUI for the database | open the app |
| [ ] | Kiro IDE | latest | Specs, steering, hooks, agents, MCP | open and sign in |
| [ ] | GitHub CLI (`gh`) | latest | Create the public repo, manage PRs | `gh auth status` |
| [ ] | Vercel CLI | latest | Deploy in week 5 (`npm i -g vercel`) | `vercel --version` |

## Database: the simplest path

Use Docker for Postgres, because pgvector is the awkward part to install natively (especially on Windows).
We will add a `docker-compose.yml` using a Postgres image that includes pgvector. You then connect pgAdmin to
`127.0.0.1` on the port we configure. If you prefer a native Postgres install, you must also install the
`pgvector` extension for your Postgres version and run `CREATE EXTENSION vector;`.

pgAdmin setup once the container runs: Add New Server, host `127.0.0.1`, port from compose,
user and password from your `.env`.

## Accounts and keys (create now, store only in `.env`, never commit)

| Done | Item | Needed for |
|---|---|---|
| [ ] | Anthropic API key | Answer generation and repair |
| [ ] | Hugging Face account + access token (read) | Not required. Embeddings run locally with fastembed; the model downloads once without a token. |
| [ ] | GitHub fine-grained personal access token, read-only on the synthetic repo | Live ingestion demo |
| [ ] | Public GitHub repo for the project | Submission requirement |
| [ ] | Vercel account (Hobby is free) | Deployment |
| [ ] | Managed Postgres free tier (Neon or Supabase) | Deployed demo database |
| [ ] | YouTube account | Demo video upload |
| [ ] | Kiro free credits approval | Kiro usage |

## Python packages (installed by `pip install -e "backend[dev]"`)

fastapi, httpx, pydantic, pytest, pytest-cov, hypothesis, anyio, ruff, mypy. Later additions, decided in specs:
psycopg (v3) with a pool, pgvector client, the official MCP Python SDK, an SSE helper.

## Frontend packages (added when the UI is scaffolded)

React, Vite, TypeScript, Vitest, Playwright (plus browsers), axe, fast-check, a charting approach chosen in the UI spec.

## Optional but useful

| Tool | Why |
|---|---|
| MCP Inspector (`npx @modelcontextprotocol/inspector`) | Manually exercise the MCP server |
| `make` or `just` | Short commands for lint, test, run |
| DBeaver | Alternative to pgAdmin |
| ffmpeg and a screen recorder (OBS) | Demo video |

## Verification script (to be added)

A `scripts/doctor.py` will check tool versions, database connectivity, extension presence, and that required
environment variables are set (without printing their values).

## What to send me when done

Your OS (Windows, macOS, Linux), the output of the "Check" commands for the tools you installed, and which
accounts and keys are ready (yes or no only; never paste a key).

## Evidence ingestion

Run both commands from `backend/` with the venv active. The first applies the schema migrations, the second
ingests the packaged Ledgerline sample bundle:

```powershell
python -m recromancer.db.migrate
python -m recromancer.ingest_cli src\recromancer\ingest\fixtures\ledgerline
```

The ingest command prints one line, `items=<n> chunks=<n> unchanged=<n> absent=<n>`. A second run over the same
bundle prints `chunks=0`, because nothing changed.

The CLI uses the local fastembed adapter (`BAAI/bge-small-en-v1.5`, 384 dimensions) through
`bootstrap.build_embedder`. The first run downloads the model once (about 64 MiB, over 60 seconds); see the
fastembed notes below and the manual download step.

### pgvector version check

The HNSW index needs pgvector 0.5.0 or later. Check the version the container offers:

```powershell
docker exec recromancer-db-1 psql -U recromancer -d recromancer -At -c "SELECT name, default_version FROM pg_available_extensions WHERE name = 'vector';"
```

Recorded output: `vector|0.8.7`.

### Embedding cache directory

By default `RECROMANCER_EMBEDDING_CACHE_DIR` is unset, and fastembed then uses its own cache under the temp
directory, which Windows may clean. Set a stable absolute path instead, for example
`C:\Users\<you>\.cache\recromancer`. In PowerShell:

```powershell
$env:RECROMANCER_EMBEDDING_CACHE_DIR = "C:\Users\<you>\.cache\recromancer"
```

or put the same key in `.env`. A related setting, `RECROMANCER_EMBEDDING_OFFLINE`, is described in the fastembed notes below.

### fastembed notes

- Library and model: `fastembed>=0.9.1` (installed 0.9.1); model `BAAI/bge-small-en-v1.5`, 384 dimensions.
- Download source: the Hugging Face repo `Qdrant/bge-small-en-v1.5-onnx-Q`, a quantized ONNX export
  (`model_optimized.onnx`), not the original BAAI repo.
- Cache location: by default `%TEMP%\fastembed_cache` (from `tempfile.gettempdir()`), overridable with
  `FASTEMBED_CACHE_PATH`. Recromancer always passes `cache_dir` (the fastembed parameter name) from
  `RECROMANCER_EMBEDDING_CACHE_DIR` when it is set.
- Offline: `RECROMANCER_EMBEDDING_OFFLINE=true` passes `local_files_only=True` (fastembed reads it from kwargs).
  With an empty cache it fails with one line naming the model id. fastembed also forces offline when
  `HF_HUB_OFFLINE` is `1`, `true`, `yes` or `on`.
- Vectors: measured L2-normalised (norm 1.0, float32). The adapter re-checks and re-normalises if the norm is
  off by more than 1e-4.
- First download: about 64 MiB (67,181,330 bytes measured). The first load took 64.3 s, over the 60 s command
  limit, so run it once by hand (the manual step, task 4.7). From `backend/` with the venv active and the
  compose database running:

```powershell
$env:RECROMANCER_EMBEDDING_CACHE_DIR = "C:\Users\<you>\.cache\recromancer"
python -m recromancer.db.migrate
python -m recromancer.ingest_cli src\recromancer\ingest\fixtures\ledgerline
```

  Expected: one line `items=<n> chunks=<n> unchanged=0 absent=0`. A second run prints
  `chunks=0 unchanged=<n>`.
- Expected Windows warnings on stderr during the download, printed by `huggingface_hub` directly (the CLI keeps
  its own logs quiet), so the first run may show them even on success: symlinks are not supported (Developer
  Mode off; the cache still works but uses more disk) and requests to the HF Hub are unauthenticated. Both are
  harmless.
- The optional real-model test `tests/integration/test_real_embedder.py` runs only when the model is already
  cached. It never downloads (it sets `HF_HUB_OFFLINE` for its child) and otherwise skips with "embedding model
  not available locally".

### Venv check

```powershell
cd backend; python -c "import onnxruntime"
```

This must exit 0. If it crashes with an access violation, rebuild `.venv` from a python.org CPython 3.11. The
miniconda base ships an older C++ runtime.

## Grounded chat

Ask a question of the ingested Ledgerline record and get an answer in which every sentence cites a verified
quote. When the record is silent, the answer is an abstention.

### Environment variables

Set these in your own `.env` (or the shell). `RECROMANCER_ANTHROPIC_API_KEY` is a secret: set it only in your
own `.env`, never commit it and never echo it. Out-of-range or blank values fail at startup with an error that
names the variable, not the value.

| Variable | Default | Range |
|---|---|---|
| `RECROMANCER_ANTHROPIC_API_KEY` | unset | secret, `.env` only |
| `RECROMANCER_ANTHROPIC_MODEL_ID` | `claude-sonnet-5-5` | non-empty |
| `RECROMANCER_ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | URL |
| `RECROMANCER_ANTHROPIC_TIMEOUT_SECONDS` | `30.0` | 1.0 to 120.0 |
| `RECROMANCER_ANTHROPIC_MAX_TOKENS` | `1024` | 64 to 4096 |
| `RECROMANCER_CHAT_BUNDLE_ID` | `ledgerline` | non-empty |
| `RECROMANCER_RETRIEVAL_K` | `8` | 1 to 50 |
| `RECROMANCER_SIMILARITY_FLOOR` | `0.60` | -1.0 to 1.0 |

The 0.60 default is a safety margin chosen after the live eval (answered min 0.7334, abstained max 0.7446, no separating value), not a separator.

### Prerequisite: real re-ingest

Run from `backend/` with the venv active and the compose database running. This writes the `public` schema on
purpose. The Ingest_Signature includes the embedding model id, so rows embedded earlier with the fake embedder
are rewritten:

```powershell
python -m recromancer.db.migrate
python -m recromancer.ingest_cli src\recromancer\ingest\fixtures\ledgerline
```

### Start the API

From `backend/`:

```powershell
uvicorn recromancer.bootstrap:app_factory --factory --host 127.0.0.1 --port 8000
```

### Ask a question and read the evidence

In a second PowerShell window:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/ask -ContentType 'application/json' -Body '{"question":"Why was the Redis cache removed?"}'
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/evidence/pr-0142-remove-redis-cache
```

Notes:

- The first ask loads the embedding model. It is lazy, with no warm-up at startup, so the first request is slow.
- Without a key, `/api/ask` returns 503 `DEPENDENCY_UNAVAILABLE` and makes no outbound request. `/healthz`
  stays 200.

### Anthropic API findings (checked against public docs, task 1.7)

- Endpoint: `POST /v1/messages` at `https://api.anthropic.com`
  ([API overview](https://platform.claude.com/docs/en/api/overview),
  [Messages reference](https://platform.claude.com/docs/en/api/messages)).
- Auth: `Authorization: Bearer <key>`. `x-api-key` is a legacy fallback.
- Version header: `anthropic-version: 2026-10-21`
  ([versioning](https://platform.claude.com/docs/en/api/versioning)).
- Errors: 429 with `retry-after` in seconds, 529 overloaded
  ([errors](https://platform.claude.com/docs/en/api/errors),
  [rate limits](https://platform.claude.com/docs/en/api/rate-limits)). The adapter retries once, waiting at most
  5 s.
- Model id `claude-sonnet-5-5` is listed in the [models overview](https://platform.claude.com/docs/en/about-claude/models/overview)
  as of this check.

## Hybrid retrieval

Hybrid retrieval fuses vector, full-text and trigram rankings. The default is hybrid (the eval gate passed on 2026-12-04); vector stays selectable. Run from `backend/` with the
venv active and the compose database running.

Migration 0003 (the lexical indexes) is already applied to the local compose database. You only need to apply it on a
fresh database. This is a user command: Kiro does not run it, because it loads `.env`.

```powershell
..\.venv\Scripts\python.exe -m recromancer.db.migrate
```

Hybrid is the default, so these only need setting to change a value. The three variables and their defaults:

```powershell
$env:RECROMANCER_RETRIEVAL_MODE = "hybrid"
$env:RECROMANCER_RETRIEVAL_LIST_SIZE = "20"
$env:RECROMANCER_TRIGRAM_THRESHOLD = "0.3"
uvicorn recromancer.bootstrap:app_factory --factory --host 127.0.0.1 --port 8000
```

List size is an integer from 1 to 200. The trigram threshold is a number from 0.0 to 1.0.

Back to vector mode, one command (then restart the API). Removing the variable would give hybrid, so set it:

```powershell
$env:RECROMANCER_RETRIEVAL_MODE = "vector"
```

## Use the ghost from Kiro

The MCP server lets Kiro (or any MCP client) ask the ghost from its own chat. It runs locally over stdio, opens no
port, and has two tools: `ask_priya` (a cited answer, or the fixed abstention) and `read_evidence` (the record behind a
source line). Every answered response ends with a note that it is an AI reconstruction from the recorded work, never
the person.

### 1. Install and prepare the data

Run from the repository root with the venv active. The `mcp` package is pinned to 2.3.0 in `backend/pyproject.toml`.

```powershell
pip install -e "backend[dev]"
docker compose up -d
```

From `backend/`, apply the migrations and ingest the Ledgerline bundle if you have not already (user commands; Kiro does
not run them because they load `.env`). The ingest command also downloads and warms the embedding model, so the first
`ask_priya` call is not slow:

```powershell
..\.venv\Scripts\python.exe -m recromancer.db.migrate
..\.venv\Scripts\python.exe -m recromancer.ingest_cli src\recromancer\ingest\fixtures\ledgerline
```

Keys and the database URL stay in the untracked `.env` at the repository root. The server finds that file from its own
location, because Kiro's `mcp.json` has no `cwd` field. With a wheel install (not editable) there is no `.env` next to
the code; set real environment variables instead.

### 2. Check that the server starts

From the repository root:

```powershell
.venv\Scripts\python.exe -m recromancer.mcp_cli
```

It prints nothing and waits for a client; stop it with Ctrl-C. A traceback or an immediate exit is the problem to fix.
Always start it with `-m`. Running `python backend\src\recromancer\mcp_cli.py` puts a folder with this project's own
`mcp` package first on the path and hides the MCP SDK.

### 3. Register it in Kiro

The workspace file `.kiro/settings/mcp.json` holds the entry. It has no key or secret and leaves `autoApprove` empty,
so Kiro asks before each call (`ask_priya` calls a paid model):

```json
{
  "mcpServers": {
    "recromancer": {
      "command": ".venv/Scripts/python.exe",
      "args": ["-m", "recromancer.mcp_cli"],
      "env": {},
      "disabled": false,
      "autoApprove": []
    }
  }
}
```

Save the file; Kiro reloads the server. In the MCP Servers panel, `recromancer` should show as connected with two tools.

### 4. Try it

In Kiro chat: "Use the recromancer tool to ask why the Redis cache was removed." Expect numbered answer lines, a
`Sources:` list (`[n] item_id (kind, author, date): quote`) and the reconstruction note. When the record is silent you
get the fixed abstention instead. To read a source, ask Kiro to call `read_evidence` with an item id from the list, for
example `pr-0142-remove-redis-cache`; it returns the title, author, date and up to 4000 characters of the body.

A failed call (database stopped, model unreachable) shows one fixed message and no stack trace.

### Troubleshooting

- **Command not found.** Kiro documents no working-directory field, so the relative `.venv/Scripts/python.exe` assumes
  Kiro starts servers in the workspace root. If it does not, put the entry in your user-level
  `~/.kiro/settings/mcp.json` with the absolute path to `.venv\Scripts\python.exe` instead.
- **`ModuleNotFoundError`.** The command points at the wrong interpreter. Use the venv where `pip install -e "backend[dev]"`
  ran.
- **No tools listed.** Run the check in step 2 and read the error.
- **First `ask_priya` takes over a minute.** The embedding model was cold; run the ingest command once (step 1).

## Bring your own ghost

To export one author's commits from a local git repository and ask that author questions, see
[BRING_YOUR_OWN_GHOST.md](BRING_YOUR_OWN_GHOST.md). The exporter is `scripts/git_to_bundle.py`.
