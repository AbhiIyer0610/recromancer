# Implementation Plan: Recromancer MCP

## Overview

Eight sequential tasks. Task 1 is a read-only baseline. The edits to `backend/pyproject.toml`, `backend/src/recromancer/bootstrap.py` and `docs/DEV_SETUP.md` happen only after hybrid-retrieval task 1.11 (the full gate) is committed and task 1 of this plan has confirmed it: those files change in tasks 2, 5, 6 and 8, never earlier. Order: baseline, SDK pin and facts, pure tool logic, SDK server, wiring and entry point, import contracts, stdio proof, Kiro entry and docs.

## Rules (apply to every task)

- Windows PowerShell 5.1. One command at a time. Run from `backend/` with tools called as `..\.venv\Scripts\<tool>.exe` (`ruff.exe check .`, `ruff.exe format --check .`, `mypy.exe`, `lint-imports.exe`, `pytest.exe --no-cov <path>`).
- **Task-end gate.** Every task ends with `ruff check`, `ruff format --check`, `mypy`, `lint-imports` (the expected line is stated per task), the tests named in the task, and the full `pytest.exe` with coverage as a background job with its log at `"$env:TEMP\mcp_pytest.log"` (same pattern as hybrid-retrieval). Coverage stays at or above 85 percent at every task end. Report pass and skip counts and the coverage percent.
- Never read `.env`. Kiro never runs `recromancer.mcp_cli`, `recromancer.ingest_cli`, `recromancer.db.migrate` or the API (they load `.env`); they appear only in MANUAL user steps and in `docs/DEV_SETUP.md`. No real Anthropic call. No real network in tests: the only subprocesses are local stdio children with fakes. No commits.
- Tests build `Settings` with `Settings.from_env` and an injected mapping and never read `os.environ`. Use `127.0.0.1`, never `localhost`.
- Mutation checks and deliberate violations: copy the file to `"$env:TEMP\mcp_backup_<name>"`; record `Get-FileHash -Algorithm SHA256 <file>`; apply exactly one edit; run only the named test or `lint-imports.exe` and confirm the expected failure; restore from the backup; record the hash again and confirm it equals the first; rerun and confirm green. Record both hashes and the failing test or contract in the task notes.
- Facts from memory (SDK names, options, versions) are verified by the first task that uses them. Never guess a version. If a fact cannot be verified, STOP and ask.
- Text files: `.py` LF (`.gitattributes`); `.json` and `.md` UTF-8 without BOM. All fixed messages and console output ASCII.
- Task notes are short: results, hashes, dates, elapsed times.
- Out of scope, so never added: HTTP or SSE transports, resources, prompts, authentication, new settings, retrieval or prompt changes, UI changes.

## Tasks

- [ ] 1. Baseline (read-only; no edits to any file except this task's notes)

  - [ ] 1.1 Confirm the precondition and record the toolchain baseline
    - Read-only git checks: `git log --oneline -n 10` and `git status --short`. Confirm that the hybrid-retrieval task 1.11 commit is present and that `.kiro/specs/hybrid-retrieval/tasks.md` marks 1.11 done. If either is missing, STOP and report; do not start task 2.
    - Run, one command at a time from `backend/`: `ruff.exe check .`, `ruff.exe format --check .`, `mypy.exe`, `lint-imports.exe` (expect the line recorded by 1.11, `Contracts: 8 kept, 0 broken.`), and the full `pytest.exe` with coverage (background job). Record pass and skip counts, the coverage percent and the elapsed time. These are the numbers every later task must not regress.
    - Re-check the SDK version drift, read-only: fetch `https://pypi.org/pypi/mcp/json` and confirm the latest stable is still 2.3.0 and that 2.3.0 is not yanked. If it differs, STOP and ask which version to pin (the design pins 2.3.0).
    - Record the date and the contents of `git status --short` (expected: only this spec's files). State in the notes: "pyproject, bootstrap and DEV_SETUP are untouched until task 2, 5 and 8".
    - _Requirements: 3.1 (precondition)_

- [ ] 2. SDK pin and fact verification

  - [ ] 2.1 Pin the SDK, install it and prove the facts the design lists as risks
    - Edit `backend/pyproject.toml` only: add `[project.optional-dependencies] mcp = ["mcp==2.3.0"]` and the same `"mcp==2.3.0"` line to `dev`. No other change.
    - Run `pip install -e "backend[dev]"` from the repo root with the venv active (the one command that installs). Then `..\.venv\Scripts\pip.exe check`, `..\.venv\Scripts\pip.exe show mcp`, and confirm from the install output that `pywin32` and `cryptography` came from binary wheels (`.whl` files, no build step). If pip builds anything from source, STOP and report.
    - Create `tests/unit/test_mcp_sdk_facts.py` (permanent, small, fake-free): `test_sdk_version_pin` (`importlib.metadata.version("mcp") == "2.3.0"`), `test_pins_equal` (parse `pyproject.toml`: the `mcp` extra pin equals the `dev` pin), `test_sdk_not_shadowed` (`mcp.__file__` is not under `recromancer`), `test_public_names` (`from mcp.server import MCPServer`, `from mcp.server.mcpserver.exceptions import ToolError`, `from mcp import Client`), `test_tool_decorator_keywords` (build a throwaway `MCPServer`, register an `async def` tool with `name=` and `description=`, call it through `async with Client(server, raise_exceptions=True)`, assert `is_error` is False and the text), `test_toolerror_result` (a tool raising `ToolError("fixed")` gives `is_error` True and text containing `fixed`), `test_basicconfig_is_noop_after_configure_logging` (configure logging with a `StringIO` stream, construct `MCPServer`, log a record, assert it lands in the stream and the root handler list is unchanged), `test_non_string_argument_rejection_text` (call a `str`-typed tool with a dict containing a Sentinel; record whether the result text or a captured log line contains the Sentinel; the test asserts it does not).
    - If `test_non_string_argument_rejection_text` fails, do not hide it: record the finding in the notes and in `design.md` Risks, and apply the design fallback in task 3 (parameters typed `object`, validated in `tools.py`). If the decorator keywords or `Client(server)` differ from the design, update `design.md` Verified facts with the real names and the date before task 3.
    - Add the verified results with the date to the notes and to `design.md` (Verified facts and Risks tables only).
    - Task-end gate: `mypy.exe` must pass on the new test, which proves the SDK type information works under `--strict`; if it does not, record the exact error and the narrowest fix (a per-module `ignore_missing_imports` override for `mcp.*` in `[tool.mypy]`) and ask before applying it. `lint-imports.exe` still `Contracts: 8 kept, 0 broken.`
    - Run `pytest.exe --no-cov tests\unit\test_mcp_sdk_facts.py tests\unit\test_import_contracts.py`.
    - _Requirements: 3.1, 3.2 (shadowing), 4.2 (basicConfig)_

- [ ] 3. Pure tool logic

  - [ ] 3.1 `mcp/tools.py`: validation, formatters, `GhostTools`, with properties
    - Create `backend/src/recromancer/mcp/tools.py` per design (constants, `ToolInputError`, `clean_question`, `clean_item_id`, `format_date`, `format_answer`, `format_evidence`, the `Asker` protocol, `GhostTools`). Imports only `domain`, `service.ask`, `service.ports`, `service.prompting`, `structlog` and the standard library. `mcp/__init__.py` stays unchanged (docstring only). If task 2 found the argument-echo risk real, parameters are `object` and validated here.
    - Extend `tests/fakes.py` with `FakeAsker` (records `question` and `request_id`, returns a scripted `AskResult` or raises a scripted exception). Reuse `FakeEvidenceStore`.
    - Create `tests/unit/test_mcp_tools.py`: the question validation table (0, 1, 1000, 1001 characters after strip, whitespace-only, padded, non-str values); item id table (P5 examples, trailing newline rejected); `test_answered_text_exact_example` (two citations, hand-written expected string); `test_abstained_returns_fixed_message`; `test_answered_without_citations_fails_closed`; `test_ask_receives_stripped_question_and_fresh_ids`; `test_evidence_text_exact_example`; `test_evidence_truncation_marker_text`; `test_evidence_reads_only_configured_bundle` (a second bundle holds the same id, the tool never returns it); `test_not_found_fixed_message`; `test_invalid_inputs_do_not_reach_collaborators`; `test_invalid_messages_equal_api_constants` (imports the API constants, tests may import both); `test_fixed_messages_are_ascii`; `test_failure_log_fields_exact` (fields are exactly `timestamp`, `level`, `logger`, `message`, `tool`, `request_id`, `exception_class`); `test_sentinels_not_logged` (Sentinel question, item id and exception message absent from every captured log line); `test_mcp_init_imports_nothing` (AST check of `mcp/__init__.py`).
    - Create `tests/property/test_mcp_tools_properties.py`, each tagged `# Feature: recromancer-mcp, Property N: <title>`, with the oracles and generators of the design: **P1** answer format, **P2** truncation, **P3** question validation, **P4** failure mapping (drives `GhostTools` with `anyio.run` inside the test body), **P5** item id. Extend `tests/property/invariants.py` and `strategies.py`; keep existing content.
    - Mutation checks on `mcp/tools.py` (procedure in Rules): (a) `MAX_BODY_CHARS` 4000 to 4001 fails P2; (b) drop `.strip()` in `clean_question` fails P3; (c) renumber sources from 0 fails P1; (d) `re.match` instead of `fullmatch` for item ids fails P5; (e) let `RuntimeError` message through (`return str(exc)`) fails P4.
    - Gate expectation: `lint-imports.exe` still `Contracts: 8 kept, 0 broken.`
    - Run `pytest.exe --no-cov tests\unit\test_mcp_tools.py tests\property\test_mcp_tools_properties.py`.
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.7, 2.2, 2.3, 2.4, 2.5, 4.3, 4.4_

- [ ] 4. SDK server

  - [ ] 4.1 `mcp/server.py` and in-memory tests
    - Create `backend/src/recromancer/mcp/server.py`: `build_server(tools)` registering `ask_priya` and `read_evidence` with the descriptions of the design, converting `ToolInputError` to `ToolError(str(exc))` `from None`. Only this module imports the SDK.
    - Create `tests/unit/test_mcp_server.py` with `async with Client(server, raise_exceptions=True)` and the `anyio` marker: `test_lists_two_tools` (names exactly `ask_priya` and `read_evidence`, each with a string parameter); `test_tool_descriptions_state_reconstruction` (contains "reconstruction" and "never the person"); `test_ask_priya_returns_text_and_sources` (fake asker; compare the text to the expected string); `test_invalid_question_is_tool_error_without_echo` (`is_error` True, text contains `Request validation failed: question`, Sentinel absent); `test_non_string_question_not_echoed`; `test_invalid_item_id_not_echoed`; `test_collaborator_failure_returns_friendly_line` (`is_error` False, text equals the constant, Sentinel exception message absent from the result and from captured log lines); `test_sentinels_not_logged`.
    - Mutation check on `mcp/server.py`: remove the `from None` conversion so `ToolInputError` escapes as an unexpected exception and confirm `test_invalid_question_is_tool_error_without_echo` fails.
    - Gate expectation: `lint-imports.exe` still `Contracts: 8 kept, 0 broken.` (C9 does not exist yet).
    - Run `pytest.exe --no-cov tests\unit\test_mcp_server.py`.
    - _Requirements: 1.1, 1.2, 1.5, 1.6, 2.1, 2.2, 3.2, 4.3_

- [ ] 5. Wiring and entry point (bootstrap edit happens here, after 1.11)

  - [ ] 5.1 `bootstrap.ghost_tools` and `mcp_cli.py`
    - Edit `bootstrap.py`: add `ghost_tools(settings, *, clock=None)` per design (pool opened with `wait=False`, `build_ask_service` unchanged and reused, pool closed in `finally`), add it to `__all__`, add the import of `recromancer.mcp.tools`. No other edit.
    - Create `backend/src/recromancer/mcp_cli.py` per design: `main(...)` and a named `serve(tools)`. Imports: `bootstrap`, `config`, `observability`, `mcp.server`, `service.ports`, `domain.errors`, standard library. `configure_logging(stream=stderr)` runs before `build_server`.
    - Create `tests/unit/test_mcp_cli.py` with fakes only: `test_success_path_serves_with_tools` (injected `tools_factory` and `serve` recorders); `test_logging_configured_before_server` (the recorder asserts the root handler writes to the injected stderr when `serve` is called); `test_dotenv_start_defaults_to_entry_file` (patch `load_dotenv` to record `start`; it is the directory of `mcp_cli.py`); `test_no_transport_argument` (any argument returns 1 with one usage line); `test_failure_is_one_redacted_line` (bad configuration, a factory raising `RecromancerError`, a factory raising `RuntimeError` with a Sentinel key in its message: stderr is one line without the Sentinel, stdout empty, return 1); `test_serve_calls_run` (patch `MCPServer.run`); `test_ghost_tools_wiring` in `tests/unit/test_bootstrap_mcp.py` (patch `build_pool`, `build_embedder`, `build_chat_model`; assert `build_ask_service` is used, the pool is opened with `wait=False`, closed on exit, no network); extend the AST check in `test_no_environ_reads.py` coverage so `mcp_cli.py` is scanned (it already scans `src`; confirm).
    - Mutation checks: in `mcp_cli.py` build the server before `configure_logging` and confirm `test_logging_configured_before_server` fails; make `serve` ignore the tools and confirm `test_serve_calls_run` or the success test fails.
    - Gate expectation: `lint-imports.exe` `Contracts: 8 kept, 0 broken.` (contracts change in task 6). `mcp_cli` is a new top module; if the existing C8 rejects it as an unlisted module, record the message (layers contracts ignore unlisted modules unless `exhaustive`).
    - Run `pytest.exe --no-cov tests\unit\test_mcp_cli.py tests\unit\test_bootstrap_mcp.py tests\unit\test_bootstrap.py tests\unit\test_no_environ_reads.py`.
    - _Requirements: 3.3, 3.5, 3.6, 4.2, 5.2_

- [ ] 6. Import contracts and structure.md

  - [ ] 6.1 Add C9 and C10, extend C8, update the contract test and structure.md
    - Edit `backend/pyproject.toml` `[tool.importlinter]` only: C8 first layer `"ingest_cli | mcp_cli"`, new C9 `sdk-confined-to-mcp-server` and C10 `mcp-entry-point-narrow` exactly as the design table says. Do not edit C1 to C7. Add a short comment in the existing findings block with what was verified (sibling independence, external `mcp` versus `recromancer.mcp`, submodule source entry).
    - Update `tests/unit/test_import_contracts.py`: docstring "C1 to C10", the expected names set, the C8 layers list, and new tests for C9 (sources and forbidden `mcp`) and C10 (`allow_indirect_imports` true, forbidden set).
    - Edit `.kiro/steering/structure.md` only: add the line `mcp_cli.py  MCP stdio entry point; top of the layer order beside ingest_cli and bootstrap` under `ingest_cli.py`, and change the `mcp/` line to `mcp/  tool logic (tools.py, SDK-free) and MCP server registration (server.py): ask_priya, read_evidence`. Record a before and after of those lines and state that no other line changed.
    - Run `lint-imports.exe` and expect `Contracts: 10 kept, 0 broken.` Then run the six deliberate violations of the design table, each with the mutation procedure, recording both hashes and the broken contract name. If a violation does not break the named contract (for example the sibling or external-name risk), STOP and report; do not weaken the check.
    - Run `pytest.exe --no-cov tests\unit\test_import_contracts.py`.
    - _Requirements: 3.2, 3.3, 3.4_

- [ ] 7. stdio proof

  - [ ] 7.1 Launcher and subprocess tests
    - Create `tests/integration/mcp_stdio_launcher.py` (test helper, not a test): inserts the tests directory on `sys.path`, builds fakes (`FakeAsker`, `FakeEvidenceStore` holding one item with non-ASCII text and one with a 5000-character body), and calls the real `recromancer.mcp_cli.main(argv=[], environ=<injected mapping with Sentinel secrets>, tools_factory=<fakes>, dotenv_start=<temp dir without .env.example>)`. A `MODE` argument selects `ok`, `fail` (asker raises `RuntimeError` with a Sentinel message) or `canary` (asker prints `STDOUT-CANARY` with `flush=True` and writes it with `sys.stdout.write`).
    - Create `tests/integration/test_mcp_stdio.py` (timeouts 30 seconds, children killed in `finally`, no network):
      - `test_stdout_is_only_protocol`: start the launcher in `ok` mode with `subprocess.Popen` and byte pipes; write `initialize`, the `initialized` notification, `tools/list`, one `ask_priya` call and one `read_evidence` call line by line, reading each response line with a deadline (a reader thread and a queue); then close stdin and read stdout and stderr to EOF. Assert: stdout bytes before the first request are empty; every stdout line is UTF-8 JSON with `"jsonrpc": "2.0"`; no `b"\r"` in stdout; the non-ASCII evidence text round-trips; the truncated body has the marker line.
      - `test_stdout_canary_is_diverted`: in `canary` mode the canary is absent from stdout and present on stderr.
      - `test_stdio_sentinels_absent`: in `fail` mode the result text equals the Friendly_Failure; the Sentinel secret, Sentinel question and Sentinel exception message are in neither stream; stderr lines are JSON and include one `mcp_tool_failed` record with the exact field set.
      - `test_sdk_client_lists_and_calls`: the SDK `Client` over `StdioServerParameters` against the launcher lists both tools and gets the expected `read_evidence` text.
    - If the raw test shows EOF on stdin cancels an in-flight call, the line-by-line reading above already avoids it; record the observation. If non-ASCII text corrupts without `PYTHONUTF8`, add `PYTHONUTF8=1` to the child environment in the test and to `env` in the task 8 entry, and record why.
    - Mutation check on `mcp_cli.py`: change `stream=stderr` to `stream=sys.stdout` in the `configure_logging` call and confirm `test_stdout_is_only_protocol` fails (a log line on stdout); restore with the hash procedure.
    - Gate expectation: `lint-imports.exe` `Contracts: 10 kept, 0 broken.`
    - Run `pytest.exe --no-cov tests\integration\test_mcp_stdio.py`.
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 1.5, 3.6_

- [ ] 8. Kiro entry, documentation and manual verification (DEV_SETUP edit happens here, after 1.11)

  - [ ] 8.1 Create `.kiro/settings/mcp.json`, add the DEV_SETUP section, then hand over the manual steps
    - Create `.kiro/settings/mcp.json` exactly as in the design (UTF-8 no BOM, LF). The secret-scan hook fires on save; if it reports a line, STOP and fix the file; never include a value. Do not read `.env`.
    - Create `tests/unit/test_mcp_config_file.py`: parse the file as JSON; one server entry; every key of the entry is in the documented set (`command`, `args`, `env`, `disabled`, `autoApprove`, `disabledTools`); `env` has no non-empty value that matches a `${...}` reference or a key-like run; no string contains `sk-ant` or a 40-character run of `A-Za-z0-9+/=_-`; no key name ends in `API_KEY`, `PASSWORD` or `SECRET`; `autoApprove` is empty; the file does not start with a BOM; `args` equals `["-m", "recromancer.mcp_cli"]`.
    - Edit `docs/DEV_SETUP.md`: first check its line endings (`Get-Content -Raw` and look for `` `r`n ``) and keep them. Add one section "Use the ghost from Kiro" at the end of the file, PowerShell only: install (`pip install -e "backend[dev]"` from the repo root), start the database, migrate and ingest (the existing commands, as user steps), warm the embedding model with the ingest command so the first `ask_priya` is fast, the entry in `.kiro/settings/mcp.json`, how to reconnect (save the file; the MCP Servers panel), how to call each tool, the `autoApprove` note, and troubleshooting: relative `command` not found (put an absolute `command` in the user-level `~/.kiro/settings/mcp.json`), `ModuleNotFoundError` (wrong interpreter), nothing in the tool list (run `.venv\Scripts\python.exe -m recromancer.mcp_cli` and expect it to wait silently), `python recromancer\mcp_cli.py` is wrong (shadows the SDK; always use `-m`), and wheel installs finding no `.env`. No key value anywhere. Update the line in the packages list that mentions "the official MCP Python SDK" only if it is now inaccurate (it is not: leave it).
    - Gate: `ruff`, `mypy`, `lint-imports` (`Contracts: 10 kept, 0 broken.`), `pytest.exe --no-cov tests\unit\test_mcp_config_file.py`, then the full run with coverage. Confirm by `git status --short` that only this spec's intended files changed: `pyproject.toml`, `bootstrap.py`, `mcp_cli.py`, `mcp/tools.py`, `mcp/server.py`, `structure.md`, `DEV_SETUP.md`, `.kiro/settings/mcp.json`, `.kiro/specs/recromancer-mcp/`, and the new tests and fakes.
    - **MANUAL (user), Kiro runs nothing here and makes no Anthropic call.** Print these for the user, from the repo root, venv active, database up, bundle ingested:
      1. `.venv\Scripts\python.exe -m recromancer.mcp_cli` waits silently (stop with Ctrl-C); a traceback or immediate exit is the bug to report.
      2. Save `.kiro/settings/mcp.json`; in the Kiro MCP Servers panel `recromancer` shows connected with two tools. If the command is not found, the working directory is not the workspace root: use the user-level fallback of DEV_SETUP and record that finding.
      3. In Kiro chat, call `read_evidence` with an item id copied from a citation in the web UI. It must return Title, Author, Date and the body, with no Anthropic key needed.
      4. Call `ask_priya` with one of the four Example_Questions. Expect numbered answer lines and a Sources list, or the fixed abstention. The first call may take over 60 seconds if the embedding model is cold.
      5. Stop the database container and call `ask_priya` again: expect the Friendly_Failure and no stack trace.
    - After the user pastes the observed results, record them with the date in the notes and update the Risks rows for the Kiro working directory, the cold-start timeout and the Proactor loop in `design.md`.
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

## Notes

- Requirement coverage: 1.1 to 1.7 -> tasks 3, 4; 2.1 to 2.5 -> tasks 3, 4; 3.1 -> 1, 2; 3.2 -> 2, 3, 4, 6; 3.3 -> 5, 6; 3.4 -> 6; 3.5, 3.6 -> 5, 7; 4.1 -> 7; 4.2 -> 2, 5, 7; 4.3, 4.4 -> 3, 4, 7; 5.1, 5.3, 5.4 -> 8; 5.2 -> 5, 8.
- Property coverage: P1 to P5 -> task 3.
- Contract counts: 8 kept through task 5, 10 kept from task 6. The hybrid-retrieval notes that say "8 kept" are historical.
- Full coverage-gated `pytest` runs at the end of every task. The only manual step is 8.1.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["2.1"] },
    { "id": 2, "tasks": ["3.1"] },
    { "id": 3, "tasks": ["4.1"] },
    { "id": 4, "tasks": ["5.1"] },
    { "id": 5, "tasks": ["6.1"] },
    { "id": 6, "tasks": ["7.1"] },
    { "id": 7, "tasks": ["8.1"] }
  ]
}
```
