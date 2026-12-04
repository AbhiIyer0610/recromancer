"""MCP stdio entry point: ``python -m recromancer.mcp_cli``.

Always run with ``-m``. Running the file by path puts ``src/recromancer`` first on
``sys.path``, where the ``mcp`` package of this project would hide the MCP SDK.

Order of work: argument count (none allowed), ``load_dotenv`` from this file's own
location (Kiro's ``mcp.json`` has no ``cwd`` field), ``Settings.from_env``,
``configure_logging`` on stderr, then the tools from ``bootstrap.ghost_tools`` and the
server loop. Logging is configured BEFORE the SDK server is built: ``MCPServer(...)``
calls ``logging.basicConfig``, which does nothing once the root logger has a handler,
so every log record stays on stderr and stdout carries only protocol messages.

This module never prints. On any startup failure it writes exactly one redacted line
to stderr, writes nothing to stdout and returns 1. There is no transport option:
stdio is the only transport.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, MutableMapping, Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import TextIO

from recromancer.bootstrap import SystemClock, ghost_tools
from recromancer.config import ConfigError, Settings, load_dotenv
from recromancer.domain.errors import RecromancerError
from recromancer.mcp.server import build_server
from recromancer.mcp.tools import GhostTools
from recromancer.observability import configure_logging, redact_text
from recromancer.service.ports import Clock

USAGE = "usage: python -m recromancer.mcp_cli"

ToolsFactory = Callable[..., AbstractContextManager[GhostTools]]


def serve(tools: GhostTools) -> None:
    """Run the stdio server until the client closes stdin."""
    build_server(tools).run()


def _one_line(text: str, secrets: Sequence[str]) -> str:
    return " ".join(redact_text(text, secrets).split())


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: MutableMapping[str, str] | None = None,
    tools_factory: ToolsFactory | None = None,
    server_runner: Callable[[GhostTools], None] | None = None,
    stderr: TextIO | None = None,
    clock: Clock | None = None,
    dotenv_start: Path | None = None,
) -> int:
    """Serve the MCP tools over stdio. Returns the process exit code (0 or 1)."""
    err = sys.stderr if stderr is None else stderr
    args = list(sys.argv[1:] if argv is None else argv)
    secrets: tuple[str, ...] = ()

    def fail(message: str) -> int:
        err.write(_one_line(message, secrets) + "\n")
        err.flush()
        return 1

    if args:
        return fail(USAGE)

    try:
        load_dotenv(
            environ=environ,
            start=Path(__file__).resolve().parent
            if dotenv_start is None
            else dotenv_start,
        )
        settings = Settings.from_env(environ)
        secrets = settings.redaction_values()
        use_clock = SystemClock() if clock is None else clock
        configure_logging(
            level=settings.log_level,
            clock=use_clock,
            secret_values=secrets,
            stream=err,
        )
        factory = ghost_tools if tools_factory is None else tools_factory
        run = serve if server_runner is None else server_runner
        with factory(settings, clock=use_clock) as tools:
            run(tools)
    except KeyboardInterrupt:
        return 0
    except ConfigError as exc:
        return fail(f"configuration error: {exc.message}")
    except RecromancerError as exc:
        return fail(exc.message)
    except Exception as exc:
        return fail(f"unexpected error: {type(exc).__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
