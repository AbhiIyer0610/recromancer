"""Rules for ``.kiro/settings/mcp.json`` (tracked, watched by the secret-scan hook).

``check_config`` holds the rules. The tests run it on the intended entry and on bad
variants (always), and on the real file once it exists. The real-file test is skipped
only while the file has not been created.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = REPO_ROOT / ".kiro" / "settings" / "mcp.json"
ALLOWED_FIELDS = {
    "command",
    "args",
    "env",
    "disabled",
    "autoApprove",
    "disabledTools",
}
_KEY_LIKE = re.compile(r"[A-Za-z0-9+/=_-]{40,}")
_SECRET_NAME = re.compile(r"(API_KEY|PASSWORD|SECRET)$", re.IGNORECASE)

INTENDED: dict[str, Any] = {
    "mcpServers": {
        "recromancer": {
            "command": ".venv/Scripts/python.exe",
            "args": ["-m", "recromancer.mcp_cli"],
            "env": {},
            "disabled": False,
            "autoApprove": [],
        }
    }
}


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (str(k), *_strings(v))]
    if isinstance(value, list):
        return [s for item in value for s in _strings(item)]
    return []


def check_config(raw: bytes) -> list[str]:
    """Return the rule violations of a config file's bytes (empty when it is fine)."""
    problems: list[str] = []
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append("starts with a BOM")
    data = json.loads(raw.decode("utf-8-sig"))
    servers = data.get("mcpServers", {})
    if list(servers) != ["recromancer"]:
        problems.append("expected exactly one server named recromancer")
        return problems
    entry = servers["recromancer"]
    if set(entry) - ALLOWED_FIELDS:
        problems.append("field outside the documented set")
    if entry.get("args") != ["-m", "recromancer.mcp_cli"]:
        problems.append("args must be -m recromancer.mcp_cli")
    if entry.get("autoApprove") != []:
        problems.append("autoApprove must be empty")
    for name, value in (entry.get("env") or {}).items():
        if _SECRET_NAME.search(name):
            problems.append("env name looks like a secret")
        if value != "" and ("${" in str(value) or _KEY_LIKE.search(str(value))):
            problems.append("env value looks like a secret or a reference")
    for text in _strings(entry):
        if "sk-ant" in text:
            problems.append("contains sk-ant")
        if _KEY_LIKE.search(text):
            problems.append("contains a key-like run")
    return problems


def _dump(data: dict[str, Any]) -> bytes:
    return json.dumps(data, indent=2).encode("utf-8")


def test_intended_entry_is_clean() -> None:
    assert check_config(_dump(INTENDED)) == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        (lambda e: e.update(cwd="."), "documented set"),
        (lambda e: e.update(autoApprove=["ask_priya"]), "autoApprove"),
        (lambda e: e.update(args=["recromancer.mcp_cli"]), "args"),
        (lambda e: e["env"].update(ANTHROPIC_API_KEY="x"), "secret"),
        (lambda e: e["env"].update(RECROMANCER_ADMIN_SECRET=""), "secret"),
        (lambda e: e["env"].update(TOKEN="${SOME_TOKEN}"), "reference"),
        (lambda e: e["env"].update(TOKEN="a" * 40), "secret or a reference"),
        (lambda e: e.update(command="sk-ant-example"), "sk-ant"),
        (lambda e: e.update(command="b" * 41), "key-like"),
    ],
)
def test_bad_variants_are_flagged(mutate: Any, fragment: str) -> None:
    data = copy.deepcopy(INTENDED)
    mutate(data["mcpServers"]["recromancer"])
    problems = check_config(_dump(data))
    assert any(fragment in p for p in problems), problems


def test_bom_is_flagged() -> None:
    assert "starts with a BOM" in check_config(b"\xef\xbb\xbf" + _dump(INTENDED))


def test_extra_server_is_flagged() -> None:
    data = copy.deepcopy(INTENDED)
    data["mcpServers"]["other"] = {"command": "x"}
    assert check_config(_dump(data))


def test_real_config_file_follows_the_rules() -> None:
    if not CONFIG_PATH.is_file():
        pytest.skip(".kiro/settings/mcp.json has not been created yet")
    assert check_config(CONFIG_PATH.read_bytes()) == []
