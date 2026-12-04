# Design: byo-ghost

## Overview

`scripts/git_to_bundle.py` runs `git log` once, parses the output, writes a bundle, and validates
it with the project's reader. Nothing under `backend/src` changes.

## Layering

`scripts/` is outside the import-linter layer stack (like `eval_golden.py`). Allowed edges for
the script: stdlib, `recromancer.ingest.bundle.read_bundle`, `recromancer.ingest_cli.make_fetch`,
`recromancer.domain.errors.BundleError`. No `src` module imports the script. The script is
type-checked because `mypy_path` and `pythonpath` already include `../scripts` and the tests
import it. No new home is needed in structure.md (`scripts/` is listed).

## Git call (one subprocess)

```
git -c core.quotepath=off -C <repo> log --no-merges --no-color -n <limit>
    --author=<pattern> --encoding=UTF-8 --name-only
    --format=%x1e%H%x1f%at%x1f%aN%x1f%s%x1f%b%x1f
```

- Records split on `\x1e`; fields on `\x1f` (5 fields, the remainder is the file list).
- Email placeholders (`%ae`, `%aE`) are never requested.
- `--author` is passed as one `--author=PATTERN` argument, so a pattern cannot become an option.
- `--author` matches "Name <email>" as a regex, so a pattern may match an email. Commits whose
  name converts to more than one handle make the run fail (Requirement 2.5).
- Timeout 50 s. Output decoded as UTF-8 with `errors="replace"`. Control characters other than
  newline and tab are removed from text fields.

## Mapping

| Bundle field | Value |
|---|---|
| bundle_id | `--bundle-id`, default `<handle>-git`; must match item id pattern; not `ledgerline` |
| subject.handle | handle of the git name: lowercase, runs of non `[A-Za-z0-9]` become `-`, trimmed, at most 39 chars |
| subject.display_name | git author name (scrubbed of emails) |
| fictional | `false` |
| item id | `commit-<first 12 hex of hash>`; the full 40 hex on a collision |
| item author | the handle |
| timestamp | `%at` as `YYYY-MM-DDTHH:MM:SSZ` UTC |
| title | subject, 300 chars max, `(no subject)` if empty |
| body | body, then `Files changed:` and up to 200 names (then `... and N more`), 100000 chars max |
| path | `commits/<item id>.json` (the item needs exactly one of `url` and `path`; no remote URL is assumed) |
| references | `[]` |

Manifest entries are `{"path", "kind": "commit"}`, ordered as git prints them (newest first).
Files: UTF-8, LF, no BOM, `json.dumps(indent=2, ensure_ascii=False)`.

## Email scrub

One regex replaces `<...@...>` and any `\S+@\S+\.\S+` with `[email removed]` in the name,
subject, body and file names. Names with `@` therefore never reach disk.

## Control flow and errors

`main(argv, *, stdout, stderr, runner)` returns an int. `runner` defaults to `subprocess.run` so a
test could inject one, but the focused tests use real git. A custom `ArgumentParser.error` raises
`_UsageError`, so usage failures are one line, not argparse's multi-line text. Every failure goes
through `_fail(message)`: one ASCII line, exit 2. No error text includes an author pattern, a
commit message, an email or git's stderr (only the git exit code).

Checks in order: arguments, repo directory exists, bundle id valid, out dir absent or empty,
git run, parse, at least one commit, one handle, write, `read_bundle(make_fetch(out))`.

## Safe defaults and Windows

- Fail closed: refuses a non-empty output directory (no overwrite) and the id `ledgerline`.
- Production forbids nothing new here; the script touches no database, no env, no `.env`.
- Windows: PowerShell commands only, no BOM written, console output ASCII only (no paths or
  names echoed; the handle is ASCII by construction), `-C` handles drive letters.

## Properties and tests

Example tests only (no Hypothesis; the scrub regex and handle conversion are small and covered
by named cases, including a hostile name).

| Test | Proves |
|---|---|
| only_chosen_author_exported | 2.3, 2.5 (filter) |
| no_email_in_any_output | 2.4 (files, stdout, stderr) |
| reader_accepts_output | 2.6 |
| limit_limits_count | 2.1 |
| missing_repo / empty_result / nonempty_out / bad_limit exit 2 with one line | 2.7 |
| success_line_is_ascii | 2.8 |
| two_names_match_fails | 2.5 |

## Risks (facts verified by the first task that uses them)

- git format placeholders (`%H %at %aN %s %b %x1e %x1f`), `--name-only` layout, and
  `core.quotepath`: verified by the exporter task through the real-git tests.
- The reader's handle rule and `ledgerline_dir`/`make_fetch` signatures: read from source in
  task 1 (done while writing the Guide).
- Windows `git` autocrlf may change body line endings: the reader normalises them.

## Open questions

- The UI still says Priya and cannot show another name. Recorded as not supported in the Guide.
- Embedding runs locally; the question and snippets go to Anthropic. Recorded in the Guide.
