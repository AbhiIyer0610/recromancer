"""Tests for scripts/git_to_bundle.py against a real temporary git repository.

No network: git runs locally on a repository built inside the test.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import git_to_bundle
import pytest

from recromancer.ingest.bundle import read_bundle
from recromancer.ingest_cli import make_fetch

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None, reason="git is not on PATH"
)

JANE = "Jane Doe"
JANE_EMAIL = "jane.doe@secret-corp.example"
BOB = "Bob Roe"
BOB_EMAIL = "bob.roe@other-corp.example"
TRAILER_EMAIL = "pair.partner@trailer.example"
BARE_EMAIL = "reach.me@inline.example"
ALL_EMAILS = (JANE_EMAIL, BOB_EMAIL, TRAILER_EMAIL, BARE_EMAIL)


def _git(repo: Path, who: tuple[str, str] | None, when: int, *args: str) -> None:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("GIT_")
    }
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_SYSTEM"] = os.devnull
    if who is not None:
        name, email = who
        stamp = f"{1_700_000_000 + when} +0000"
        env.update(
            GIT_AUTHOR_NAME=name,
            GIT_AUTHOR_EMAIL=email,
            GIT_COMMITTER_NAME=name,
            GIT_COMMITTER_EMAIL=email,
            GIT_AUTHOR_DATE=stamp,
            GIT_COMMITTER_DATE=stamp,
        )
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env=env,
    )


def _commit(
    repo: Path,
    who: tuple[str, str],
    when: int,
    filename: str,
    message: str,
) -> None:
    target = repo / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"change {when}\n", encoding="utf-8")
    _git(repo, who, when, "add", "--", filename)
    _git(repo, who, when, "-c", "commit.gpgsign=false", "commit", "-m", message)


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("repo")
    _git(root, None, 0, "init", "-q")
    jane = (JANE, JANE_EMAIL)
    bob = (BOB, BOB_EMAIL)
    _commit(root, jane, 10, "src/a.py", "Add matcher\n\nMatch by reference first.")
    _commit(root, bob, 20, "src/b.py", "Bob adds b")
    _commit(
        root,
        jane,
        30,
        "docs/notes.md",
        "Document retries\n\nBecause timeouts hurt.\n\n"
        f"Co-authored-by: Pair <{TRAILER_EMAIL}>\n"
        f"Ask me at {BARE_EMAIL} if unsure.",
    )
    _commit(root, bob, 40, "src/c.py", "Bob adds c")
    _commit(root, jane, 50, "src/d.py", "Drop the cache")
    return root


def _run(argv: Sequence[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = git_to_bundle.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _export(
    repo: Path, out: Path, *extra: str, author: str = JANE
) -> tuple[int, str, str]:
    return _run(["--repo", str(repo), "--author", author, "--out", str(out), *extra])


def _all_text(directory: Path) -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    )


def test_only_the_chosen_authors_commits_are_exported(
    repo: Path, tmp_path: Path
) -> None:
    out = tmp_path / "bundle"
    code, stdout, stderr = _export(repo, out)
    assert (code, stderr) == (0, "")
    assert stdout.strip() == "exported 3 commits as bundle jane-doe-git"
    bundle = read_bundle(make_fetch(out))
    assert bundle.subject.handle == "jane-doe"
    assert bundle.subject.display_name == JANE
    assert bundle.fictional is False
    assert len(bundle.items) == 3
    assert {item.author for item in bundle.items} == {"jane-doe"}
    assert {item.kind for item in bundle.items} == {"commit"}
    titles = {item.title for item in bundle.items}
    assert titles == {"Add matcher", "Document retries", "Drop the cache"}
    text = _all_text(out)
    assert "Bob adds" not in text
    assert BOB not in text


def test_items_carry_files_date_and_no_diff_text(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "bundle"
    assert _export(repo, out)[0] == 0
    items = {item.title: item for item in read_bundle(make_fetch(out)).items}
    matcher = items["Add matcher"]
    assert "Match by reference first." in matcher.body
    assert "Files changed:\n- src/a.py" in matcher.body
    assert matcher.path == f"commits/{matcher.id}.json"
    assert matcher.url is None
    assert matcher.timestamp.isoformat() == "2023-11-14T22:13:30+00:00"
    assert "change 10" not in _all_text(out)


def test_no_email_appears_in_any_output(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "bundle"
    code, stdout, stderr = _export(repo, out)
    assert code == 0
    everything = _all_text(out) + stdout + stderr
    for email in ALL_EMAILS:
        assert email not in everything
    assert "@" not in everything
    assert git_to_bundle.EMAIL_PLACEHOLDER in everything


def test_output_files_are_utf8_without_bom(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "bundle"
    assert _export(repo, out)[0] == 0
    for path in out.rglob("*.json"):
        data = path.read_bytes()
        assert not data.startswith(b"\xef\xbb\xbf")
        assert b"\r" not in data
        json.loads(data.decode("utf-8"))


def test_the_real_reader_accepts_the_output_and_bundle_id_option(
    repo: Path, tmp_path: Path
) -> None:
    out = tmp_path / "bundle"
    code, stdout, _ = _export(repo, out, "--bundle-id", "team-ghost")
    assert code == 0
    assert stdout.strip() == "exported 3 commits as bundle team-ghost"
    assert read_bundle(make_fetch(out)).bundle_id == "team-ghost"


def test_limit_keeps_only_the_newest_commits(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "bundle"
    code, stdout, _ = _export(repo, out, "--limit", "2")
    assert code == 0
    assert stdout.startswith("exported 2 commits")
    titles = {item.title for item in read_bundle(make_fetch(out)).items}
    assert titles == {"Document retries", "Drop the cache"}


def _one_line_failure(result: tuple[int, str, str]) -> str:
    code, stdout, stderr = result
    assert code == 2
    assert stdout == ""
    assert stderr.endswith("\n")
    assert len(stderr.splitlines()) == 1
    assert stderr.isascii()
    return stderr


def test_missing_repo_exits_2_with_one_line(tmp_path: Path) -> None:
    stderr = _one_line_failure(_export(tmp_path / "nope", tmp_path / "out"))
    assert "--repo" in stderr
    assert not (tmp_path / "out").exists()


def test_empty_result_exits_2_with_one_line(repo: Path, tmp_path: Path) -> None:
    stderr = _one_line_failure(_export(repo, tmp_path / "out", author="Nobody Here"))
    assert "no commits" in stderr
    assert "Nobody Here" not in stderr
    assert not (tmp_path / "out").exists()


def test_a_pattern_matching_two_names_exits_2(repo: Path, tmp_path: Path) -> None:
    result = _export(repo, tmp_path / "out", author="example")
    stderr = _one_line_failure(result)
    assert "exactly one author" in stderr
    for email in ALL_EMAILS:
        assert email not in stderr
    assert not (tmp_path / "out").exists()


def test_non_empty_output_directory_exits_2_and_is_untouched(
    repo: Path, tmp_path: Path
) -> None:
    out = tmp_path / "bundle"
    out.mkdir()
    (out / "keep.txt").write_text("keep", encoding="utf-8")
    _one_line_failure(_export(repo, out))
    assert [p.name for p in out.iterdir()] == ["keep.txt"]


@pytest.mark.parametrize("limit", ["0", "5001", "-1", "abc", ""])
def test_bad_limit_exits_2(repo: Path, tmp_path: Path, limit: str) -> None:
    _one_line_failure(_export(repo, tmp_path / "out", "--limit", limit))


@pytest.mark.parametrize("bundle_id", ["ledgerline", "Bad Id", "ab"])
def test_bad_or_reserved_bundle_id_exits_2(
    repo: Path, tmp_path: Path, bundle_id: str
) -> None:
    _one_line_failure(_export(repo, tmp_path / "out", "--bundle-id", bundle_id))
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "argv",
    [[], ["--repo", "x"], ["--repo", "x", "--author", "a", "--out", "o", "--zzz", "1"]],
)
def test_usage_errors_exit_2_with_one_line(argv: list[str]) -> None:
    _one_line_failure(_run(argv))


def test_not_a_git_repository_exits_2_with_one_line(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    stderr = _one_line_failure(_export(plain, tmp_path / "out"))
    assert "git log failed" in stderr


@pytest.mark.parametrize(
    ("name", "handle"),
    [
        ("Jane Doe", "jane-doe"),
        ("  Zoe  O'Neil-Smith ", "zoe-o-neil-smith"),
        ("A" * 80, "a" * 39),
        ("!!!", ""),
        ("x@y.example", "email-removed"),
    ],
)
def test_to_handle_cases(name: str, handle: str) -> None:
    assert git_to_bundle.to_handle(name) == handle


def test_scrub_replaces_angle_and_bare_emails() -> None:
    text = "A <a@b.example> and c@d.example and plain"
    assert (
        git_to_bundle.scrub(text) == "A [email removed] and [email removed] and plain"
    )
