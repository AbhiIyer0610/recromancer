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

  - [x] 1.1 Confirm the precondition and record the toolchain baseline
    - Read-only git checks: `git log --oneline -n 10` and `git status --short`. Confirm that the hybrid-retrieval task 1.11 commit is present and that `.kiro/specs/hybrid-retrieval/tasks.md` marks 1.11 done. If either is missing, STOP and report; do not start task 2.
    - Run, one command at a time from `backend/`: `ruff.exe check .`, `ruff.exe format --check .`, `mypy.exe`, `lint-imports.exe` (expect the line recorded by 1.11, `Contracts: 8 kept, 0 broken.`), and the full `pytest.exe` with coverage (background job). Record pass and skip counts, the coverage percent and the elapsed time. These are the numbers every later task must not regress.
    - Re-check the SDK version drift, read-only: fetch `https://pypi.org/pypi/mcp/json` and confirm the latest stable is still 2.3.0 and that 2.3.0 is not yanked. If it differs, STOP and ask which version to pin (the design pins 2.3.0).
    - Record the date and the contents of `git status --short` (expected: only this spec's files). State in the notes: "pyproject, bootstrap and DEV_SETUP are untouched until task 2, 5 and 8".
    - Notes (task 1.1, 2026-12-04):
      - Precondition: HEAD `4244e92` "Add hybrid retrieval ..." is committed; hybrid-retrieval tasks.md shows `[x] 1.11`. Working tree has uncommitted edits from the other chat (hybrid B4c): `.env.example`, `config.py`, `test_bootstrap_chat.py`, `test_config.py`, `docs/DEV_SETUP.md`, hybrid-retrieval spec docs. `bootstrap.py` is unmodified.
      - Baseline: `ruff check` "All checks passed!"; `ruff format --check` "132 files already formatted"; `mypy` "Success: no issues found in 126 source files"; `lint-imports` "Contracts: 8 kept, 0 broken."; full `pytest` "1149 passed, 89 skipped in 101.64s", coverage 93.29% (floor 85).
      - SDK drift: `pip index versions mcp` lists 2.3.0 as the latest and available; pin `mcp==2.3.0` resolves.
      - pyproject, bootstrap and DEV_SETUP are untouched until tasks 2, 5 and 8.
      - Decisions applied to the spec by the user on 2026-12-04: `ask_priya` always includes a fixed reconstruction-label line in an answered response (closes Q3); a collaborator failure raises `ToolError` with the fixed friendly line (closes Q1). Requirements and design are updated in this run before task 3.
    - _Requirements: 3.1 (precondition)_

- [ ] 2. SDK pin and fact verification

  - [x] 2.1 Pin the SDK, install it and prove the facts the design lists as risks
    - Edit `backend/pyproject.toml` only: add `[project.optional-dependencies] mcp = ["mcp==2.3.0"]` and the same `"mcp==2.3.0"` line to `dev`. No other change.
    - Run `pip install -e "backend[dev]"` from the repo root with the venv active (the one command that installs). Then `..\.venv\Scripts\pip.exe check`, `..\.venv\Scripts\pip.exe show mcp`, and confirm from the install output that `pywin32` and `cryptography` came from binary wheels (`.whl` files, no build step). If pip builds anything from source, STOP and report.
    - Create `tests/unit/test_mcp_sdk_facts.py` (permanent, small, fake-free): `test_sdk_version_pin` (`importlib.metadata.version("mcp") == "2.3.0"`), `test_pins_equal` (parse `pyproject.toml`: the `mcp` extra pin equals the `dev` pin), `test_sdk_not_shadowed` (`mcp.__file__` is not under `recromancer`), `test_public_names` (`from mcp.server import MCPServer`, `from mcp.server.mcpserver.exceptions import ToolError`, `from mcp import Client`), `test_tool_decorator_keywords` (build a throwaway `MCPServer`, register an `async def` tool with `name=` and `description=`, call it through `async with Client(server, raise_exceptions=True)`, assert `is_error` is False and the text), `test_toolerror_result` (a tool raising `ToolError("fixed")` gives `is_error` True and text containing `fixed`), `test_basicconfig_is_noop_after_configure_logging` (configure logging with a `StringIO` stream, construct `MCPServer`, log a record, assert it lands in the stream and the root handler list is unchanged), `test_non_string_argument_rejection_text` (call a `str`-typed tool with a dict containing a Sentinel; record whether the result text or a captured log line contains the Sentinel; the test asserts it does not).
    - If `test_non_string_argument_rejection_text` fails, do not hide it: record the finding in the notes and in `design.md` Risks, and apply the design fallback in task 3 (parameters typed `object`, validated in `tools.py`). If the decorator keywords or `Client(server)` differ from the design, update `design.md` Verified facts with the real names and the date before task 3.
    - Add the verified results with the date to the notes and to `design.md` (Verified facts and Risks tables only).
    - Task-end gate: `mypy.exe` must pass on the new test, which proves the SDK type information works under `--strict`; if it does not, record the exact error and the narrowest fix (a per-module `ignore_missing_imports` override for `mcp.*` in `[tool.mypy]`) and ask before applying it. `lint-imports.exe` still `Contracts: 8 kept, 0 broken.`
    - Run `pytest.exe --no-cov tests\unit\test_mcp_sdk_facts.py tests\unit\test_import_contracts.py`.
    - Notes (task 2.1, 2026-12-04):
      - Changed: `backend/pyproject.toml` (extra `mcp = ["mcp==2.3.0"]` and the same pin in `dev`); new `tests/unit/test_mcp_sdk_facts.py` (10 tests).
      - Install: `pip install -e "backend[dev]"` installed mcp 2.3.0, mcp-types 2.3.0, pywin32 312, cryptography 51.0.1, pyjwt 2.15.1, jsonschema 4.26.0, sse-starlette 3.7.1, python-multipart 0.0.34, cffi, attrs, referencing, rpds-py, pycparser. Every package came as a `.whl` (`cp311-win_amd64` or pure Python); nothing built from source except the project's own editable shim. `pip check`: "No broken requirements found."
      - Verified: `from mcp.server import MCPServer`, `from mcp import Client`, `from mcp.server.mcpserver.exceptions import ToolError`; `@server.tool(name=..., description=...)` and `MCPServer(name, instructions=...)` work; `Client(server, raise_exceptions=True)` accepts a built server; `ToolError` gives `is_error` True with the message in the text; any other exception gives `is_error` True without its text; `mcp.__file__` is in site-packages; `logging.basicConfig` inside `MCPServer(...)` leaves the root handlers unchanged after `configure_logging`, and later records reach the configured stream.
      - DIFFERED from the spec's hope: with a `str`-typed parameter the SDK rejects a non-string value with a pydantic message that ECHOES the value in the result text (`input_value={'k': '<sentinel>'}`). The log only names the argument. Fallback applied (design Risks): tool parameters are typed `object` and validated in `tools.py`; the `object`-typed tool does not echo and the sentinel is absent from the result and the log. `design.md` Risks updated in task 3.
      - mypy `--strict` passes with the SDK imports (the SDK ships type information); no override needed.
      - Gate: `ruff check` "All checks passed!"; `ruff format --check` "133 files already formatted"; `mypy` "Success: no issues found in 127 source files"; `lint-imports` "Contracts: 8 kept, 0 broken."; `pytest --no-cov` on the facts test and `test_import_contracts.py`: 10 passed and 7 passed; full `pytest` "1159 passed, 89 skipped in 102.15s", coverage 93.29%.
    - _Requirements: 3.1, 3.2 (shadowing), 4.2 (basicConfig)_

- [ ] 3. Pure tool logic

  - [x] 3.1 `mcp/tools.py`: validation, formatters, `GhostTools`, with properties
    - Create `backend/src/recromancer/mcp/tools.py` per design (constants, `ToolInputError`, `clean_question`, `clean_item_id`, `format_date`, `format_answer`, `format_evidence`, the `Asker` protocol, `GhostTools`). Imports only `domain`, `service.ask`, `service.ports`, `service.prompting`, `structlog` and the standard library. `mcp/__init__.py` stays unchanged (docstring only). If task 2 found the argument-echo risk real, parameters are `object` and validated here.
    - Extend `tests/fakes.py` with `FakeAsker` (records `question` and `request_id`, returns a scripted `AskResult` or raises a scripted exception). Reuse `FakeEvidenceStore`.
    - Create `tests/unit/test_mcp_tools.py`: the question validation table (0, 1, 1000, 1001 characters after strip, whitespace-only, padded, non-str values); item id table (P5 examples, trailing newline rejected); `test_answered_text_exact_example` (two citations, hand-written expected string); `test_abstained_returns_fixed_message`; `test_answered_without_citations_fails_closed`; `test_ask_receives_stripped_question_and_fresh_ids`; `test_evidence_text_exact_example`; `test_evidence_truncation_marker_text`; `test_evidence_reads_only_configured_bundle` (a second bundle holds the same id, the tool never returns it); `test_not_found_fixed_message`; `test_invalid_inputs_do_not_reach_collaborators`; `test_invalid_messages_equal_api_constants` (imports the API constants, tests may import both); `test_fixed_messages_are_ascii`; `test_failure_log_fields_exact` (fields are exactly `timestamp`, `level`, `logger`, `message`, `tool`, `request_id`, `exception_class`); `test_sentinels_not_logged` (Sentinel question, item id and exception message absent from every captured log line); `test_mcp_init_imports_nothing` (AST check of `mcp/__init__.py`).
    - Create `tests/property/test_mcp_tools_properties.py`, each tagged `# Feature: recromancer-mcp, Property N: <title>`, with the oracles and generators of the design: **P1** answer format, **P2** truncation, **P3** question validation, **P4** failure mapping (drives `GhostTools` with `anyio.run` inside the test body), **P5** item id. Extend `tests/property/invariants.py` and `strategies.py`; keep existing content.
    - Mutation checks on `mcp/tools.py` (procedure in Rules): (a) `MAX_BODY_CHARS` 4000 to 4001 fails P2; (b) drop `.strip()` in `clean_question` fails P3; (c) renumber sources from 0 fails P1; (d) `re.match` instead of `fullmatch` for item ids fails P5; (e) let the exception message through (`raise ToolFailure(str(exc))`) fails P4; (f) drop the Reconstruction_Label line fails P1.
    - Gate expectation: `lint-imports.exe` still `Contracts: 8 kept, 0 broken.`
    - Run `pytest.exe --no-cov tests\unit\test_mcp_tools.py tests\property\test_mcp_tools_properties.py`.
    - Notes (task 3.1, 2026-12-04):
      - Created: `src/recromancer/mcp/tools.py`, `tests/fakes_mcp.py` (FakeAsker, RaisingStore, builders; a new file instead of extending `tests/fakes.py`, because imports appended mid-file would break ruff E402), `tests/unit/test_mcp_tools.py` (47 tests), `tests/property/test_mcp_tools_properties.py` (P1 to P5; generators and oracles are local to that file, so the shared `strategies.py` and `invariants.py` that the other chat edits stay untouched). `mcp/__init__.py` unchanged.
      - Applied user decisions: failures raise `ToolFailure` (becomes `ToolError` in task 4), answered text ends with the Reconstruction_Label line, parameters typed `object`. Requirements 1.3, 1.5, 2.5 and design (Decision 4, Risks, P1, P4, Q1, Q3) were updated first.
      - Mutation checks on `mcp/tools.py`, backup `"$env:TEMP\mcp_backup_tools.py"`, SHA-256 before and after every mutation `0EC038586BF22101A356FB2EB3802E08F7CFD0AA13AD4E4072EBC347E701859E` (equal each time):
        | Mutation | Failing test |
        |---|---|
        | (a) `MAX_BODY_CHARS` 4000 to 4001 | `test_evidence_truncation` (P2) |
        | (b) drop `.strip()` in `clean_question` | `test_question_validation` (P3) |
        | (c) number sources from 0 | `test_answer_format` (P1) |
        | (d) `match` instead of `fullmatch` | `test_item_id_validation` (P5) |
        | (e) `raise ToolFailure(str(exc))` | `test_failure_mapping` (P4) |
        | (f) drop the label line | `test_answer_format` (P1) |
      - Gate: `ruff check` "All checks passed!"; `ruff format --check` "137 files already formatted"; `mypy` "Success: no issues found in 131 source files"; `lint-imports` "Contracts: 8 kept, 0 broken."; focused tests 53 passed; full `pytest` "1212 passed, 89 skipped in 106.79s", coverage 93.51%.
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.7, 2.2, 2.3, 2.4, 2.5, 4.3, 4.4_

- [ ] 4. SDK server

  - [x] 4.1 `mcp/server.py` and in-memory tests
    - Create `backend/src/recromancer/mcp/server.py`: `build_server(tools)` registering `ask_priya` and `read_evidence` with the descriptions of the design, converting `ToolInputError` to `ToolError(str(exc))` `from None`. Only this module imports the SDK.
    - Create `tests/unit/test_mcp_server.py` with `async with Client(server, raise_exceptions=True)` and the `anyio` marker: `test_lists_two_tools` (names exactly `ask_priya` and `read_evidence`, each with a string parameter); `test_tool_descriptions_state_reconstruction` (contains "reconstruction" and "never the person"); `test_ask_priya_returns_text_and_sources` (fake asker; compare the text to the expected string); `test_invalid_question_is_tool_error_without_echo` (`is_error` True, text contains `Request validation failed: question`, Sentinel absent); `test_non_string_question_not_echoed`; `test_invalid_item_id_not_echoed`; `test_collaborator_failure_returns_friendly_line` (`is_error` False, text equals the constant, Sentinel exception message absent from the result and from captured log lines); `test_sentinels_not_logged`.
    - Mutation check on `mcp/server.py`: remove the `from None` conversion so `ToolInputError` escapes as an unexpected exception and confirm `test_invalid_question_is_tool_error_without_echo` fails.
    - Gate expectation: `lint-imports.exe` still `Contracts: 8 kept, 0 broken.` (C9 does not exist yet).
    - Run `pytest.exe --no-cov tests\unit\test_mcp_server.py`.
    - Notes (task 4.1, 2026-12-04):
      - Created `src/recromancer/mcp/server.py` and `tests/unit/test_mcp_server.py` (10 tests). Parameters are `Annotated[object, Field(description=..., json_schema_extra={"type": "string"})]`: the advertised input schema says `string` and marks the parameter required, while the SDK does not validate the type (so no echo). Verified by `test_lists_two_tools` and `test_non_string_question_not_echoed`. Both `ToolInputError` and `ToolFailure` become `ToolError(str(exc))`; the tool tests assert `is_error` True and the fixed text. `test_collaborator_failure_is_tool_error_with_fixed_line` replaces the spec's `..._returns_friendly_line` name (user decision: failures raise).
      - SDK behaviour noted: with `raise_exceptions=True` the in-memory `Client` re-raises `UnexpectedToolError("Error executing tool ask_priya")` for a non-`ToolError` exception, which is how the mutation shows up.
      - Mutation check on `mcp/server.py` (backup `"$env:TEMP\mcp_backup_server.py"`): SHA-256 before and after `6F717CF2480BBCB7196DF5402276B4F2B55D21CA87E3AFE137976AF8749EB6B4` (equal). Edit: the `ask_priya` wrapper catches only `ToolFailure`, so `ToolInputError` escapes; failing tests `test_invalid_question_is_tool_error_without_echo` and `test_non_string_question_not_echoed`. Rerun green after restore.
      - Gate: `ruff check` "All checks passed!"; `ruff format --check` clean after formatting the new test file; `mypy` "Success: no issues found in 133 source files"; `lint-imports` "Contracts: 8 kept, 0 broken."; `test_mcp_server.py` 10 passed; full `pytest` "1222 passed, 89 skipped in 88.79s", coverage 93.59%.
    - _Requirements: 1.1, 1.2, 1.5, 1.6, 2.1, 2.2, 3.2, 4.3_

- [ ] 5. Wiring and entry point (bootstrap edit happens here, after 1.11)

  - [x] 5.1 `bootstrap.ghost_tools` and `mcp_cli.py`
    - Edit `bootstrap.py`: add `ghost_tools(settings, *, clock=None)` per design (pool opened with `wait=False`, `build_ask_service` unchanged and reused, pool closed in `finally`), add it to `__all__`, add the import of `recromancer.mcp.tools`. No other edit.
    - Create `backend/src/recromancer/mcp_cli.py` per design: `main(...)` and a named `serve(tools)`. Imports: `bootstrap`, `config`, `observability`, `mcp.server`, `service.ports`, `domain.errors`, standard library. `configure_logging(stream=stderr)` runs before `build_server`.
    - Create `tests/unit/test_mcp_cli.py` with fakes only: `test_success_path_serves_with_tools` (injected `tools_factory` and `serve` recorders); `test_logging_configured_before_server` (the recorder asserts the root handler writes to the injected stderr when `serve` is called); `test_dotenv_start_defaults_to_entry_file` (patch `load_dotenv` to record `start`; it is the directory of `mcp_cli.py`); `test_no_transport_argument` (any argument returns 1 with one usage line); `test_failure_is_one_redacted_line` (bad configuration, a factory raising `RecromancerError`, a factory raising `RuntimeError` with a Sentinel key in its message: stderr is one line without the Sentinel, stdout empty, return 1); `test_serve_calls_run` (patch `MCPServer.run`); `test_ghost_tools_wiring` in `tests/unit/test_bootstrap_mcp.py` (patch `build_pool`, `build_embedder`, `build_chat_model`; assert `build_ask_service` is used, the pool is opened with `wait=False`, closed on exit, no network); extend the AST check in `test_no_environ_reads.py` coverage so `mcp_cli.py` is scanned (it already scans `src`; confirm).
    - Mutation checks: in `mcp_cli.py` build the server before `configure_logging` and confirm `test_logging_configured_before_server` fails; make `serve` ignore the tools and confirm `test_serve_calls_run` or the success test fails.
    - Gate expectation: `lint-imports.exe` `Contracts: 8 kept, 0 broken.` (contracts change in task 6). `mcp_cli` is a new top module; if the existing C8 rejects it as an unlisted module, record the message (layers contracts ignore unlisted modules unless `exhaustive`).
    - Run `pytest.exe --no-cov tests\unit\test_mcp_cli.py tests\unit\test_bootstrap_mcp.py tests\unit\test_bootstrap.py tests\unit\test_no_environ_reads.py`.
    - Notes (task 5.1, 2026-12-04):
      - Coordination: before editing, `git diff --stat` on `bootstrap.py` was empty and its SHA-256 was `90E7EB18F06FD752CB00704B9E183DA7EBD85299C6A87C0B4F3A7256FAE94DC0`; I re-read the whole file first (HEAD already contained the hybrid wiring from commit 4244e92, which my first read of the file predates). `build_ask_service` is unchanged and reused.
      - Changed `bootstrap.py`: import of `recromancer.mcp.tools.GhostTools`, `ghost_tools` in `__all__`, and the `ghost_tools(settings, *, clock=None)` context manager (pool opened with `wait=False`, closed in `finally`). Created `src/recromancer/mcp_cli.py`, `tests/unit/test_mcp_cli.py` (10 tests), `tests/unit/test_bootstrap_mcp.py` (3 tests). The `main` parameter for the server loop is named `server_runner` (the design called it `serve`, which is also the module function).
      - SDK behaviour that differed from the docs: `MCPServer(...)` does not install a plain stderr stream handler; with an empty root logger it installs a `RichHandler` (console on stderr) and sets the root level to INFO (probe on 2026-12-04, 2.3.0). So stdout stays safe even if the server is built early, but an early server would add an unredacted second handler. The test therefore clears pytest's root handlers and asserts exactly one handler, ours, bound to the injected stderr. My first version of this test missed the mutation (pytest's own handlers make `basicConfig` a no-op); it was strengthened before the check below.
      - Mutation checks on `mcp_cli.py` (backup `"$env:TEMP\mcp_backup_mcp_cli.py"`), SHA-256 before and after each `36E29E1AA9C1B1583305557FA8F2C715A6E1F1FAF6F98DEF74B5BF9141E8A5EA` (equal):
        | Mutation | Failing test |
        |---|---|
        | build the server (`build_server(None)`) before `configure_logging` | `test_logging_configured_before_server` |
        | replace the server runner with a no-op that drops the tools | `test_success_path_serves_with_tools`, `test_logging_configured_before_server`, `test_failure_is_one_redacted_line[unexpected_runner]` |
      - `lint-imports` is still 8 kept: C8 does not list `mcp_cli` yet (task 6), and a layers contract ignores unlisted modules.
      - Gate: `ruff check` "All checks passed!"; `ruff format --check` "142 files already formatted"; `mypy` "Success: no issues found in 136 source files"; `lint-imports` "Contracts: 8 kept, 0 broken."; focused tests 54 passed (CLI, bootstrap, bootstrap_chat, no_environ_reads); full `pytest` "1235 passed, 89 skipped in 183.64s", coverage 93.70%.
    - _Requirements: 3.3, 3.5, 3.6, 4.2, 5.2_

- [ ] 6. Import contracts and structure.md

  - [x] 6.1 Add C9 and C10, extend C8, update the contract test and structure.md
    - Edit `backend/pyproject.toml` `[tool.importlinter]` only: C8 first layer `"ingest_cli | mcp_cli"`, new C9 `sdk-confined-to-mcp-server` and C10 `mcp-entry-point-narrow` exactly as the design table says. Do not edit C1 to C7. Add a short comment in the existing findings block with what was verified (sibling independence, external `mcp` versus `recromancer.mcp`, submodule source entry).
    - Update `tests/unit/test_import_contracts.py`: docstring "C1 to C10", the expected names set, the C8 layers list, and new tests for C9 (sources and forbidden `mcp`) and C10 (`allow_indirect_imports` true, forbidden set).
    - Edit `.kiro/steering/structure.md` only: add the line `mcp_cli.py  MCP stdio entry point; top of the layer order beside ingest_cli and bootstrap` under `ingest_cli.py`, and change the `mcp/` line to `mcp/  tool logic (tools.py, SDK-free) and MCP server registration (server.py): ask_priya, read_evidence`. Record a before and after of those lines and state that no other line changed.
    - Run `lint-imports.exe` and expect `Contracts: 10 kept, 0 broken.` Then run the six deliberate violations of the design table, each with the mutation procedure, recording both hashes and the broken contract name. If a violation does not break the named contract (for example the sibling or external-name risk), STOP and report; do not weaken the check.
    - Run `pytest.exe --no-cov tests\unit\test_import_contracts.py`.
    - Notes (task 6.1, 2026-12-04):
      - Changed `backend/pyproject.toml` `[tool.importlinter]` (C8 first layer `"ingest_cli | mcp_cli"`, new C9 `sdk-confined-to-mcp-server`, new C10 `mcp-entry-point-narrow`, findings comment; C1 to C7 untouched), `tests/unit/test_import_contracts.py` (names, C8 list, two new tests; 9 tests pass), `.kiro/steering/structure.md`.
      - structure.md before and after: `mcp/         MCP server exposing ask_ghost and search_evidence` became `mcp/         tool logic (tools.py, SDK-free) and MCP server registration (server.py): ask_priya, read_evidence`; one new line `mcp_cli.py   MCP stdio entry point (python -m recromancer.mcp_cli); top of the layer order beside ingest_cli` after the `ingest_cli.py` line; and in the "Layer order" paragraph `` `ingest_cli` `` became `` `ingest_cli` | `mcp_cli` `` (a third edit beyond the two lines the task named, needed so the text matches C8). No other line changed.
      - `lint-imports`: "Contracts: 10 kept, 0 broken." (before the violations, and again after all restores).
      - Deliberate violations (each: backup to `"$env:TEMP\mcp_backup_<name>"`, one edit, `lint-imports.exe`, restore, hash compared):
        | Edit | Broken contracts | SHA-256 before = after |
        |---|---|---|
        | V1 `mcp/tools.py` adds `import recromancer.api.app` | `layer-order` | `0EC03858...59E` |
        | V2 `mcp/tools.py` adds `from recromancer.db import postgres` | `delivery-skips-adapters`, `only-bootstrap-wires-adapters` | `0EC03858...59E` |
        | V3 `mcp/tools.py` adds `import mcp` (the SDK) | `sdk-confined-to-mcp-server` | `0EC03858...59E` |
        | V4 `service/ask.py` adds `import mcp` | `sdk-confined-to-mcp-server` | `E835E47B0CA0BE820A903C875B7FB0591C00D3E3883D3A9AD7811CCE839423F3` |
        | V5 `mcp_cli.py` adds `from recromancer.db.postgres import build_pool` | `mcp-entry-point-narrow` | `36E29E1AA9C1B1583305557FA8F2C715A6E1F1FAF6F98DEF74B5BF9141E8A5EA` |
        | V6 `bootstrap.py` adds `import recromancer.mcp_cli` | `layer-order`, `sdk-confined-to-mcp-server` (chain bootstrap -> mcp_cli -> mcp.server -> SDK) | `E1C56B0B8E706483523F8CACF2828A0E528E34575B1BF127AD5A2EB75DD091CB` |
        Full tools.py hash: `0EC038586BF22101A356FB2EB3802E08F7CFD0AA13AD4E4072EBC347E701859E`. The three risks in design (sibling independence, external `mcp` versus `recromancer.mcp`, submodule as source) all held, so nothing was weakened.
      - Gate: `ruff check` "All checks passed!"; `ruff format --check` "142 files already formatted"; `mypy` "Success: no issues found in 136 source files"; `lint-imports` 10 kept; full `pytest` "1237 passed, 89 skipped in 161.89s", coverage 93.70%.
    - _Requirements: 3.2, 3.3, 3.4_

- [ ] 7. stdio proof

  - [x] 7.1 Launcher and subprocess tests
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
    - Notes (task 7.1, 2026-12-04):
      - Created `tests/integration/mcp_stdio_launcher.py` (runs the real `mcp_cli.main` with fakes; modes `ok`, `fail`, `canary`, `handlers`) and `tests/integration/test_mcp_stdio.py` (5 tests: `test_stdout_is_only_protocol`, `test_stdout_canary_is_diverted`, `test_log_handler_is_bound_to_stderr`, `test_stdio_sentinels_absent`, `test_sdk_client_lists_and_calls`). Only local child processes and pipes; no network. The child environment is the SDK's `get_default_environment()`, so no `PYTHONUTF8` is set.
      - SDK behaviour that differed from the spec: (1) on Windows the SDK ends every stdout line with CRLF, not LF; the test asserts every CR belongs to a CRLF and every line is a JSON-RPC 2.0 message (requirement 4.1 and the design risk row updated). (2) The SDK diverts output flushed to stdout to stderr while serving: the canary test shows `print(..., flush=True)` and `sys.stdout.write` inside a tool end up on stderr, not on the wire. (3) That same diversion hides a log handler bound to stdout, so the spec's mutation (`stream=err` to `stream=sys.stdout`) did NOT fail `test_stdout_is_only_protocol` (4 passed). I added `test_log_handler_is_bound_to_stderr`, which asks the child which stream its root handler writes to; with the mutation it fails (`'HANDLER-STREAMS=<stdout>' != 'HANDLER-STREAMS=<stderr>'`).
      - Verified: nothing is written before the first reply (the first stdout line is the `initialize` result); non-ASCII evidence text (accent, CJK, emoji) round-trips without `PYTHONUTF8`; a 5000-character body gives the truncation marker; sentinel secret key, DB password, question and raw exception text are absent from both streams; exactly one `mcp_tool_failed` record with the exact field set (`timestamp`, `level`, `logger`, `message`, `tool`, `request_id`, `exception_class`); an in-flight call is answered before EOF handling because the raw test reads each reply before closing stdin (no cancellation observed).
      - Mutation check on `mcp_cli.py` (backup `"$env:TEMP\mcp_backup_mcp_cli.py"`): SHA-256 before and after, both times `36E29E1AA9C1B1583305557FA8F2C715A6E1F1FAF6F98DEF74B5BF9141E8A5EA`. First run, mutation survived (above); second run with the probe test, failing test `test_log_handler_is_bound_to_stderr`.
      - Gate: `ruff check` "All checks passed!"; `ruff format --check` "144 files already formatted"; `mypy` "Success: no issues found in 138 source files"; `lint-imports` "Contracts: 10 kept, 0 broken."; stdio tests 5 passed; full `pytest` "1242 passed, 89 skipped in 119.55s", coverage 93.70%.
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
    - Notes (task 8.1, 2026-12-04) - NOT TICKED, blocked on one file:
      - BLOCKED: `fs_write` of `.kiro/settings/mcp.json` was refused by a permission rule that denies writes under `.kiro/settings/`. I did not work around it (no shell write). The file must be created by the user with the exact content in the design (also printed in DEV_SETUP step 3). Nothing else in this task depends on it.
      - Done: `tests/unit/test_mcp_config_file.py` (12 pass, 1 skipped). `check_config` holds the rules (one server `recromancer`, only documented fields, args `-m recromancer.mcp_cli`, empty `autoApprove`, no `sk-ant`, no 40-character key-like run, no name ending `API_KEY`/`PASSWORD`/`SECRET`, no `${...}` env reference, no BOM). It passes on the intended entry and flags 9 bad variants, a BOM and an extra server. `test_real_config_file_follows_the_rules` is the one skip ("has not been created yet") and will run on the real file as soon as it exists; the task can then be ticked.
      - Done: `docs/DEV_SETUP.md` "Use the ghost from Kiro" appended at the end (file was LF, 254 lines, edited by the other chat and uncommitted; I re-read the tail and appended only; the earlier 254 lines are unchanged). The example item id `pr-0142-remove-redis-cache` comes from the existing Evidence section of that file.
      - Gate: `ruff check` "All checks passed!"; `ruff format --check` "145 files already formatted"; `mypy` "Success: no issues found in 139 source files"; `lint-imports` "Contracts: 10 kept, 0 broken."; full `pytest` "1254 passed, 90 skipped in 96.12s", coverage 93.70%.
      - Manual steps for the user are in the final report; the live results are still to be recorded here and in the design Risks rows (Kiro working directory, cold start, Proactor loop).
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
