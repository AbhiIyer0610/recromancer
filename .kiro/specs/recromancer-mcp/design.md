# Design Document: Recromancer MCP

## Overview

Two tools over stdio, built on the official Python MCP SDK, on top of the existing `AskService` and
`EvidenceStore`. Three new source modules and one bootstrap function:

```
backend/src/recromancer/
  mcp/__init__.py   unchanged, imports nothing
  mcp/tools.py      NEW. SDK-free. Validation, pure formatters, Ghost_Tools (async).
  mcp/server.py     NEW. The only module that imports the SDK. build_server(tools) -> MCPServer.
  mcp_cli.py        NEW. Entry point beside ingest_cli. main(), serve().
  bootstrap.py      EDIT. + ghost_tools(settings, *, clock) context manager.
.kiro/settings/mcp.json   NEW (task 8). Kiro entry, no secrets.
```

Request flow: Kiro -> stdio -> `MCPServer` -> `Ghost_Tools.ask_priya` -> `AskService.ask` (embed, search,
model, verify) -> `format_answer` -> text. `read_evidence` -> `EvidenceStore.get_item` -> `format_evidence`.

## Decisions

1. **SDK line: 2.x, `mcp==2.3.0`, exact pin.** 2.3.0 is the latest stable release; 1.30.0 is the
   maintenance line. 2.x is young (2.0.0 on 2026-07-28, 2.3.0 on 2026-10-02) and renamed its public
   API (`FastMCP` is now `MCPServer`), so an exact pin is safer than a range. Rejected: `mcp<2` (1.x
   is maintenance only; the request asked for the current version).
2. **Optional extra, not a base dependency.** `mcp` pulls in starlette, sse-starlette, pyjwt[crypto],
   opentelemetry-api, jsonschema, httpx2 and (Windows) pywin32. The API deploy does not need them.
   `bootstrap` imports only `mcp/tools.py` (SDK-free), so the API starts without the extra. The `dev`
   extra repeats the pin so `pip install -e "backend[dev]"` still installs everything; a test keeps the
   two pins equal.
3. **Tools are `async def`** and call the async services directly. SDK sync tools run in a worker
   thread, which would force a nested event loop for `AskService.ask`.
4. **Both failure kinds raise `ToolError` with a fixed text** (user decision 2026-12-04, closes Q1). The
   SDK result has `is_error=True` and the text `Error executing tool <name>: <fixed message>`, so the client
   sees the error flag. `GhostTools` raises `ToolFailure(FRIENDLY_FAILURE_MESSAGE)` for collaborator
   failures and `ToolInputError(<fixed validation text>)` for bad input; `server.py` converts both to `ToolError`.
   Every answered response ends with the fixed Reconstruction_Label line (user decision, closes Q3).
5. **Raw exception text never leaves.** `Ghost_Tools` catches `Exception` (not `BaseException`, so
   cancellation passes) and maps it to the Friendly_Failure. This also keeps the SDK from logging a
   traceback that could hold question text (the SDK logs unexpected tool exceptions with the traceback).
6. **`MCPServer` runs `logging.basicConfig` when constructed**, and basicConfig does nothing if the root
   logger already has a handler. The Entry_Point therefore calls `configure_logging(stream=sys.stderr)`
   first, then builds the server.
7. **Name shadowing.** The package `recromancer.mcp` and the SDK `mcp` share a name. Absolute imports keep
   them apart, but `python recromancer/mcp_cli.py` would put `src/recromancer` first on `sys.path` and
   `import mcp` would then find our package. The Kiro entry and all docs use `python -m recromancer.mcp_cli`;
   a test asserts `mcp.__file__` is outside `recromancer/`.
8. **Not a provider SDK.** tech.md forbids provider SDKs and HTTP clients outside adapters. The MCP SDK
   is a delivery framework like FastAPI, confined to `mcp/server.py` by contract C9. Recorded under Q2.
9. **No new settings.** The bundle id comes from `settings.chat_bundle_id`; limits are constants.

## Verified facts (lookups on 2026-12-04, read-only)

Content below is paraphrased from the cited pages.

| Fact | Source |
|---|---|
| Package `mcp`, latest stable 2.3.0 (uploaded 2026-10-02); 1.30.0 (2026-09-07) is the last 1.x; `requires_python >=3.10` in metadata, docs say 3.11+ | [PyPI JSON](https://pypi.org/pypi/mcp/json), [SDK home](https://py.sdk.modelcontextprotocol.io/) |
| `mcp` 2.3.0 depends on `mcp-types==2.3.0`, `httpx2>=2.10.0`, `pydantic>=2.12.0`, `anyio>=4.9`, starlette, uvicorn, sse-starlette, `pyjwt[crypto]`, jsonschema, opentelemetry-api, python-multipart, typing-extensions, typing-inspection, and `pywin32>=311` on Windows. The project already pins `pydantic>=2.14`, `anyio>=4.16` and `httpx2` (dev) | PyPI JSON |
| v2 high-level server: `from mcp.server import MCPServer`; `MCPServer("name")`; `@mcp.tool()`; `mcp.run()` | [What's new](https://py.sdk.modelcontextprotocol.io/whats-new/), [Running](https://py.sdk.modelcontextprotocol.io/run/) |
| `run()` with no argument serves stdio. Transport options go to `run()`, not the constructor. `log_level=` is a constructor argument passed to `logging.basicConfig()` | [Running](https://py.sdk.modelcontextprotocol.io/run/) |
| While serving, the SDK moves the wire to a private descriptor and diverts output flushed to stdout to stderr. Output flushed before serving starts, or a print buffered until exit, can still reach the wire | [Running](https://py.sdk.modelcontextprotocol.io/run/), [Logging](https://py.sdk.modelcontextprotocol.io/handlers/logging/) |
| Logging goes through the standard library to stderr; a logging configuration made before the server is built wins | [Logging](https://py.sdk.modelcontextprotocol.io/handlers/logging/) |
| `ToolError` (`mcp.server.mcpserver.exceptions`) gives `is_error=True` with the text `Error executing tool <name>: <message>`. Any other exception gives `is_error=True` with only `Error executing tool <name>`, traceback to the server log. Returned strings are never errors. Bad argument types are rejected against the input schema before the function runs | [Handling errors](https://py.sdk.modelcontextprotocol.io/servers/handling-errors/) |
| In-memory testing: `async with Client(mcp, raise_exceptions=True) as c: await c.call_tool(name, args)`; results expose `is_error`, `content[0].text`, `structured_content`; tests use the `anyio` marker and an `anyio_backend` fixture | [Testing](https://py.sdk.modelcontextprotocol.io/get-started/testing/) |
| A host launches the server as a subprocess and speaks over its stdin and stdout; relative paths and a missing PATH entry are the usual failures | [Connect to a real host](https://py.sdk.modelcontextprotocol.io/get-started/real-host/) |
| Kiro `mcp.json` stdio fields: `command` (required), `args`, `env`, `disabled`, `autoApprove`, `disabledTools`. No `cwd`. `${VAR}` expansion needs approval in settings. Workspace file `.kiro/settings/mcp.json` overrides the user file; saving reloads the server | [Kiro MCP configuration](https://kiro.dev/docs/mcp/configuration/) |

## Risks (not yet verified, each checked by the task named)

| Risk | Checked in |
|---|---|
| `@mcp.tool(name=..., description=...)` keyword names, `MCPServer(instructions=...)`, `from mcp import Client`, `Client(server)` accepting a built server | Task 2 |
| `mcp` ships type information that passes `mypy --strict`; the dev install resolves on Windows with binary wheels only (pywin32, cryptography) and `pip check` is clean | Task 2 |
| `mcp.__file__` resolves to site-packages, not `recromancer/mcp` | Task 2 |
| Schema rejection of a non-string argument does not echo the argument | **Verified false on 2026-12-04 (task 2.1):** with `str` parameters the SDK result text contains `input_value=<the value>`. Fallback applied: both tool parameters are typed `object` and validated in `tools.py`; the facts test proves the `object` form does not echo |
| `logging.basicConfig` inside `MCPServer(...)` is a no-op after `configure_logging` | Task 2 |
| import-linter: `a \| b` siblings are independent; the external name `mcp` is not confused with `recromancer.mcp`; a submodule such as `recromancer.mcp.tools` is accepted as a `source_modules` entry | Task 6 |
| The SDK writes UTF-8 and `\n` on Windows pipes without `PYTHONUTF8`; non-ASCII evidence text survives | **Verified 2026-12-04 (task 7.1):** UTF-8 and non-ASCII text (accents, CJK, emoji) round-trip without `PYTHONUTF8`; line endings are CRLF on Windows (SDK text-mode pipe), so the test accepts CR only inside CRLF |
| EOF on stdin does not cancel an in-flight call before it answers (affects the raw test, not the server) | Task 7 |
| Kiro starts `command` with the workspace root as working directory, so `.venv/Scripts/python.exe` resolves | Task 8 (manual); fallback: absolute path in the user-level `~/.kiro/settings/mcp.json`, documented in DEV_SETUP |
| First `ask_priya` call loads the embedding model (over 60 seconds on a cold cache) and may exceed the client timeout | Task 8 (manual); DEV_SETUP tells the user to warm it with the ingest command first |
| The SDK loop on Windows (Proactor) works with `anyio.to_thread` store calls | Task 8 (manual, `read_evidence` against the real database) |

## Module design

### `mcp/tools.py` (SDK-free)

Constants (ASCII only): `MAX_QUESTION_LENGTH = 1000`, `MIN_QUESTION_LENGTH = 1`, `MAX_BODY_CHARS = 4000`,
`ITEM_ID_PATTERN` (same regex as the API, used with `fullmatch`), `TIMESTAMP_FORMAT`,
`INVALID_QUESTION_MESSAGE = "Request validation failed: question"`,
`INVALID_ITEM_ID_MESSAGE = "Request validation failed: item_id"`,
`NOT_FOUND_MESSAGE = "No evidence item has that id."`,
`FRIENDLY_FAILURE_MESSAGE = "The ghost could not answer right now. Please try again in a moment."`.
The API constants cannot be imported (`api` and `mcp` are independent siblings), so a unit test asserts
the shared values equal the API's.

`RECONSTRUCTION_LABEL = "Note: this is an AI reconstruction from the recorded work, never the person."`.

`ToolInputError(Exception)` and `ToolFailure(Exception)`: each carries one fixed message (`ToolFailure` always the
Friendly_Failure). `server.py` turns both into `ToolError`.

Pure functions (property-tested, no I/O):

- `clean_question(value: object) -> str` raises `ToolInputError` unless `value` is a `str` whose `strip()` has 1 to 1000 characters; returns the stripped text.
- `clean_item_id(value: object) -> str` raises unless `value` is a `str` that fully matches the pattern.
- `format_answer(result: AskResult) -> str`.
- `format_evidence(item: EvidenceItem) -> str`.
- `format_date(value: datetime) -> str` (UTC `%Y-%m-%dT%H:%M:%SZ`).

`format_answer` output, `k` citations:

```
<answer line 1> [1]
<answer line 2> [2]
(empty line)
Sources:
[1] <item_id> (<kind>, <author>, <date>): <quote>
[2] ...
(empty line)
Note: this is an AI reconstruction from the recorded work, never the person.
```

`abstained` returns `ABSTENTION_MESSAGE` imported from `service.prompting`. `answered` with no citations
raises `RuntimeError`, which `Ghost_Tools` maps to the Friendly_Failure (fail closed: never emit an
uncited answer). `author`, `title` and `item_id` have whitespace runs collapsed to one space so a line
never breaks; `quote` is already whitespace-normalised by the service.

`format_evidence` output:

```
Title: <title>
Author: <author>
Date: <date>
(empty line)
<body, first 4000 characters>
[truncated: showing the first 4000 of <N> characters]   <- only when N > 4000
```

`Ghost_Tools(asker, store, *, bundle_id, new_id)`:

- `asker` is a local `Protocol` with `async def ask(self, question: str, *, request_id: str) -> AskResult` (the real `AskService` and the test fake both satisfy it). `store` is the `EvidenceStore` port. `new_id` is `service.ports.IdGenerator`.
- `async ask_priya(question: object) -> str` and `async read_evidence(item_id: object) -> str`. Both validate first, then call the collaborator inside `try/except Exception`. On exception they log once
  `structlog.get_logger("recromancer.mcp.tools").error("mcp_tool_failed", tool=..., request_id=..., exception_class=type(exc).__name__)` and raise `ToolFailure` (`from None`). `ToolInputError` is raised before the `try`. Parameters are typed `object`.
- `read_evidence` generates its `request_id` with `new_id` only for the failure record.

Allowed imports: `recromancer.domain.*`, `recromancer.service.ask`, `service.ports`, `service.prompting`, `structlog`, stdlib.

### `mcp/server.py` (the only SDK importer)

`build_server(tools: Ghost_Tools) -> MCPServer`: `MCPServer("recromancer", ...)`, registers two tools with the
descriptions below and a thin wrapper per tool that awaits the `Ghost_Tools` method and converts
`ToolInputError` to `ToolError(str(exc))` with `from None`. Tool parameters are annotated `str`; the
non-string echo risk is in the table above. Tool descriptions:

- `ask_priya`: "Ask a question of Priya Raman's recorded work (commits, pull requests, reviews, issues, design docs). Returns an AI reconstruction summarising that record, never the person, with numbered sources. Says so when the record is silent."
- `read_evidence`: "Read one recorded item by its item id (from a source line of ask_priya): title, author, date and the body, cut to 4000 characters."

(The hard-coded subject name mirrors the UI, see seance-ui open question 3.)

### `mcp_cli.py` (top of the layer order)

```
main(argv=None, *, environ=None, stderr=None, clock=None, dotenv_start=None,
     tools_factory=None, serve=None) -> int
```

Order of work, copied from `ingest_cli`: argument count (none allowed, else one usage line), `load_dotenv(environ=environ,
start=dotenv_start or Path(__file__).resolve().parent)`, `Settings.from_env(environ)`, `configure_logging(level=settings.log_level,
clock=..., secret_values=settings.redaction_values(), stream=stderr)`, then `with tools_factory(settings, clock=clock) as tools: serve(tools)`.
Defaults: `tools_factory = bootstrap.ghost_tools`, `serve = lambda tools: build_server(tools).run()` (a named function, unit-tested
by patching `MCPServer.run`). Failures: `ConfigError` -> `configuration error: <message>`, `RecromancerError` -> its message,
other exceptions -> `unexpected error: <ClassName>`; each is redacted with `redact_text`, collapsed to one line, written to stderr,
exit 1, stdout untouched. No transport argument exists. It never reads `os.environ` (the test `test_no_environ_reads` keeps passing).

### `bootstrap.ghost_tools`

```
@contextmanager
def ghost_tools(settings, *, clock=None) -> Iterator[Ghost_Tools]
```

Builds the pool with `build_pool` and opens it with `wait=False` (lazy, like `pool_lifespan`), so a stopped database yields the
Friendly_Failure at call time instead of killing the server at start. Builds `PostgresEvidenceStore(pool)`, `build_embedder`,
`build_chat_model` and `build_ask_service(settings, store=..., embedder=..., chat_model=..., clock=...)` (the existing function,
unchanged), then yields `Ghost_Tools(ask_service, store, bundle_id=settings.chat_bundle_id, new_id=uuid4_str)`; `finally: pool.close()`.
It makes no network call and loads no model (the embedder is lazy). `bootstrap` gains one import, `recromancer.mcp.tools`.

## Import edges and contracts

Allowed new edges: `mcp.tools` -> domain, service (`ask`, `ports`, `prompting`); `mcp.server` -> `mcp.tools`, SDK;
`bootstrap` -> `mcp.tools`; `mcp_cli` -> `bootstrap`, `config`, `observability`, `mcp.server`, `service.ports`, `domain.errors`.
Existing contracts already forbid the rest: `mcp` -> adapters, api, bootstrap, config, observability, grounding (C5, C6); layers (C8)
forbid `mcp` -> `api` (siblings) and anything -> `mcp_cli`.

Changes to `backend/pyproject.toml` (tasks 2 and 6, both after hybrid-retrieval 1.11):

| Change | Detail |
|---|---|
| Dependencies | `[project.optional-dependencies] mcp = ["mcp==2.3.0"]`; the same pin added to `dev` |
| C8 `layer-order` | first layer `"ingest_cli"` becomes `"ingest_cli \| mcp_cli"` |
| C9 `sdk-confined-to-mcp-server` (new, forbidden, strict) | sources: `recromancer.domain, grounding, ingest, service, api, llm, embed, retrieval, db, config, observability, bootstrap, ingest_cli, mcp.tools`; forbidden: `mcp` |
| C10 `mcp-entry-point-narrow` (new, forbidden, `allow_indirect_imports = true`) | source `recromancer.mcp_cli`; forbidden: `recromancer.api, llm, embed, retrieval, db, ingest, grounding`, and `psycopg, psycopg_pool, httpx, mcp` |

`mcp_cli` is not added to C6 because C6 has no `allow_indirect_imports` and `mcp_cli -> bootstrap -> db` is a legal chain (the same reason
`ingest_cli` is absent). C10 forbids direct adapter imports only. `recromancer/mcp/__init__.py` stays empty: if it imported `server`, every
importer of `recromancer.mcp.tools` (bootstrap) would reach the SDK and break C9. `tests/unit/test_import_contracts.py` is updated for the new names,
the C8 list and both new contracts.

Deliberate violations, each run with the mutation procedure (copy the file to `$env:TEMP`, record SHA256, apply one edit, run
`lint-imports`, confirm the named contract is BROKEN, restore, confirm the hash, confirm `10 kept`):

| Edit | Must break |
|---|---|
| `mcp/tools.py` adds `import recromancer.api.app` | C8 `layer-order` |
| `mcp/tools.py` adds `from recromancer.db import postgres` | C5 `delivery-skips-adapters` |
| `mcp/tools.py` adds `import mcp` (the SDK) | C9 |
| `service/ask.py` adds `import mcp` | C9 |
| `mcp_cli.py` adds `from recromancer.db.postgres import build_pool` | C10 |
| `bootstrap.py` adds `import recromancer.mcp_cli` | C8 |

## Logging and secrets

- Existing records stay: `AskService` logs `ask_completed` with `question_len` and ids. New record: `mcp_tool_failed` with `tool`, `request_id`, `exception_class`. Nothing logs a question, an item id, evidence text, a key or an exception message.
- `configure_logging` is called with `settings.redaction_values()`; startup failures go through `redact_text`.
- Tool results are the only place question-derived or evidence text may appear, and only on the protocol stream.
- All fixed strings and log output are ASCII.

## stdio hygiene

stdout is the wire. The Entry_Point never prints. Logging uses the JSON handler on stderr, installed before `MCPServer(...)`. Imports at module
level must not print (fastembed and onnxruntime import quietly; checked by the stdio test, which counts stdout bytes before the first request).

## Kiro configuration (created in task 8)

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

No secret, no `${...}` reference. Keys and the database URL come from the untracked `.env`, found from the entry file's own path
(`.env.example` marker walk in `load_dotenv`). The file is UTF-8 without BOM, LF. `autoApprove` stays empty so every call needs the user's approval:
`ask_priya` calls a paid model and `read_evidence` reads the database; an operator may add `read_evidence` later. An editable install (the project
standard) keeps the entry file inside the repository, which the `.env` lookup needs; a wheel install finds no `.env` and uses process variables only
(documented in DEV_SETUP).

Production and demo: the Entry_Point is local stdio only. It never opens a port. In production mode `load_dotenv` reads no file (existing rule),
so configuration must come from real environment variables. Demo mode is the seeded Ledgerline bundle through the same code path.

## Windows

PowerShell commands only; tools called as `..\.venv\Scripts\<tool>.exe` from `backend/`. `.py` files LF (`.gitattributes`); `mcp.json` UTF-8 no BOM,
LF; the DEV_SETUP edit keeps that file's existing line endings (check before editing). Console output ASCII. Wheels: `pywin32` and `cryptography`
must install as binary wheels (checked in task 2). The SDK loop on Windows is asyncio Proactor; the store uses `anyio.to_thread`, not async psycopg.
Environment names are case-insensitive: tests inject mappings and never read `os.environ`.

## Properties

Pure functions make these testable with Hypothesis and no event loop, except P4 which uses `anyio.run` inside the test body.

| Id | Property | Oracle | Boundaries and generators |
|---|---|---|---|
| P1 | `format_answer` for an answered result with k citations has an answer part, `Sources:`, exactly k Source_Lines in order, and ends with the Reconstruction_Label line | Independent regex parse in the test: `^\[(\d+)\] (\S+) \((\w+), ([^,]*), (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)\): (.*)$` | k in 1..5; ids from the API pattern; author text without newline and without the substring `\nSources:`; quote without newline; includes a multi-space author |
| P2 | `format_evidence`: the body part has length `min(N, 4000)`, is a prefix of the body, and the marker line exists iff N > 4000 | Python slicing in the test | N in {0, 1, 3999, 4000, 4001, 20000}; body alphabet excludes `[` so the marker cannot appear by chance |
| P3 | `clean_question` accepts iff `1 <= len(s.strip()) <= 1000` and returns `s.strip()`; non-str always rejected | The inequality | Lengths 0, 1, 1000, 1001; whitespace-only; Unicode whitespace padding; non-str values (None, int, bytes, dict, list) |
| P4 | Any exception from the asker or the store raises `ToolFailure` whose message equals the Friendly_Failure; the Sentinel message is absent from the raised text and from captured log lines | Equality with the constant; substring absence | Exception types: `RuntimeError`, `OSError`, `ValueError`, `RecromancerError` with every `ErrorCode`; message is a Sentinel plus random text |
| P5 | `clean_item_id` accepts iff `fullmatch` of the API pattern, never strips | `re.fullmatch` in the test | Lengths 2, 3, 64, 65; leading `.`/`-`/`_`; trailing newline (`\n` must be rejected, `fullmatch` not `match`) |

## Test plan and traceability

| Criterion | Test or task |
|---|---|
| 1.1, 2.1 | `tests/unit/test_mcp_server.py::test_lists_two_tools` (in-memory `Client`) |
| 1.2 | `test_mcp_tools.py::test_question_validation_table`, P3, `test_mcp_server.py::test_invalid_question_is_tool_error_without_echo`, `test_non_string_question_not_echoed` |
| 1.3 | P1, `test_answered_text_exact_example` |
| 1.4 | `test_abstained_returns_fixed_message` |
| 1.5, 2.5 | P4, `test_failure_log_fields_exact`, `test_answered_without_citations_fails_closed` |
| 1.6 | `test_tool_descriptions_state_reconstruction` |
| 1.7 | `test_ask_receives_stripped_question_and_fresh_ids` |
| 2.2 | P5, `test_invalid_item_id_not_echoed` |
| 2.3 | P2, `test_evidence_text_exact_example` |
| 2.4 | `test_evidence_reads_only_configured_bundle`, `test_not_found_fixed_message` |
| 3.1 | task 2 facts test `test_sdk_version_pin`, `test_pins_equal` |
| 3.2 | contract C9, `test_mcp_init_imports_nothing`, `test_sdk_not_shadowed` |
| 3.3, 3.4 | tasks 5 and 6, `test_import_contracts.py`, the deliberate-violation table |
| 3.5 | `test_mcp_cli.py::test_no_transport_argument` |
| 3.6 | `test_mcp_cli.py::test_failure_is_one_redacted_line` (config error, builder error), exit 1, empty stdout |
| 4.1 | `tests/integration/test_mcp_stdio.py::test_stdout_is_only_protocol` (raw bytes, no `\r`, every line JSON-RPC), `test_stdout_canary_is_diverted` |
| 4.2 | `test_mcp_cli.py::test_logging_configured_before_server`, mutation check (stream to stdout fails the stdio test) |
| 4.3, 4.4 | `test_stdio_sentinels_absent`, `test_mcp_server.py::test_sentinels_not_logged` |
| 5.1 | `tests/unit/test_mcp_config_file.py` (field whitelist, no secrets, no 40-character key-like run, no `sk-ant`, no name ending `API_KEY`/`PASSWORD`/`SECRET`, empty `autoApprove`, no BOM) |
| 5.2 | `test_mcp_cli.py::test_dotenv_start_defaults_to_entry_file` |
| 5.3 | task 8 text check of the DEV_SETUP section headings and commands |
| 5.4 | task 8 manual step |

Coverage: new modules are exercised by unit tests with fakes; `serve` is covered by patching `MCPServer.run`. The 85 percent floor must hold at every task end.

## Open questions

- **Q1.** Closed 2026-12-04 by the user: collaborator failures raise `ToolError` with the fixed line.
- **Q2.** Is the MCP SDK acceptable under the tech.md rule on SDKs, given it is confined to one module by C9? If not, the alternative is a hand-written JSON-RPC server, which the request rules out.
- **Q3.** Closed 2026-12-04 by the user: every answered response ends with the fixed Reconstruction_Label line (and the tool description still says so).
- **Q4.** The subject name "Priya" is fixed in tool names and descriptions, like the UI heading. Acceptable until a second subject exists?

## Checklist pass (spec-quality)

1 Traceability: table above, every criterion maps to a test or task; design additions (Q1 to Q4, C10, `ghost_tools`) are listed in requirements 3.3/3.4 or as open questions. 2 Contradictions: item ids are not stripped (API rule), questions are; the SDK `ToolError` prefix is noted. 3 Secrets: P4, `test_stdio_sentinels_absent`, `test_sentinels_not_logged`, `test_mcp_config_file`. 4 Windows: section above. 5 Layering: edges and indirect chains listed; `structure.md` gets `mcp_cli.py` and the `mcp/` lines in task 6. 6 Safe defaults: fail closed, empty `autoApprove`, stdio only. 7 Properties: table. 8 Facts from memory: verified table and risk table. 9 Tasks: each ends with the gate; task 1 proves the toolchain. 10 Edits: this run creates three files and touches nothing else.
