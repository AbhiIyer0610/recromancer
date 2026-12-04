"""Export one author's commits from a local git repository as a Recromancer bundle.

Usage:
    python scripts/git_to_bundle.py --repo PATH --author PATTERN --out DIR
        [--bundle-id ID] [--limit N]

Calls only local ``git log`` through ``subprocess`` with an argument list, never a
shell. Makes no network call and reads no token or environment setting. Writes commit
items only: hash, UTC date, subject, body and changed file names, never diff text and
never an email. The result is validated with the project's bundle reader before the
script reports success.

Exit codes: 0 success (one line on stdout), 2 any failure (one ASCII line on stderr).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, NoReturn, TextIO

from recromancer.domain.errors import BundleError
from recromancer.ingest.bundle import ITEM_ID_PATTERN, read_bundle
from recromancer.ingest_cli import make_fetch

DEFAULT_LIMIT: Final = 500
MAX_LIMIT: Final = 5000
GIT_TIMEOUT_SECONDS: Final = 50
HANDLE_MAX: Final = 39
TITLE_MAX: Final = 300
BODY_MAX: Final = 100_000
FILES_MAX: Final = 200
EMAIL_PLACEHOLDER: Final = "[email removed]"
PROTECTED_BUNDLE_ID: Final = "ledgerline"

_RECORD_SEP: Final = "\x1e"
_FIELD_SEP: Final = "\x1f"
_FORMAT: Final = "%x1e%H%x1f%at%x1f%aN%x1f%s%x1f%b%x1f"
_EMAIL_ANGLE: Final = re.compile(r"<[^<>\s]*@[^<>\s]*>")
_EMAIL_BARE: Final = re.compile(r"\S+@\S+\.\S+")
_CONTROL: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_NON_HANDLE: Final = re.compile(r"[^a-z0-9]+")


class _Failure(Exception):
    """A user-facing failure; the message is one ASCII line."""


class _OneLineParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _Failure("usage: git_to_bundle.py --repo PATH --author PATTERN --out DIR")


def _ascii_line(message: str) -> str:
    return " ".join(message.encode("ascii", "replace").decode("ascii").split())


def scrub(text: str) -> str:
    """Remove control characters and replace any email-like text."""
    cleaned = _CONTROL.sub("", text)
    cleaned = _EMAIL_ANGLE.sub(EMAIL_PLACEHOLDER, cleaned)
    return _EMAIL_BARE.sub(EMAIL_PLACEHOLDER, cleaned)


def to_handle(name: str) -> str:
    """Convert a git author name to a bundle handle ([A-Za-z0-9-], at most 39)."""
    folded = _NON_HANDLE.sub("-", scrub(name).lower()).strip("-")
    return folded[:HANDLE_MAX].strip("-")


def _parse_limit(value: str) -> int:
    try:
        limit = int(value)
    except ValueError:
        raise _Failure("--limit must be an integer from 1 to 5000") from None
    if not 1 <= limit <= MAX_LIMIT:
        raise _Failure("--limit must be an integer from 1 to 5000")
    return limit


def _build_parser() -> argparse.ArgumentParser:
    parser = _OneLineParser(prog="git_to_bundle.py", add_help=False, allow_abbrev=False)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--author", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--bundle-id", default=None)
    parser.add_argument("--limit", default=str(DEFAULT_LIMIT))
    return parser


class _Commit:
    __slots__ = ("author", "body", "files", "hash", "timestamp", "title")

    def __init__(
        self,
        hash: str,
        timestamp: datetime,
        author: str,
        title: str,
        body: str,
        files: tuple[str, ...],
    ) -> None:
        self.hash = hash
        self.timestamp = timestamp
        self.author = author
        self.title = title
        self.body = body
        self.files = files


def _run_git(repo: Path, pattern: str, limit: int) -> str:
    command = [
        "git",
        "-c",
        "core.quotepath=off",
        "-C",
        str(repo),
        "log",
        "--no-merges",
        "--no-color",
        "-n",
        str(limit),
        f"--author={pattern}",
        "--encoding=UTF-8",
        "--name-only",
        f"--format={_FORMAT}",
    ]
    try:
        done = subprocess.run(  # noqa: S603 - fixed argument list, no shell
            command,
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        raise _Failure("git was not found on PATH") from None
    except subprocess.TimeoutExpired:
        raise _Failure("git log timed out") from None
    except OSError:
        raise _Failure("git could not be started") from None
    if done.returncode != 0:
        raise _Failure(f"git log failed with exit code {done.returncode}")
    return done.stdout.decode("utf-8", errors="replace")


def parse_log(text: str) -> list[_Commit]:
    commits: list[_Commit] = []
    for record in text.split(_RECORD_SEP):
        if not record.strip():
            continue
        parts = record.split(_FIELD_SEP, 5)
        if len(parts) != 6:
            raise _Failure("unexpected git log output")
        sha, stamp, name, subject, body, tail = parts
        try:
            moment = datetime.fromtimestamp(int(stamp), UTC)
        except (ValueError, OverflowError, OSError):
            raise _Failure("unexpected git log output") from None
        files = tuple(
            dict.fromkeys(
                scrub(line.strip()) for line in tail.splitlines() if line.strip()
            )
        )
        commits.append(
            _Commit(
                sha.strip(),
                moment,
                scrub(name).strip(),
                scrub(subject).strip(),
                scrub(body).strip(),
                files,
            )
        )
    return commits


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _item_body(commit: _Commit) -> str:
    parts = [commit.body] if commit.body else []
    if commit.files:
        shown = commit.files[:FILES_MAX]
        lines = ["Files changed:", *(f"- {name}" for name in shown)]
        if len(commit.files) > len(shown):
            lines.append(f"... and {len(commit.files) - len(shown)} more")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)[:BODY_MAX]


def _unique_ids(commits: Sequence[_Commit]) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for commit in commits:
        short = f"commit-{commit.hash[:12].lower()}"
        item_id = short if short not in seen else f"commit-{commit.hash.lower()}"
        seen.add(item_id)
        ids.append(item_id)
    return ids


def _write_text(path: Path, document: object) -> None:
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def write_bundle(
    commits: Sequence[_Commit],
    handle: str,
    display_name: str,
    bundle_id: str,
    out: Path,
) -> int:
    ids = _unique_ids(commits)
    entries: list[dict[str, str]] = []
    for commit, item_id in zip(commits, ids, strict=True):
        rel = f"commits/{item_id}.json"
        item: dict[str, object] = {
            "id": item_id,
            "kind": "commit",
            "author": handle,
            "timestamp": _stamp(commit.timestamp),
            "title": commit.title[:TITLE_MAX] or "(no subject)",
            "body": _item_body(commit),
            "references": [],
            "path": rel,
        }
        _write_text(out / rel, item)
        entries.append({"path": rel, "kind": "commit"})
    manifest: dict[str, object] = {
        "bundle_id": bundle_id,
        "schema_version": 1,
        "subject": {"handle": handle, "display_name": display_name},
        "fictional": False,
        "files": entries,
    }
    _write_text(out / "manifest.json", manifest)
    return len(entries)


def _check_out_dir(out: Path) -> None:
    if out.exists():
        if not out.is_dir():
            raise _Failure("--out exists and is not a directory")
        if any(out.iterdir()):
            raise _Failure("--out must be empty or not exist yet")


def _run(argv: Sequence[str]) -> tuple[int, str]:
    args = _build_parser().parse_args(list(argv))
    limit = _parse_limit(args.limit)
    repo = Path(args.repo)
    if not repo.is_dir():
        raise _Failure("--repo is not a directory")
    if not args.author.strip():
        raise _Failure("--author must not be empty")
    out = Path(args.out)
    _check_out_dir(out)

    commits = parse_log(_run_git(repo, args.author, limit))
    if not commits:
        raise _Failure("no commits matched the author pattern")
    names = {commit.author for commit in commits}
    handles = {to_handle(name) for name in names}
    if len(handles) != 1 or "" in handles:
        raise _Failure(
            "the author pattern must match exactly one author name; "
            "narrow it (it is matched against name and email)"
        )
    handle = handles.pop()
    display_name = sorted(names)[0]

    bundle_id = args.bundle_id if args.bundle_id is not None else f"{handle}-git"
    if ITEM_ID_PATTERN.fullmatch(bundle_id) is None:
        raise _Failure("the bundle id must match [a-z0-9][a-z0-9._-]{2,63}")
    if bundle_id == PROTECTED_BUNDLE_ID:
        raise _Failure("the bundle id ledgerline is reserved for the sample bundle")

    write_bundle(commits, handle, display_name, bundle_id, out)
    try:
        bundle = read_bundle(make_fetch(out.resolve()))
    except BundleError as exc:
        raise _Failure(f"validation failed: {exc.message}") from None
    return len(bundle.items), bundle.bundle_id


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    out_stream = sys.stdout if stdout is None else stdout
    err_stream = sys.stderr if stderr is None else stderr
    try:
        count, bundle_id = _run(sys.argv[1:] if argv is None else argv)
    except _Failure as failure:
        err_stream.write(_ascii_line(str(failure)) + "\n")
        err_stream.flush()
        return 2
    out_stream.write(
        _ascii_line(f"exported {count} commits as bundle {bundle_id}") + "\n"
    )
    out_stream.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
