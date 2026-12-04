# Requirements: byo-ghost (bring your own ghost)

## Introduction

A team can turn the commit history of a local git repository into an Evidence_Bundle for one
departed author, ingest it under its own bundle id, and ask that one author questions. The
exporter makes no network call and needs no token. Sources: the bundle reader
(`ingest/bundle.py`), the disk fetch and CLI (`ingest_cli.py`), `RECROMANCER_CHAT_BUNDLE_ID`.

Out of scope: pull requests, reviews, issues, diff text, a configurable ghost name in the UI
(it still says Priya), a hosted connector, and any change to `backend/src`.

## Glossary

- **Exporter**: `scripts/git_to_bundle.py`.
- **Handle**: the bundle author handle, which must match `[A-Za-z0-9][A-Za-z0-9-]{0,38}`.
- **Guide**: `docs/BRING_YOUR_OWN_GHOST.md`.

## Requirement 1: Guide derived from the code

**User story:** As a team lead, I want one document that tells me exactly how to build and use my
own bundle, so that I do not guess the schema.

### Acceptance Criteria

1. THE Guide SHALL describe the folder layout, the manifest fields, the item fields, the accepted
   kinds, and the limits, each taken from `ingest/bundle.py` (including the handle rule that
   forbids spaces, the https-or-path rule, no BOM, UTF-8 only).
2. THE Guide SHALL show how to ingest into a separate bundle id with `python -m
   recromancer.ingest_cli <dir>`, and how to point the API and the MCP server at it with
   `RECROMANCER_CHAT_BUNDLE_ID`.
3. THE Guide SHALL state that PR reviews, issues and a configurable ghost name are not supported
   (the UI still says Priya), and that embedding runs locally while the question and the
   retrieved snippets go to the Anthropic API.
4. THE Guide SHALL state that the Exporter writes commit items only and records the git author
   name as a handle, never the email.

## Requirement 2: Exporter

**User story:** As an engineer, I want one command that converts my repo history into a bundle,
so that I can ask a departed colleague's ghost questions.

### Acceptance Criteria

1. THE Exporter SHALL accept `--repo PATH`, `--author PATTERN`, `--out DIR`, optional
   `--bundle-id ID` and optional `--limit N` (default 500, range 1 to 5000).
2. THE Exporter SHALL call git only through `subprocess` with an argument list, never with
   `shell=True`, and SHALL make no network call and read no token.
3. FOR each commit by the author, THE Exporter SHALL write one `commit` item with the hash, the
   UTC date, the subject, the body, and the changed file names, and no diff text.
4. THE Exporter SHALL set each item author and the manifest subject handle to the git author
   name converted to a Handle, and SHALL NOT write any email address to any output file;
   email-like text in a subject or body SHALL be replaced by `[email removed]`.
5. IF the pattern matches commits under more than one author name, THEN THE Exporter SHALL fail
   and name no email.
6. THE Exporter SHALL write `manifest.json` and `commits/<item-id>.json` as UTF-8 without BOM
   and then validate the result with the real `read_bundle` and `make_fetch`.
7. IF an argument is invalid, the repo is missing, git is missing or fails, no commit matches,
   the output directory is not empty, the bundle id is invalid or is `ledgerline`, or validation
   fails, THEN THE Exporter SHALL write exactly one ASCII line to stderr, nothing to stdout, and
   exit with code 2.
8. ON success THE Exporter SHALL print one ASCII line with the item count and the bundle id, and
   exit with code 0.

## Requirement 3: Tests

**User story:** As a maintainer, I want tests that build a real temporary repository, so that the
exporter is proven against real git output.

### Acceptance Criteria

1. THE tests SHALL build a temporary git repository with two authors and several commits, and
   SHALL skip with a reason when `git` is not on PATH.
2. THE tests SHALL prove that only the chosen author's commits are exported (2.3, 2.5).
3. THE tests SHALL prove that no email appears in any output file, in stdout, or in stderr, with
   an email planted in a commit body trailer (2.4).
4. THE tests SHALL prove that `read_bundle` accepts the output and that `--limit` limits the
   count (2.1, 2.6).
5. THE tests SHALL prove that a missing repo, an empty result, a non-empty output directory and
   an invalid argument each exit 2 with exactly one stderr line (2.7).

## Requirement 4: Pointer and mutation proofs

**User story:** As a reviewer, I want evidence that the two safety rules are actually tested.

### Acceptance Criteria

1. THE file `docs/DEV_SETUP.md` SHALL gain a short pointer to the Guide, appended without
   changing existing text.
2. THE author filter and the no-email rule SHALL each be mutated once, the focused tests SHALL
   fail under each mutation, and the exporter SHALL be restored byte for byte, proven by equal
   SHA-256 before and after.
