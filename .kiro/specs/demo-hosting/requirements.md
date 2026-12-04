# Requirements Document

## Introduction

Demo hosting lets a hackathon judge open one HTTPS URL, pass a password prompt, and use the full Recromancer app. On a fresh 2 vCPU / 4 GB Ubuntu VPS with Docker, one compose command starts the whole stack. The feature adds only deployment files. It changes nothing under `backend/src` or `frontend/src`, and it runs the real code path with the seeded Ledgerline bundle (product principle 4).

## Glossary

- **Deploy_Stack**: The three-service Compose project defined in `deploy/compose.prod.yml`.
- **Start_Command**: `docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod up -d --build`.
- **Db_Service**: The Postgres service (`db`) using the same `pgvector/pgvector` image tag as the dev `docker-compose.yml`.
- **Api_Service**: The service (`api`) built from `backend/Dockerfile` that runs the FastAPI app with uvicorn.
- **Web_Service**: The service (`web`) built from a multi-stage Dockerfile that builds the frontend and runs Caddy.
- **Entrypoint**: The LF-ended shell script in the Api_Service image that starts the Api_Service process.
- **Prod_Env_File**: `deploy/.env.prod`, which exists only on the server and holds the real secrets.
- **Env_Example**: `deploy/.env.prod.example`, the committed file with empty values.
- **Required_Variable**: One of the Prod_Env_File variables that must be non-empty: Anthropic key, database password, demo host, basic-auth hash.
- **Demo_Host**: The DNS name served over HTTPS, for example `<ip-with-dashes>.sslip.io`.
- **Health_Listener**: A Web_Service listener on an internal port that is never published to the host.
- **Deploy_Guide**: `docs/DEPLOY.md`.
- **Smoke_Check**: A `curl` command in the Deploy_Guide that proves one part of the running stack.

## Requirements

### Requirement 1: One-command stack

**User Story:** As an operator, I want one compose command to start the whole stack, so that a fresh VPS serves the demo without manual wiring.

#### Acceptance Criteria

1. WHEN the operator runs the Start_Command on a host with Docker, THE Deploy_Stack SHALL start db, api and web, and within 180 seconds `docker compose ps` SHALL list all three running and healthy (180 s is a proposal to verify on the server, MANUAL).
2. IF a Required_Variable is empty or unset, THEN THE Deploy_Stack SHALL exit `docker compose up` non-zero, start no container, and name the missing variable (check: `docker compose config` once per variable).
3. THE Db_Service SHALL mount a named volume at its data directory and publish no host port (check: compose config; `docker inspect` PortBindings empty).
4. THE Api_Service SHALL publish no host port.
5. THE Web_Service SHALL be the only service with host ports, exactly 80 and 443.
6. THE Deploy_Stack SHALL set `restart: unless-stopped` and a memory limit above 0 on every service, with limits summing to at most 3584 MiB (check: `docker inspect` HostConfig.Memory).
7. THE Deploy_Stack SHALL define a healthcheck on every service with interval at most 30 s, timeout at most 10 s and 3 to 5 retries.
8. THE Api_Service healthcheck SHALL pass only if both `/healthz` and `/readyz` succeed within the timeout, and stopping the Db_Service SHALL make the Api_Service unhealthy within 5 intervals.
9. WHILE the Db_Service is not healthy, THE Api_Service SHALL not start (check: `depends_on` condition `service_healthy`).

### Requirement 2: Self-preparing API image

**User Story:** As an operator, I want the API image to prepare itself, so that the app answers with seeded data right after start.

#### Acceptance Criteria

1. THE Api_Service image SHALL be built from `python:3.11-slim` and run as a non-root user (check: `id -u` is not 0).
2. WHEN the Api_Service image is built, THE build SHALL download the fastembed model into the absolute directory named by `RECROMANCER_EMBEDDING_CACHE_DIR`, and the model SHALL be usable with `RECROMANCER_EMBEDDING_OFFLINE=true` and no network.
3. THE Api_Service image SHALL set `RECROMANCER_PRODUCTION=true`, `RECROMANCER_DEMO_MODE=true`, `RECROMANCER_EMBEDDING_OFFLINE=true` and an absolute `RECROMANCER_EMBEDDING_CACHE_DIR`, and `Settings.from_env` SHALL accept every `RECROMANCER_*` variable the image sets (check: `docker run` with dummy values exits 0).
4. WHEN the Api_Service container starts, THE Entrypoint SHALL run, in order, `python -m recromancer.db.migrate`, `python -m recromancer.ingest_cli` on the packaged Ledgerline bundle, then uvicorn on `0.0.0.0:8000`.
5. IF a step before uvicorn fails, THEN THE Entrypoint SHALL skip the later steps, not start uvicorn, and exit with that step's non-zero exit code.
6. WHEN the Entrypoint runs the Ledgerline ingest a second time on unchanged data, THE ingest SHALL print `chunks=0` and exit 0.
7. IF `Settings.from_env` rejects an unknown variable or a relative cache directory, THEN THE Entrypoint SHALL exit non-zero before starting uvicorn.
8. THE Api_Service image SHALL contain no secret value in build arguments, image layers or build output (check: `docker history --no-trunc` and build output with dummy secrets).
9. THE Api_Service SHALL write no secret value to the container log (check: `docker logs` with dummy secrets contains none).

### Requirement 3: HTTPS and password gate

**User Story:** As a judge, I want the site behind HTTPS and a password, so that only invited people can use the demo and spend API credit.

#### Acceptance Criteria

1. WHEN a request arrives over HTTP on the Demo_Host, THE Web_Service SHALL redirect it to HTTPS on the same host and path before any credential check.
2. THE Web_Service SHALL obtain a certificate for the Demo_Host automatically so that the TLS handshake completes (for `localhost`, Caddy's internal CA).
3. IF a request to any public path has no or invalid credentials, THEN THE Web_Service SHALL respond 401 with a basic `WWW-Authenticate` challenge, forward nothing to the Api_Service and return no frontend content.
4. THE Web_Service SHALL authenticate the user `judge` with the password matching the bcrypt hash in the basic-auth Required_Variable, and treat any other pair as invalid.
5. WHEN an authenticated request path is `/api`, starts with `/api/`, or is `/healthz` or `/readyz`, THE Web_Service SHALL forward it to `api:8000` on the same origin and return the status and body unchanged.
6. WHEN an authenticated request path matches none of the paths in criterion 5, THE Web_Service SHALL serve the built frontend, and an unknown path SHALL return `index.html` with status 200.
7. IF a request to `/api/ask` has a body larger than 8,192 bytes, THEN THE Web_Service SHALL respond 413 and not forward it; a body of 8,192 bytes or fewer SHALL be forwarded.
8. THE Web_Service SHALL keep certificate storage in a named volume, and a recreated container SHALL reuse the certificate.
9. THE Health_Listener SHALL answer 200 without credentials and SHALL not be published on any host port, while the public port still answers 401 to unauthenticated requests.

### Requirement 4: Secrets and repository hygiene

**User Story:** As a maintainer, I want secrets kept out of the repository and deployment files safe on Windows, so that nothing leaks and scripts run on Linux.

#### Acceptance Criteria

1. THE Env_Example SHALL list every Required_Variable as `NAME=` with an empty value and contain no non-empty secret value.
2. THE repository `.gitignore` SHALL ignore the Prod_Env_File (check: `git check-ignore -v deploy/.env.prod` reports a rule).
3. THE repository `.gitignore` SHALL not ignore the Env_Example (check: `git check-ignore -v deploy/.env.prod.example` reports none, exit 1).
4. THE repository `.gitattributes` SHALL set `text` and `eol=lf` for `*.sh` and `Dockerfile` files (check: `git check-attr text eol`).
5. WHEN `docker compose config` is validated, THE validation SHALL use only the Env_Example plus dummy values and exit 0.
6. IF a validation references the Prod_Env_File, THEN THE validation SHALL count as failed, because `config` prints interpolated values.
7. THE spec tasks SHALL write no file under `backend/src` or `frontend/src` (check: list the files this spec created or edited; `git diff --stat` is not conclusive because two other chats edit those folders concurrently).

### Requirement 5: Operator guide and smoke checks

**User Story:** As an operator, I want exact server steps and smoke commands, so that I can deploy and verify without guessing.

#### Acceptance Criteria

1. THE Deploy_Guide SHALL give copy-pasteable bash for a fresh Ubuntu server, in execution order: install Docker, clone the repository, create the Prod_Env_File, open ports 80 and 443, start the stack.
2. THE Deploy_Guide SHALL show `docker run --rm caddy:<tag> caddy hash-password` for the user `judge`, and the Prod_Env_File line with the hash in single quotes so that Compose does not interpolate `$`.
3. THE Deploy_Guide SHALL use placeholders only, with no real secret, key or hash.
4. THE Deploy_Guide SHALL give one `docker compose logs` command per service.
5. THE Deploy_Guide SHALL give Smoke_Checks with basic auth for `judge` over HTTPS: `GET /readyz`, one `POST /api/ask` with a JSON body, and `GET /api/evidence/pr-0142-remove-redis-cache`.
6. THE Deploy_Guide SHALL state next to the ask command that the first ask is slow because the embedding model loads.
7. THE Deploy_Guide SHALL state, before the Start_Command, that the Demo_Host `<ip-with-dashes>.sslip.io` must resolve to the server's public IP before the first start.
8. THE Deploy_Guide SHALL state the expected result, HTTP 200, for each Smoke_Check.

## Decisions and Open Questions

Decisions:

- Three services; the Db_Service reuses the dev image tag `pgvector/pgvector:pg16`.
- Same-origin proxy through Caddy, so no CORS change (the frontend calls relative `/api/ask` and `/api/evidence/{id}`). Caddy also proxies `/healthz` and `/readyz` (behind basic auth), so the `/readyz` Smoke_Check does not reach the SPA fallback.
- Compose `${VAR:?}` syntax makes Required_Variables fail closed (1.2).
- **Env file (user decision):** the Start_Command adds `--env-file deploy/.env.prod`. This deviates from the brief's command, because with `-f deploy/compose.prod.yml` Compose otherwise reads `deploy/.env`.
- **Production plus demo mode (user decision):** `RECROMANCER_PRODUCTION=true` with `RECROMANCER_DEMO_MODE=true`, which is seeded Ledgerline data on the real code path. `Settings` allows this combination, so no `backend/src` change is needed.
- **Body limit (user decision, supersedes the brief's 4 KB):** 8 KB (8,192 bytes) on `/api/ask`. A 1000-character question (`MAX_QUESTION_LENGTH`) with `\uXXXX` JSON escapes reaches about 6 KB.
- **Web healthcheck (user decision):** an internal unauthenticated Health_Listener on a port never published (3.9), because basic auth covers the public port.
- **Api healthcheck tool (design note):** `python:3.11-slim` has no `curl`, so the check uses Python `urllib`. The Caddy alpine image has BusyBox `wget`.
- `/readyz` checks only database reachability. The ingest and model guarantees come from the Entrypoint ordering (2.4, 2.5).
- Unknown `RECROMANCER_*` variables are rejected by `Settings.from_env`, so the compose `environment` block uses only names present in `config.py` (2.3, 2.7).
- Database passwords are alphanumeric only, because the database URL is built from the password; the Env_Example documents this.
- `*.sh` and `Dockerfile` get `text eol=lf` (4.4); a `Caddyfile` rule is optional.

Open items:

1. **`.gitignore` hides the Env_Example.** The root rule `.env.*` also matches `.env.prod.example`. Add `!deploy/.env.prod.example` and `!.env.prod.example`, and an explicit `deploy/.env.prod` line (4.2, 4.3).
2. **`structure.md` needs a `deploy/` line** (plus `backend/Dockerfile` and `docs/DEPLOY.md`). Proposed, not applied: that file is outside this spec's allowed paths.
3. **180 s healthy bound (1.1).** The first start runs migrate and ingest with the real embedder on 2 vCPU. The number is a proposal to verify on the server (MANUAL).
4. **Facts from memory to verify (risks):**
   - Caddy directive `basic_auth` (older `basicauth` is deprecated), the bcrypt hash format and `caddy hash-password`.
   - `request_body { max_size }` syntax and its 413 behavior.
   - `mem_limit` versus `deploy.resources.limits.memory` under Compose v2 without swarm.
   - Node version required by Vite 8.
   - sslip.io availability and Let's Encrypt rate limits for shared domains.
   - Packaging of `recromancer/ingest/fixtures/ledgerline` in a non-editable install (the Entrypoint may use `ledgerline_dir()`).
   - `HF_HUB_OFFLINE` and `FASTEMBED_CACHE_PATH` interactions with the build-time model download.
   - Single-quoted bcrypt hash surviving Compose interpolation (verify with dummy values).
