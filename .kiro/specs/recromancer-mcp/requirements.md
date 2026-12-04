# Requirements Document

## Introduction

Recromancer MCP exposes the ghost to any MCP client over stdio, so Kiro can ask a question from its
own chat and get a cited answer. It adds two tools, `ask_priya` and `read_evidence`, a runnable entry
point `python -m recromancer.mcp_cli`, and a Kiro configuration entry. It reuses the existing
`AskService` and `EvidenceStore`; no retrieval, prompt or verifier behaviour changes. The grounding
rules of the product hold unchanged: an answer reaches the client only after the verifier passed it,
and silence is an answer.

This spec builds on grounded-chat (`AskService`, `AskResult`, `Citation`, `ABSTENTION_MESSAGE`),
evidence-ingestion (`EvidenceStore.get_item`), platform-foundation (`Settings.from_env`,
`load_dotenv`, `configure_logging`, import-linter contracts) and hybrid-retrieval (baseline only,
see tasks). It does not restate them. Commands are Windows PowerShell 5.1, one at a time.

**Scope out:** HTTP or SSE transports, authentication, resources and prompts, streaming, new
retrieval behaviour, a second subject, and any UI change.

## Glossary

- **Tools**: The two MCP tools `ask_priya` and `read_evidence`.
- **Ghost_Tools**: The SDK-free class in `recromancer/mcp/tools.py` that implements both tools (class name `GhostTools` in code).
- **MCP_Server**: The SDK `MCPServer` built in `recromancer/mcp/server.py`.
- **Entry_Point**: `recromancer/mcp_cli.py`, run as `python -m recromancer.mcp_cli`.
- **Friendly_Failure**: The one fixed line `The ghost could not answer right now. Please try again in a moment.`
- **Reconstruction_Label**: The fixed line `Note: this is an AI reconstruction from the recorded work, never the person.`
- **Source_Line**: `[n] item_id (kind, author, date): quote`.
- **Date**: UTC `YYYY-MM-DDTHH:MM:SSZ`, the same format as the API.
- **Sentinel**: A unique test string planted as a secret, a question, or an exception message, then searched for in every output stream.
- **AskService**, **AskResult**, **Citation**, **ABSTENTION_MESSAGE**, **EvidenceStore**, **Settings**, **ConfigError**: As defined in earlier specs.

---

## Requirements

### Requirement 1: The ask_priya tool

**User Story:** As a team member in Kiro, I want to ask the ghost a question and get a cited answer or an honest silence, so that I can use the record without leaving my chat.

#### Acceptance Criteria

1. THE MCP_Server SHALL register a tool `ask_priya` with one string parameter `question` that returns plain text.
2. WHEN `question` is not a string, or its length after `strip()` is below 1 or above 1000 characters, THE tool SHALL fail with the fixed text `Request validation failed: question`, SHALL NOT call the AskService, and SHALL NOT echo any part of the input in the result or in a log record.
3. WHEN the AskService returns status `answered` with k citations (1 <= k), THE tool SHALL return the answer lines as given by the AskService (each ending in a `[n]` marker), one empty line, the line `Sources:`, then k Source_Lines numbered 1 to k in citation order, with `author` collapsed to single spaces, one empty line, and the fixed Reconstruction_Label line as the last line.
4. WHEN the AskService returns status `abstained`, THE tool SHALL return exactly `ABSTENTION_MESSAGE` and no `Sources:` line.
5. IF any collaborator raises an exception other than cancellation, or the AskService returns `answered` with zero citations, THEN THE tool SHALL raise `ToolError` whose message is exactly the Friendly_Failure, with no exception text, class name, question text or evidence text in the message, and SHALL write one log record whose only extra fields are `tool`, `request_id` and `exception_class`.
6. THE tool description SHALL state that the answer is an AI reconstruction summarising a documented record, never the person.
7. THE tool SHALL pass the stripped question and a fresh request id from the injected generator to the AskService.

### Requirement 2: The read_evidence tool

**User Story:** As a team member, I want to open the record behind a citation, so that I can check the source myself.

#### Acceptance Criteria

1. THE MCP_Server SHALL register a tool `read_evidence` with one string parameter `item_id`.
2. WHEN `item_id` is not a string or does not fully match `[a-z0-9][a-z0-9._-]{2,63}` (the API pattern, no stripping), THE tool SHALL fail with the fixed text `Request validation failed: item_id`, SHALL NOT call the store, and SHALL NOT echo the input.
3. WHEN the configured bundle holds the item, THE tool SHALL return the lines `Title: <title>`, `Author: <author>`, `Date: <Date>`, one empty line, then the body cut to its first 4000 characters; WHEN the body is longer, THE tool SHALL append the line `[truncated: showing the first 4000 of <N> characters]` after the cut body.
4. THE tool SHALL read only the bundle named by `Settings.chat_bundle_id`. WHEN the item is absent, THE tool SHALL fail with the fixed text `No evidence item has that id.` without echoing the id.
5. IF the store raises an exception other than cancellation, THEN THE tool SHALL raise `ToolError` with the Friendly_Failure under the rules of criterion 1.5.

### Requirement 3: Official SDK, layering and wiring

**User Story:** As a maintainer, I want the MCP code to sit in the existing layers and be wired only through bootstrap, so that the architecture rules still hold.

#### Acceptance Criteria

1. THE project SHALL use the official `mcp` package pinned to the exact version recorded in `design.md` (`mcp==2.3.0`), in a new optional extra `mcp` and in the `dev` extra, and no other MCP library.
2. THE tool logic SHALL live in `recromancer/mcp/tools.py` and import no SDK module; only `recromancer/mcp/server.py` SHALL import the SDK, and `recromancer/mcp/__init__.py` SHALL import nothing.
3. THE Entry_Point SHALL sit at the top of the layer order beside `ingest_cli`, build its collaborators only through a new `bootstrap.ghost_tools` that calls the existing `build_ask_service`, and import no adapter, no `recromancer.api` module, no SDK module and no `os.environ`.
4. THE import-linter configuration SHALL add contract C9 (SDK confined to `recromancer.mcp.server`) and C10 (Entry_Point imports no adapter), and SHALL change C8 to list `ingest_cli | mcp_cli`; `lint-imports` SHALL report `Contracts: 10 kept, 0 broken.` and each deliberate violation listed in the tasks SHALL break the named contract.
5. THE Entry_Point SHALL serve stdio only: it SHALL open no listener and accept no transport option.
6. IF configuration is invalid or a collaborator cannot be built, THEN THE Entry_Point SHALL write one redacted line to stderr, nothing to stdout, and return 1.

### Requirement 4: Clean stdio and no leaks

**User Story:** As an operator, I want the protocol stream to carry only protocol and the logs to carry no secrets or question text, so that the server works in every client and leaks nothing.

#### Acceptance Criteria

1. WHILE the server runs, stdout SHALL carry only newline-delimited JSON-RPC messages encoded as UTF-8, and nothing else. On Windows the SDK ends each line with CRLF; a carriage return is accepted only as part of that CRLF.
2. THE Entry_Point SHALL call `configure_logging` with `stream=sys.stderr` before it constructs the MCP_Server, so all log records go to stderr as redacted JSON lines.
3. A Sentinel secret, a Sentinel question and a Sentinel exception message SHALL NOT appear on stdout or stderr, except that the question and evidence text a tool returns on purpose appear in that tool's result on stdout.
4. THE only log fields that refer to a question SHALL be `question_len` (existing) and none added by this spec.

### Requirement 5: Kiro configuration and documentation

**User Story:** As a new user, I want a ready Kiro entry and a short guide, so that I can connect Kiro to the ghost in minutes.

#### Acceptance Criteria

1. THE file `.kiro/settings/mcp.json` SHALL define one server entry using only fields that Kiro documents (`command`, `args`, `env`, `disabled`, `autoApprove`, `disabledTools`), SHALL hold no key, token or non-empty secret value, and SHALL leave `autoApprove` empty.
2. THE Entry_Point SHALL find the repository `.env` from its own file path, not from the working directory, because Kiro documents no `cwd` field.
3. THE file `docs/DEV_SETUP.md` SHALL gain a section "Use the ghost from Kiro" with PowerShell steps: install the extra, start the database, ingest the bundle, check the entry, reconnect in Kiro, call each tool, and fix the common failures.
4. A manual step SHALL confirm in Kiro that both tools are listed and that `read_evidence` works without any Anthropic call; the `ask_priya` live call SHALL be a user step.
