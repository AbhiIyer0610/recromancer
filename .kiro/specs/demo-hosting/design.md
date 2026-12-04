# Design Document

## Overview

Demo hosting adds deployment files only: a three-service Compose project (Postgres, API, Caddy) that serves the built frontend and proxies the API behind HTTPS and basic auth. Nothing under `backend/src` or `frontend/src` changes (Requirement 4.7).

Findings from reading the repo that shape the design:

- `Settings.from_env` forbids unknown `RECROMANCER_*` names. In production mode it requires `RECROMANCER_DATABASE_URL` to be set and not the dev default. With `DEMO_MODE=true` it needs no admin token. A missing Anthropic key is accepted by `Settings` (it fails per request), so only Compose enforces that key (Requirement 1.2).
- `load_dotenv` returns before opening any file when `RECROMANCER_PRODUCTION` is truthy, so the container never reads a `.env`.
- `recromancer.db.migrate` and `recromancer.ingest_cli` exit 1 on any failure and print one redacted stderr line. Success output of ingest is `items=<n> chunks=<n> unchanged=<n> absent=<n>`.
- `ledgerline_dir()` returns the packaged `recromancer/ingest/fixtures/ledgerline` directory. The wheel uses `packages = ["src/recromancer"]`, so hatch ships data files in that package (verify, Risk R7).
- `build_embedder` wraps `FastembedEmbedder(model_id, cache_dir, offline)`. `offline=true` passes `local_files_only=True`. Default model `BAAI/bge-small-en-v1.5`.
- The API is started with `uvicorn recromancer.bootstrap:app_factory --factory`. `/healthz` is liveness and `/readyz` checks the database only (5 s internal timeout).
- Frontend: `npm run build` runs `vite build`, output `frontend/dist`, default base `/`, lockfile present, no `.nvmrc` or `engines`. The dev proxy only covers `/api`.
- `.gitignore` has `.env.*` and `!.env.example`, which hides `.env.prod.example` (open item 1 of the requirements).

Product principle 4 holds: the real code path runs on the seeded bundle.

## Architecture

```mermaid
flowchart LR
  J[Judge browser] -->|80 redirect, 443| W[web: Caddy]
  W -->|/api/*, /healthz, /readyz| A[api: uvicorn :8000]
  W -->|everything else| S[(dist in /srv)]
  A --> D[(db: Postgres + pgvector)]
  A -->|HTTPS| C[Anthropic API]
```

Only `web` publishes host ports (80, 443). `api` and `db` are reachable on the Compose network only. Start order is `db` healthy, then `api` healthy, then `web`.

Decisions:

| Decision | Choice | Reason |
|---|---|---|
| Entrypoint and model-fetch location | `backend/docker/entrypoint.sh`, `backend/docker/fetch_model.py` | The API image context is `backend/`; files in `deploy/` would be outside it. |
| Web build context | Repo root with `deploy/web/Dockerfile.dockerignore` | The Caddyfile in `deploy/web` and the frontend in `frontend/` both need to be in one context. BuildKit (Compose v2 default) reads `<Dockerfile>.dockerignore` first. The ignore file is an allowlist, so `.env*`, `.git`, `.venv` and `node_modules` never enter the context. |
| Model download at build | `fetch_model.py` calls `build_embedder` with `Settings.from_env({...})` and embeds one string, once online and once with offline on | Uses the project's own adapter and model id default, needs no database URL or key, reads no `os.environ`, and proves the offline load (Requirement 2.2) at build time. |
| Memory limit key | `mem_limit` | Plain service key in the Compose spec; `docker inspect` `HostConfig.Memory` shows it (Risk R4). |
| Caddy tag | `caddy:2-alpine` (major pinned) | Stable v2 directives; alpine has BusyBox `wget`. |
| Node tag | `node:22-alpine` | Vite 8 needs a recent Node (Risk R6). |
| Postgres users | `recromancer` user and db, same as dev | Matches the dev image setup. |

Memory budget (host 4 GiB, limits sum 3072 MiB, under the 3584 MiB cap, leaving about 1 GiB for the OS and Docker):

| Service | `mem_limit` | Why |
|---|---|---|
| db | 768m | Small dataset, default `shared_buffers` 128 MB plus connections. |
| api | 2048m | Python, psycopg pool, onnxruntime plus a 130 MB model; the first-ask load and the ingest batch need headroom. |
| web | 256m | Caddy serving static files and proxying. |

## Components and Interfaces

New files (none under `backend/src` or `frontend/src`):

| Path | Purpose |
|---|---|
| `deploy/compose.prod.yml` | The Deploy_Stack |
| `deploy/.env.prod.example` | Env_Example |
| `deploy/web/Dockerfile` | Frontend build, then Caddy image |
| `deploy/web/Dockerfile.dockerignore` | Allowlist for the root-context web build |
| `deploy/web/Caddyfile` | HTTPS, auth, proxy, SPA, health listener |
| `backend/Dockerfile` | API image |
| `backend/.dockerignore` | Keeps secrets, venv, caches and tests out of the context |
| `backend/docker/entrypoint.sh` | Migrate, ingest, uvicorn (LF) |
| `backend/docker/fetch_model.py` | Build-time model download and offline check |
| `docs/DEPLOY.md` | Deploy_Guide |

Edited: `.gitignore`, `.gitattributes`. Proposed only, not applied: a `deploy/` line in `.kiro/steering/structure.md` (open item 2).

### deploy/compose.prod.yml

```yaml
name: recromancer-demo
services:
  db:
    image: pgvector/pgvector:pg16
    restart: unless-stopped
    mem_limit: 768m
    environment:
      POSTGRES_USER: recromancer
      POSTGRES_DB: recromancer
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U recromancer -d recromancer"]
      interval: 10s
      timeout: 5s
      retries: 5
  api:
    build:
      context: ../backend
    restart: unless-stopped
    mem_limit: 2048m
    environment:
      RECROMANCER_DATABASE_URL: postgresql://recromancer:${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}@db:5432/recromancer
      RECROMANCER_ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:?ANTHROPIC_API_KEY is required}
    depends_on:
      db:
        condition: service_healthy
    healthcheck:
      test:
        - CMD
        - python
        - -c
        - "import urllib.request as u; [u.urlopen('http://127.0.0.1:8000/' + p, timeout=4).read() for p in ('healthz', 'readyz')]"
      interval: 15s
      timeout: 10s
      retries: 3
      start_period: 150s
  web:
    build:
      context: ..
      dockerfile: deploy/web/Dockerfile
    restart: unless-stopped
    mem_limit: 256m
    ports:
      - "80:80"
      - "443:443"
      - "443:443/udp"
    environment:
      DEMO_HOST: ${DEMO_HOST:?DEMO_HOST is required}
      BASIC_AUTH_HASH: ${BASIC_AUTH_HASH:?BASIC_AUTH_HASH is required}
    volumes:
      - caddy_data:/data
      - caddy_config:/config
    depends_on:
      api:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8081/"]
      interval: 15s
      timeout: 5s
      retries: 3
volumes:
  pgdata:
  caddy_data:
  caddy_config:
```

Notes:

- `${VAR:?msg}` makes Compose fail at parse time when the variable is unset or empty, before any container starts (1.2). The password sits in two services, so one check covers both; `ANTHROPIC_API_KEY`, `DEMO_HOST` and `BASIC_AUTH_HASH` each appear once.
- `443/udp` is for HTTP/3. It is still port 443, so it counts toward "exactly 80 and 443".
- Compose project `name: recromancer-demo` keeps volumes apart from the dev project `recromancer`.
- The API healthcheck uses `urllib`, which raises on a 503 from `/readyz`, so a stopped db makes it fail. Worst case per run is 8 s, under the 10 s timeout. Unhealthy after 3 failures at 15 s, about 45 s plus the run time, which is inside 5 intervals (1.8).
- `RECROMANCER_DATABASE_URL` is visible in `docker inspect` of the container. That is inherent to env-based config and is not a build or log leak.

### deploy/.env.prod.example

```
# Copy to deploy/.env.prod on the server. Never commit deploy/.env.prod.
ANTHROPIC_API_KEY=
# Letters and digits only: the value is placed inside the database URL.
POSTGRES_PASSWORD=
# Example: 203-0-113-7.sslip.io
DEMO_HOST=
# Output of: docker run --rm caddy:2-alpine caddy hash-password
# Write it in single quotes so Compose does not interpolate the $ characters.
BASIC_AUTH_HASH=
```

### deploy/web/Dockerfile

```dockerfile
FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM caddy:2-alpine
COPY deploy/web/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
```

### deploy/web/Dockerfile.dockerignore

```
*
!frontend
!deploy/web/Caddyfile
frontend/node_modules
frontend/dist
**/.env*
```

Later lines override earlier ones, so the exclusions after the allowlist win.

### deploy/web/Caddyfile

```
{
	admin off
}

{$DEMO_HOST} {
	basic_auth {
		judge {$BASIC_AUTH_HASH}
	}

	handle /api/ask {
		request_body {
			max_size 8192
		}
		reverse_proxy api:8000 {
			flush_interval -1
		}
	}

	@api path /api /api/* /healthz /readyz
	handle @api {
		reverse_proxy api:8000 {
			flush_interval -1
		}
	}

	handle {
		root * /srv
		encode zstd gzip
		try_files {path} /index.html
		file_server
	}
}

http://:8081 {
	bind 127.0.0.1
	respond "ok" 200
}
```

Behavior:

- Caddy orders `basic_auth` before `handle`, so every public path returns 401 with `WWW-Authenticate: Basic` before any proxy or file access (3.3). `handle` blocks are mutually exclusive, so the more specific `/api/ask` block wins over `@api`, and `request_body` runs before `reverse_proxy` inside it (3.7). `max_size 8192` is a plain byte count, because the `KB` unit would be 8000 bytes (Risk R3).
- `flush_interval -1` disables response buffering so SSE from the ask route streams.
- Caddy redirects HTTP to HTTPS automatically for a named host, and redirects before the auth check (3.1). `{$DEMO_HOST}` gets a Let's Encrypt certificate; `localhost` gets the internal CA (3.2).
- The `http://:8081` site with `bind 127.0.0.1` answers only inside the container, needs no credentials and is not published (3.9). An explicit `http://` address is exempt from auto HTTPS.
- `/data` is the `caddy_data` volume, so a recreated container reuses certificates (3.8).
- `admin off` removes the admin endpoint; the config is not reloaded at runtime.

### backend/Dockerfile

```dockerfile
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    RECROMANCER_PRODUCTION=true \
    RECROMANCER_DEMO_MODE=true \
    RECROMANCER_EMBEDDING_OFFLINE=true \
    RECROMANCER_EMBEDDING_CACHE_DIR=/opt/models

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install .
COPY docker/fetch_model.py docker/entrypoint.sh /app/docker/
RUN mkdir -p /opt/models \
    && python /app/docker/fetch_model.py /opt/models \
    && useradd --system --uid 10001 --no-create-home app \
    && chown -R app:app /opt/models
USER app
EXPOSE 8000
ENTRYPOINT ["/bin/sh", "/app/docker/entrypoint.sh"]
```

- No `ARG` and no secret `ENV`. The build needs no `DATABASE_URL` or key because `fetch_model.py` builds its own `Settings` from a literal dict containing only the cache dir and the offline flag.
- `ENTRYPOINT` calls `/bin/sh` on the script, so a lost executable bit (Git on Windows) does not matter.
- The embedding cache dir is absolute (`/opt/models`), as `Settings` requires (2.3).
- `docker/` is copied after `pip install` so script edits do not reinstall dependencies.

### backend/docker/fetch_model.py

```python
"""Build-time step: download the embedding model, then prove it loads offline."""

import asyncio
import sys

from recromancer.bootstrap import build_embedder
from recromancer.config import Settings

CACHE_KEY = "RECROMANCER_EMBEDDING_CACHE_DIR"
OFFLINE_KEY = "RECROMANCER_EMBEDDING_OFFLINE"


def main(cache_dir: str) -> int:
    for offline in ("false", "true"):
        settings = Settings.from_env({CACHE_KEY: cache_dir, OFFLINE_KEY: offline})
        vectors = asyncio.run(build_embedder(settings).embed(["warm up"]))
        if len(vectors) != 1:
            return 1
    print("embedding model ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
```

### backend/docker/entrypoint.sh

```sh
#!/bin/sh
set -eu
python -m recromancer.db.migrate
bundle="$(python -c 'from recromancer.ingest_cli import ledgerline_dir; print(ledgerline_dir())')"
python -m recromancer.ingest_cli "$bundle"
exec uvicorn recromancer.bootstrap:app_factory --factory --host 0.0.0.0 --port 8000
```

`set -e` stops at the first failing step and the script exits with that step's status (2.5). Migrate runs first, so a bad variable (unknown name, relative cache dir) fails there before uvicorn (2.7). The script echoes no environment. Ingest is idempotent: a second run prints `chunks=0` (2.6, checked in L8).

### backend/.dockerignore

```
.env*
.venv
**/__pycache__
.hypothesis
.coverage
.pytest_cache
.mypy_cache
.ruff_cache
.import_linter_cache
*.egg-info
tests
```

### Repository edits

`.gitignore`, after `!.env.example`:

```
!.env.prod.example
!deploy/.env.prod.example
deploy/.env.prod
```

`.gitattributes`, appended:

```
*.sh text eol=lf
Dockerfile text eol=lf
Caddyfile text eol=lf
```

### docs/DEPLOY.md outline

Sections in order, each with copy-pasteable bash and placeholders only (5.1 to 5.8): prerequisites and DNS (sslip.io name must resolve to the server IP before first start, 5.7); install Docker; clone; create `deploy/.env.prod` with the `caddy hash-password` command for user `judge` and `BASIC_AUTH_HASH='<hash>'` in single quotes (5.2); open ports 80 and 443; Start_Command; logs (`docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod logs <db|api|web>`, 5.4); smoke checks with `curl -u judge:<password>` and expected HTTP 200 each: `GET /readyz`, `POST /api/ask` with a JSON body (first ask is slow while the embedding model loads, 5.6), `GET /api/evidence/pr-0142-remove-redis-cache` (5.5, 5.8). The guide never runs `docker compose config` against the real env file.

## Data Models

Prod_Env_File variables (all required, non-empty):

| Variable | Used by | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY` | api as `RECROMANCER_ANTHROPIC_API_KEY` | Secret |
| `POSTGRES_PASSWORD` | db, and the api database URL | Alphanumeric only |
| `DEMO_HOST` | web Caddyfile site address | DNS name |
| `BASIC_AUTH_HASH` | web Caddyfile `basic_auth` | bcrypt, single-quoted in the file |

Image-set variables (every one is a `Settings` field, 2.3): `RECROMANCER_PRODUCTION`, `RECROMANCER_DEMO_MODE`, `RECROMANCER_EMBEDDING_OFFLINE`, `RECROMANCER_EMBEDDING_CACHE_DIR`. Compose adds `RECROMANCER_DATABASE_URL` and `RECROMANCER_ANTHROPIC_API_KEY`. Other settings keep their defaults.

Volumes: `pgdata` (Postgres data), `caddy_data` (certificates), `caddy_config`.

## Error Handling

| Failure | Result |
|---|---|
| Required variable empty or unset | `docker compose up` exits non-zero at parse time, naming the variable; no container starts. |
| Db not healthy | `api` waits (`service_healthy`); it does not start. |
| Migrate, ingest or settings failure | Entrypoint exits with that step's code; the container stops and `restart: unless-stopped` retries it. Logs show one redacted line. |
| Db stops while running | `/readyz` returns 503, the api healthcheck fails, `docker compose ps` shows unhealthy within about 45 s. |
| Bad or missing credentials | Caddy 401 with a basic challenge; nothing reaches the api. |
| `/api/ask` body over 8192 bytes | Caddy 413 (verify, R3). |
| Cannot get a certificate (DNS wrong, rate limit) | Caddy logs the ACME error; HTTPS fails and port 80 does not redirect to a working site. Handled in the guide's DNS prerequisite. |
| Docker or Anthropic outage | Ask returns the app's own error; the stack stays up. |

## Testing Strategy

Property-based testing does not apply: the feature is container and proxy configuration with no pure function to quantify over. Checks are example-based and run against built images. Caddy and Compose behaviors are verified by running them, not assumed.

Rules for every local check (PowerShell 5.1): one command per call, each under 60 s; builds run as `Start-Job` writing to a log in `$env:TEMP`, polled until done. Dummy secrets are process environment variables (`$env:ANTHROPIC_API_KEY='dummy-key-0123456789'`). `deploy/.env.prod` is never read, referenced or created locally, and no real key is used. Compose commands pass `--env-file deploy/.env.prod.example` and rely on the process environment for values. Local runs use project name `-p recromancer-demo-check` and end with `down -v`.

| Id | Check |
|---|---|
| L1 | `docker compose config` with dummy values exits 0; confirm `ports` appear only on web, `mem_limit` sum, healthcheck fields, `restart`. |
| L2 | For each of the four variables, set it empty (others dummy): `config` exits non-zero and names it. |
| L3 | Build web. Run it with `DEMO_HOST=localhost`, a hash from `caddy hash-password --plaintext dummy`, a stub on alias `api` (`caddy:2-alpine caddy respond --listen :8000 --status 200 --body ok`), ports 8080 and 8443 mapped to 80 and 443. Check: HTTP redirect has `Location` https; no auth gives 401 plus `WWW-Authenticate`; `judge:dummy` gives 200 on `/`, `/readyz`, `/unknown-path` (index.html); wrong user or password 401; `/api/ask` with 8192 bytes passes (stub 200) and 8193 bytes gives 413; port 8081 is unpublished and `docker exec ... wget 127.0.0.1:8081` returns 200. |
| L4 | Build api (Start-Job, several minutes; includes the model download and offline proof). |
| L5 | `docker run --rm --entrypoint id <img> -u` is 10001; `docker history --no-trunc` and build log contain no dummy secret; `/opt/models` is non-empty; `docker run` with dummy variables and `python -c "from recromancer.config import Settings; Settings.from_env()"` exits 0 (2.3). |
| L6 | `git check-ignore -v deploy/.env.prod` reports a rule; `deploy/.env.prod.example` reports none (exit 1); `git check-attr text eol` shows `text` and `lf` for `x.sh`, `Dockerfile`; Env_Example has four empty `NAME=` lines and no value. |
| L7 | Entrypoint fail paths: with an unreachable database, with `RECROMANCER_BOGUS=1`, with a relative cache dir, the container exits non-zero and uvicorn never starts (2.5, 2.7). |
| L8 | `docker compose up -d --build` of the full stack with dummy values and `DEMO_HOST=localhost` (or `db api` only if 80/443 are busy): all healthy; logs show a second ingest `chunks=0` (restart the api container); `docker logs` holds no dummy secret (2.9); stop db and see api unhealthy within 5 intervals (1.8). Needs no real key because no ask is sent. |
| L9 | Read `docs/DEPLOY.md`: order, placeholders only, single-quoted hash, one logs command per service, smoke checks with expected 200. |
| M1 (MANUAL, on the server) | Real certificate issuance on the sslip.io host, HTTP redirect on the public name, the 180 s healthy bound, `POST /api/ask` with the real key, certificate reuse after recreate (3.8), memory limits under real load. |

Cannot be validated locally: real ACME issuance, sslip.io resolution, Let's Encrypt limits, the 180 s bound on a 2 vCPU host, and a real Claude answer.

Concurrent-edit rule: image builds copy `backend/src` and `frontend/src`, which other chats edit. On a Python or TypeScript build error inside those folders, do not fix it. Wait 2 minutes, retry once, then report the exact error and continue with the other checks.

## Risks to Verify

Each fact below comes from memory and is checked by the named step.

| Id | Risk | Verified by |
|---|---|---|
| R1 | Caddy directive is `basic_auth` and takes `judge <bcrypt>`; `caddy hash-password` prints a bcrypt hash | L3 |
| R2 | `{$BASIC_AUTH_HASH}` substitution keeps the `$` characters intact | L3 |
| R3 | `request_body { max_size 8192 }` accepts exactly 8192 bytes and returns 413 above, before the proxy | L3 |
| R4 | Compose v2 honours `mem_limit` without swarm | L1, L8 (`docker inspect`) |
| R5 | BuildKit reads `deploy/web/Dockerfile.dockerignore` for a root context | L3 (build context size; check no `frontend/node_modules` upload) |
| R6 | Node 22 satisfies Vite 8; `npm ci` works with the lockfile | L3 build |
| R7 | Hatch includes `ingest/fixtures/ledgerline` in the non-editable wheel, and `ledgerline_dir()` resolves | L4, L8 |
| R8 | fastembed cache layout under `/opt/models` loads with `local_files_only` as a non-root user | L4 (build-time offline pass), L8 |
| R9 | Single-quoted `$` hash in `--env-file` is taken literally, and Compose does not re-interpolate the substituted value | L1 with a dummy hash containing `$2a$` (compare `config` output to the input) |
| R10 | `caddy:2-alpine` tag exists with BusyBox `wget` and `caddy respond` | L3 |
| R11 | `flush_interval -1` and `http://:8081` with `bind` behave as described | L3 |
| R12 | sslip.io availability and Let's Encrypt limits for a shared domain | M1 |
| R13 | `docker compose up` exit and message for `${VAR:?}` | L2 |

## Traceability

| Criterion | Design section | Check |
|---|---|---|
| 1.1 | compose.prod.yml, start order | L8 local, M1 for 180 s |
| 1.2 | compose `${VAR:?}` | L2 |
| 1.3 | db service volume, no ports | L1, `docker inspect` in L8 |
| 1.4 | api no ports | L1 |
| 1.5 | web ports 80, 443 only | L1 |
| 1.6 | `restart`, `mem_limit`, budget table | L1, L8 |
| 1.7 | healthchecks | L1 |
| 1.8 | api healthcheck | L8 |
| 1.9 | `depends_on` | L1 |
| 2.1 | backend/Dockerfile | L5 |
| 2.2 | fetch_model.py | L4, L5 |
| 2.3 | Dockerfile ENV, Data Models | L5 |
| 2.4 | entrypoint.sh | L8 |
| 2.5 | entrypoint `set -e` | L7 |
| 2.6 | idempotent ingest | L8 |
| 2.7 | migrate first | L7 |
| 2.8 | no ARG or secret ENV | L5 |
| 2.9 | redacting logs, no env echo | L8 |
| 3.1 | Caddy auto redirect | L3 |
| 3.2 | Caddy ACME / internal CA | L3 local, M1 real |
| 3.3 | `basic_auth` before `handle` | L3 |
| 3.4 | `judge` plus hash | L3 |
| 3.5 | `@api` proxy | L3 |
| 3.6 | SPA `try_files` | L3 |
| 3.7 | `request_body` | L3 |
| 3.8 | `caddy_data` volume | M1 |
| 3.9 | `http://:8081` listener | L3 |
| 4.1 | Env_Example | L6 |
| 4.2, 4.3 | `.gitignore` edits | L6 |
| 4.4 | `.gitattributes` edits | L6 |
| 4.5, 4.6 | Testing rules | L1, L2 (never `.env.prod`) |
| 4.7 | File list | review of created files |
| 5.1 to 5.8 | DEPLOY.md outline | L9, M1 |

## Open Questions

1. `docs/DEPLOY.md` and `deploy/` are not in `structure.md`. Proposed line: `deploy/  compose.prod.yml, web/ (Caddy and frontend build), .env.prod.example`. Not applied.
2. Requirement 1.1 and the guide say `web` is healthy within 180 s. Because `web` waits for a healthy `api`, a slow first ingest delays `web`. `start_period: 150s` is a proposal (R12 and M1).
3. Requirement 3.7 limits only `/api/ask`. Other `/api/*` routes are unlimited in size. Say so if you want a global limit.
4. Requirement 1.2 says `up` starts no container on a missing variable. The check proves this for Compose parse errors; it does not cover a variable that is non-empty but invalid (for example a malformed hash), which Caddy rejects at start.
