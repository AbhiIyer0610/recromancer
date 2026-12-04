# Bring your own ghost

Turn the commit history of a local git repository into a Recromancer bundle, ingest it under its
own bundle id, and ask questions of one departed author. The answers still come only from the
recorded commits, and the UI still says it is an AI reconstruction.

This guide is derived from `backend/src/recromancer/ingest/bundle.py` (the bundle reader),
`backend/src/recromancer/ingest_cli.py` (the disk loader) and `backend/src/recromancer/config.py`.

## What is not supported

- Pull requests, PR reviews and issues. The exporter writes commits only. The bundle format accepts
  other kinds (see below), but you would have to write those files by hand.
- Diff text. The exporter records the commit message and the changed file names, not the code.
- A configurable ghost name in the UI. The UI still says Priya whoever the subject is. The answers
  and citations come from your bundle, but the label in the UI does not change.
- Several authors in one bundle. A bundle has one subject.
- Network connectors. Nothing here reads GitHub or any remote.

## Privacy: what leaves your machine

- The exporter calls only local `git`. It makes no network call and needs no token.
- Embedding runs locally (fastembed) when you ingest and when you ask.
- When you ask a question, the question and the retrieved snippets of your commits are sent to
  the Anthropic API to write the answer. Only export history you are allowed to send there.
- The exporter records the git author name as a handle and never writes the email address. Email
  text found in a subject or body is replaced by `[email removed]`.

## Quick path

Run from the repository root in PowerShell, with the venv active.

```powershell
python scripts\git_to_bundle.py --repo . --author "Jane Doe" --out build\jane-bundle
```

Then ingest it (this writes to the database named in your `.env`):

```powershell
cd backend
python -m recromancer.ingest_cli ..\build\jane-bundle
```

Arguments of the exporter:

| Argument | Meaning |
|---|---|
| `--repo PATH` | Local git repository (a directory). |
| `--author PATTERN` | Passed to `git log --author`. Git matches it as a regular expression against `Name <email>`, so a pattern can match an email. If the matches carry more than one author name, the exporter stops. |
| `--out DIR` | Output directory. It must not exist or must be empty. |
| `--bundle-id ID` | Optional. Default is `<handle>-git`. Must match `[a-z0-9][a-z0-9._-]{2,63}`. `ledgerline` is refused so the sample bundle is never replaced. |
| `--limit N` | Optional. Newest N commits, default 500, range 1 to 5000. |

Exit code 0 prints one line with the item count. Any problem prints one line on stderr and exits
with code 2. Merge commits are skipped.

## Folder layout

```
<bundle-dir>/
  manifest.json
  commits/<item-id>.json        one file per commit (the exporter writes these)
  docs/<name>.md                optional, hand-written (kind "doc")
  pull_requests/ reviews/ issues/   optional, hand-written, any folder name works
```

Every file must be listed in `manifest.json`. A path is bundle-relative, uses `/`, has no empty,
`.` or `..` segment, no drive letter and no backslash. A path may be listed only once. Files must
be UTF-8 without a byte order mark (PowerShell `>` writes UTF-16 or a BOM; do not use it).

## manifest.json

```json
{
  "bundle_id": "jane-doe-git",
  "schema_version": 1,
  "subject": { "handle": "jane-doe", "display_name": "Jane Doe" },
  "fictional": false,
  "files": [
    { "path": "commits/commit-0123456789ab.json", "kind": "commit" }
  ]
}
```

All five top-level fields are required and unknown fields are rejected. Duplicate JSON keys are
rejected.

| Field | Rule |
|---|---|
| `bundle_id` | Matches `[a-z0-9][a-z0-9._-]{2,63}`. |
| `schema_version` | The integer `1`. |
| `subject.handle` | Matches `[A-Za-z0-9][A-Za-z0-9-]{0,38}`: letters, digits and hyphens only, 1 to 39 characters, no spaces. |
| `subject.display_name` | A string. |
| `fictional` | A boolean. |
| `files` | An array of at most 5000 entries. |

A `doc` entry must also carry `id`, `author`, `timestamp` and `title` in the manifest, because the
Markdown file has no metadata of its own.

## Item files (kinds other than doc)

```json
{
  "id": "commit-0123456789ab",
  "kind": "commit",
  "author": "jane-doe",
  "timestamp": "2025-03-18T16:40:09Z",
  "title": "Match settlement lines by reference",
  "body": "Message body.\n\nFiles changed:\n- src/matcher.py",
  "references": [],
  "path": "commits/commit-0123456789ab.json"
}
```

| Field | Rule |
|---|---|
| `id` | Matches `[a-z0-9][a-z0-9._-]{2,63}`, unique in the bundle. |
| `kind` | One of `commit`, `pull_request`, `review`, `issue`, `doc`. Must equal the manifest entry. |
| `author` | A handle (same rule as `subject.handle`). Must be the subject, except a `review` may be by someone else if it references an item by the subject. |
| `timestamp` | UTC, exactly `YYYY-MM-DDTHH:MM:SSZ`. |
| `title` | 1 to 300 characters. |
| `body` | A string, at most 200000 characters (may be empty). |
| `references` | Array of item ids that exist in the bundle, at most 100. |
| `url` or `path` | Exactly one of them. `url` must be `https`. `path` follows the path rule above. The exporter uses `path` because a local repo has no public URL. |

No other field is allowed. No value may contain a NUL character or an unpaired surrogate.

Size limits: `manifest.json` at most 262144 bytes, each item file at most 1048576 bytes.
Line endings are normalised to LF.

The first rule that fails stops the read, and the message names the file and the field, never the
value.

## Ingest into its own bundle id

The ingest command reads the bundle id from the manifest, so a separate id keeps your ghost apart
from the Ledgerline sample.

```powershell
cd backend
python -m recromancer.ingest_cli ..\build\jane-bundle
```

It prints `items=<n> chunks=<n> unchanged=<n> absent=<n>` on success and one redacted line on
stderr on failure. It needs the database and embedder settings from `.env`.

## Ask your ghost

The API and the MCP server both read `RECROMANCER_CHAT_BUNDLE_ID` through `Settings.from_env`
(default `ledgerline`). A variable already set in the process wins over `.env`.

```powershell
$env:RECROMANCER_CHAT_BUNDLE_ID = "jane-doe-git"
```

Start the API from that same PowerShell window so it sees the variable. For the MCP server, put it
in the `env` block of the server entry in `.kiro/settings/mcp.json`:

```json
"env": { "RECROMANCER_CHAT_BUNDLE_ID": "jane-doe-git" }
```

Evidence lookups are scoped to the configured bundle id, so the sample bundle and your bundle do
not mix.
