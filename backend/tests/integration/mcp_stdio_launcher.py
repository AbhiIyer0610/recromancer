"""Test helper: run the REAL ``recromancer.mcp_cli.main`` over stdio with fakes.

Usage: ``python mcp_stdio_launcher.py <ok|fail|canary|handlers>``.

Only the collaborators are swapped (``tools_factory``); logging setup, the SDK server
and the stdio loop are the production code path. Used by ``test_mcp_stdio.py``. Not a
test module (the name does not start with ``test_``).
"""

from __future__ import annotations

import asyncio
import logging
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))

from recromancer import mcp_cli  # noqa: E402
from recromancer.config import Settings  # noqa: E402
from recromancer.mcp.tools import GhostTools  # noqa: E402
from recromancer.service.ask import AskResult  # noqa: E402
from tests.fakes import FakeEvidenceStore  # noqa: E402
from tests.fakes_api import counter_ids  # noqa: E402
from tests.fakes_mcp import (  # noqa: E402
    BUNDLE_ID,
    FakeAsker,
    make_citation,
    make_item,
    seed,
)

SECRET_KEY = "sk-test-LAUNCHER-SECRET-a81f33c9"
DB_PASSWORD = "launcherDbPassword7742"
ERROR_SENTINEL = "LAUNCHER-RAW-ERROR-5d09e2"
CANARY = "STDOUT-CANARY"
HANDLER_PROBE = "HANDLER-STREAMS="
UNICODE_BODY = "caf\u00e9 \u65e5\u672c\u8a9e \U0001f600 end"
UNICODE_QUOTE = "caf\u00e9 \u65e5\u672c\u8a9e"

ENVIRON = {
    "RECROMANCER_DATABASE_URL": f"postgresql://app:{DB_PASSWORD}@db.example.test:5432/app",
    "RECROMANCER_ANTHROPIC_API_KEY": SECRET_KEY,
}


def _canary() -> None:
    print(CANARY, flush=True)
    sys.stdout.write(CANARY + "-2\n")
    sys.stdout.flush()


def _report_handlers() -> None:
    """Write the stream name of every root log handler to stderr (probe for tests)."""
    names = [
        str(getattr(getattr(h, "stream", None), "name", type(h).__name__))
        for h in logging.getLogger().handlers
    ]
    sys.stderr.write(HANDLER_PROBE + ",".join(names) + "\n")
    sys.stderr.flush()


def _asker(mode: str) -> FakeAsker:
    citation = make_citation(1, item_id="unicode-item", quote=UNICODE_QUOTE)
    result = AskResult("answered", "Statement one. [1]", (citation,))
    if mode == "handlers":
        return FakeAsker(result, on_ask=_report_handlers)
    if mode == "fail":
        return FakeAsker(error=RuntimeError(f"raw {ERROR_SENTINEL}"))
    if mode == "canary":
        return FakeAsker(result, on_ask=_canary)
    return FakeAsker(result)


def _store() -> FakeEvidenceStore:
    store = FakeEvidenceStore()

    async def fill() -> None:
        await seed(store, make_item("unicode-item", body=UNICODE_BODY))
        await seed(store, make_item("long-item", body="b" * 5000))

    asyncio.run(fill())
    return store


def main(mode: str) -> int:
    asker = _asker(mode)
    store = _store()

    @contextmanager
    def factory(settings: Settings, *, clock: object) -> Iterator[GhostTools]:
        yield GhostTools(asker, store, bundle_id=BUNDLE_ID, new_id=counter_ids("req"))

    return mcp_cli.main(
        [],
        environ=dict(ENVIRON),
        tools_factory=factory,
        dotenv_start=Path(tempfile.gettempdir()) / "no-recromancer-repo-here",
    )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "ok"))
