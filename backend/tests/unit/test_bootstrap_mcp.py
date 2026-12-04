"""Unit tests for ``bootstrap.ghost_tools`` (recromancer-mcp, task 5)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from recromancer import bootstrap
from recromancer.config import Settings
from recromancer.db.evidence_store import PostgresEvidenceStore
from recromancer.mcp.tools import GhostTools
from recromancer.service.ask import AskService
from tests.fakes import FakeEmbedder
from tests.fakes_api import FakeClock

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV = {
    "RECROMANCER_DATABASE_URL": "postgresql://app:pw12345678@db.example.test:5432/app",
    "RECROMANCER_CHAT_BUNDLE_ID": "custom-bundle",
}


class _FakePool:
    def __init__(self) -> None:
        self.open_calls: list[bool] = []
        self.closed = False

    def open(self, *, wait: bool, **_: Any) -> None:
        self.open_calls.append(wait)

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def wired(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"pool": _FakePool(), "ask_calls": []}
    monkeypatch.setattr(bootstrap, "build_pool", lambda url: state["pool"])
    monkeypatch.setattr(bootstrap, "build_embedder", lambda settings: FakeEmbedder())
    monkeypatch.setattr(
        bootstrap, "build_chat_model", lambda settings, *, clock: object()
    )
    original = bootstrap.build_ask_service

    def spy(settings: Settings, **kwargs: Any) -> AskService:
        state["ask_calls"].append((settings, kwargs))
        return original(settings, **kwargs)

    monkeypatch.setattr(bootstrap, "build_ask_service", spy)
    return state


def test_ghost_tools_wiring(wired: dict[str, Any]) -> None:
    settings = Settings.from_env(ENV)
    pool: _FakePool = wired["pool"]
    with bootstrap.ghost_tools(settings, clock=FakeClock()) as tools:
        assert isinstance(tools, GhostTools)
        assert pool.open_calls == [False]
        assert pool.closed is False
        assert tools._bundle_id == "custom-bundle"
        assert isinstance(tools._store, PostgresEvidenceStore)
        assert isinstance(tools._asker, AskService)
    assert pool.closed is True
    assert len(wired["ask_calls"]) == 1
    seen_settings, kwargs = wired["ask_calls"][0]
    assert seen_settings is settings
    assert kwargs["store"] is tools._store


def test_ghost_tools_closes_pool_on_error(wired: dict[str, Any]) -> None:
    settings = Settings.from_env(ENV)
    pool: _FakePool = wired["pool"]
    with pytest.raises(RuntimeError), bootstrap.ghost_tools(settings):
        raise RuntimeError("serving failed")
    assert pool.closed is True


def test_bootstrap_does_not_import_the_sdk() -> None:
    code = (
        "import sys, recromancer.bootstrap; sys.exit(1 if 'mcp' in sys.modules else 0)"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        capture_output=True,
        check=False,
        timeout=50,
    )
    assert completed.returncode == 0
