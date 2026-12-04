"""Unit tests for the MCP entry point (recromancer-mcp, task 5).

Collaborators are injected, ``dotenv_start`` always points at an empty directory (or
``load_dotenv`` is patched), so no ``.env`` is read and no server or network starts.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from mcp.server import MCPServer

from recromancer import mcp_cli
from recromancer.config import Settings
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.mcp.tools import GhostTools
from tests.fakes import FakeEvidenceStore
from tests.fakes_api import FakeClock, counter_ids
from tests.fakes_mcp import BUNDLE_ID, FakeAsker, answered

SECRET = "sk-test-SENTINEL-KEY-91f2c7"
DB_PASSWORD = "sentinelDbPassword4421"
ENV = {
    "RECROMANCER_DATABASE_URL": f"postgresql://app:{DB_PASSWORD}@db.example.test:5432/app",
    "RECROMANCER_ANTHROPIC_API_KEY": SECRET,
}


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


def _tools() -> GhostTools:
    return GhostTools(
        FakeAsker(answered(1)),
        FakeEvidenceStore(),
        bundle_id=BUNDLE_ID,
        new_id=counter_ids("req"),
    )


def _factory(
    tools: GhostTools, seen: list[tuple[Settings, object]]
) -> Callable[..., Any]:
    @contextmanager
    def factory(settings: Settings, *, clock: object) -> Iterator[GhostTools]:
        seen.append((settings, clock))
        yield tools

    return factory


def _run(
    tmp_path: Path,
    *,
    argv: list[str] | None = None,
    environ: dict[str, str] | None = None,
    factory: Callable[..., Any] | None = None,
    runner: Callable[[GhostTools], None] | None = None,
) -> tuple[int, str]:
    err = io.StringIO()
    code = mcp_cli.main(
        argv if argv is not None else [],
        environ=dict(ENV) if environ is None else environ,
        tools_factory=factory,
        server_runner=runner,
        stderr=err,
        clock=FakeClock(),
        dotenv_start=tmp_path / "no-repo-here",
    )
    return code, err.getvalue()


def test_success_path_serves_with_tools(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tools = _tools()
    seen: list[tuple[Settings, object]] = []
    served: list[GhostTools] = []
    code, err = _run(
        tmp_path, factory=_factory(tools, seen), runner=lambda t: served.append(t)
    )
    assert code == 0
    assert served == [tools]
    assert len(seen) == 1
    assert isinstance(seen[0][0], Settings)
    assert err == ""
    assert capsys.readouterr().out == ""


def test_logging_configured_before_server(tmp_path: Path) -> None:
    tools = _tools()
    marker = "probe-record-before-server"

    err = io.StringIO()
    # In a real run the root logger has no handler, which is when basicConfig acts.
    # pytest installs its own capture handlers, so clear them (the autouse fixture
    # restores them after the test).
    logging.getLogger().handlers.clear()

    def runner(_: GhostTools) -> None:
        # Exactly one handler on the root logger: ours, writing to the injected
        # stderr. ``MCPServer(...)`` installs a RichHandler when the root logger
        # has none (SDK 2.3.0), which would be a second, unredacted handler if the
        # server were built before ``configure_logging``.
        handlers = list(logging.getLogger().handlers)
        assert len(handlers) == 1
        assert type(handlers[0]) is logging.StreamHandler
        assert handlers[0].stream is err
        logging.getLogger("probe").warning(marker)
        # Constructing the SDK server must not add a handler of its own.
        before = list(logging.getLogger().handlers)
        MCPServer("probe")
        assert list(logging.getLogger().handlers) == before

    code = mcp_cli.main(
        [],
        environ=dict(ENV),
        tools_factory=_factory(tools, []),
        server_runner=runner,
        stderr=err,
        clock=FakeClock(),
        dotenv_start=tmp_path / "no-repo-here",
    )
    assert code == 0
    assert marker in err.getvalue()
    assert err.getvalue().splitlines()[0].startswith("{")


def test_dotenv_start_defaults_to_entry_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    starts: list[Path | None] = []

    def fake_load_dotenv(**kwargs: Any) -> None:
        starts.append(kwargs.get("start"))

    monkeypatch.setattr(mcp_cli, "load_dotenv", fake_load_dotenv)
    err = io.StringIO()
    code = mcp_cli.main(
        [],
        environ=dict(ENV),
        tools_factory=_factory(_tools(), []),
        server_runner=lambda t: None,
        stderr=err,
        clock=FakeClock(),
    )
    assert code == 0
    expected = Path(mcp_cli.__file__).resolve().parent
    assert starts == [expected]
    # The repository marker that load_dotenv walks up to is above that directory.
    assert any((p / ".env.example").is_file() for p in (expected, *expected.parents))


def test_no_transport_argument(tmp_path: Path) -> None:
    seen: list[tuple[Settings, object]] = []
    for argv in (["--transport", "http"], ["stdio"], ["--port", "8000"]):
        code, err = _run(
            tmp_path, argv=argv, factory=_factory(_tools(), seen), runner=lambda t: None
        )
        assert code == 1
        assert err == mcp_cli.USAGE + "\n"
    assert seen == []


def test_serve_calls_run(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def fake_run(self: MCPServer, *args: Any, **kwargs: Any) -> None:
        calls.append((args, kwargs))

    monkeypatch.setattr(MCPServer, "run", fake_run)
    mcp_cli.serve(_tools())
    assert calls == [((), {})]


def test_keyboard_interrupt_is_a_clean_exit(tmp_path: Path) -> None:
    def runner(_: GhostTools) -> None:
        raise KeyboardInterrupt

    code, err = _run(tmp_path, factory=_factory(_tools(), []), runner=runner)
    assert code == 0
    assert err == ""


@contextmanager
def _raising_factory_cm(error: Exception) -> Iterator[GhostTools]:
    raise error
    yield  # pragma: no cover


def _raising(error: Exception) -> Callable[..., Any]:
    def factory(settings: Settings, *, clock: object) -> Any:
        return _raising_factory_cm(error)

    return factory


def _runner_raising(error: Exception) -> Callable[[GhostTools], None]:
    def runner(_: GhostTools) -> None:
        raise error

    return runner


@pytest.mark.parametrize(
    "case",
    ["bad_config", "dependency", "unexpected_factory", "unexpected_runner"],
)
def test_failure_is_one_redacted_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    factory: Callable[..., Any] | None = _factory(_tools(), [])
    runner: Callable[[GhostTools], None] | None = lambda t: None  # noqa: E731
    environ: dict[str, str] | None = None
    if case == "bad_config":
        environ = {**ENV, "RECROMANCER_UNKNOWN": SECRET}
    elif case == "dependency":
        factory = _raising(
            RecromancerError(ErrorCode.DEPENDENCY_UNAVAILABLE, f"down {SECRET}")
        )
    elif case == "unexpected_factory":
        factory = _raising(RuntimeError(f"raw {SECRET} {DB_PASSWORD}"))
    else:
        runner = _runner_raising(ValueError(f"raw {SECRET}"))
    code, err = _run(tmp_path, environ=environ, factory=factory, runner=runner)
    assert code == 1
    assert err.endswith("\n")
    assert len(err.splitlines()) == 1
    assert SECRET not in err
    assert DB_PASSWORD not in err
    assert capsys.readouterr().out == ""
    if case == "bad_config":
        assert err.startswith("configuration error:")
    if case == "dependency":
        assert "***" in err
    if case.startswith("unexpected"):
        name = "RuntimeError" if "factory" in case else "ValueError"
        assert err.strip() == f"unexpected error: {name}"
