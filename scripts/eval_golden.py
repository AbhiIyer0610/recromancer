"""Run the golden questions through the real ask pipeline and print a pass/fail table.

Usage: ``python scripts/eval_golden.py [--only ID]... [--limit N] [--repeat N]
[--dry-run] [--golden PATH]``.

``--only ID`` (repeatable) keeps the named questions in golden-file order; an id that
is not in the golden file exits 2. ``--only`` is applied first, then ``--limit N`` keeps
the first N of what remains. ``--repeat N`` (1 to 10, default 1) runs each selected
question N times; every run is its own row, and runs after the first show the id as
``id#k`` (k >= 2). The summary counts every row. With ``--dry-run`` and N > 1 the total
line reads ``total=T repeat=N``.

Exit codes: 0 all questions pass, 1 at least one fails, 2 usage or configuration
error (one redacted line on stderr). ``--dry-run`` lists the questions and builds
nothing: no embedder, store, model or network.

Output is ASCII only and holds ids, numbers, statuses and item ids. Evidence text,
model text, Settings, the key and request headers are never printed; a failure on
one question prints only ``error:<CODE>``, or ``error:<CODE>(<kind>)`` when the
error carries a ``failure_kind``. Library logging is set to CRITICAL.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import NamedTuple, NoReturn, TextIO

from recromancer.bootstrap import (
    SystemClock,
    build_ask_service,
    build_chat_model,
    build_embedder,
    evidence_store,
    uuid4_str,
)
from recromancer.config import ConfigError, Settings, load_dotenv
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.observability import configure_logging
from recromancer.service.ask import AskService
from recromancer.service.ports import Clock, Embedder, EvidenceStore

DEFAULT_GOLDEN = Path(__file__).resolve().with_name("golden_questions.json")
COLUMNS = ("id", "expect", "got", "top_sim", "cited", "result", "secs")
_LIBRARY_LOG_LEVEL = "CRITICAL"
_EXPECTATIONS = ("answered", "abstained")
_MAX_REPEAT = 10


class Services(NamedTuple):
    ask: AskService
    embedder: Embedder
    store: EvidenceStore
    settings: Settings


Builders = Callable[[Clock, TextIO], AbstractContextManager[Services]]


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    expect: str
    expected_item_ids: tuple[str, ...]


@dataclass(frozen=True)
class Row:
    id: str
    expect: str
    got: str
    top_sim: float | None
    cited: tuple[str, ...]
    passed: bool
    secs: float


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="eval_golden", add_help=False)
    parser.add_argument("--only", action="append", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    return parser


def ascii_safe(text: str) -> str:
    """Replace any non-ASCII character with '?' and flatten whitespace."""
    return " ".join(text.encode("ascii", "replace").decode("ascii").split())


def _parse_question(raw: object) -> Question:
    if not isinstance(raw, dict):
        raise ValueError("golden entry is not an object")
    qid, text, expect = raw.get("id"), raw.get("question"), raw.get("expect")
    if not isinstance(qid, str) or not qid.strip():
        raise ValueError("golden entry has no id")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("golden entry has no question")
    if expect not in _EXPECTATIONS:
        raise ValueError("golden entry has an invalid expect")
    ids = raw.get("expected_item_ids", [])
    if not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids):
        raise ValueError("golden entry has invalid expected_item_ids")
    if expect == "answered" and not ids:
        raise ValueError("answered entry has no expected_item_ids")
    return Question(qid, text, expect, tuple(ids))


def load_questions(path: Path) -> list[Question]:
    """Read and validate the golden file. Raises ValueError with a short message."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise ValueError("golden file is unreadable or not valid JSON") from None
    if not isinstance(data, list) or not data:
        raise ValueError("golden file must be a non-empty JSON array")
    questions = [_parse_question(entry) for entry in data]
    if len({q.id for q in questions}) != len(questions):
        raise ValueError("golden file has duplicate ids")
    return questions


def _dedupe(values: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def _passes(question: Question, status: str, cited: Sequence[str]) -> bool:
    if question.expect == "abstained":
        return status == "abstained"
    return status == "answered" and all(i in cited for i in question.expected_item_ids)


async def _evaluate(question: Question, services: Services, clock: Clock) -> Row:
    started = clock.monotonic()
    top_sim: float | None = None
    try:
        vectors = await services.embedder.embed([question.question])
        hits = await services.store.search(
            vectors[0],
            services.settings.retrieval_k,
            services.settings.chat_bundle_id,
            services.embedder.model_id,
        )
        top_sim = max((h.similarity for h in hits), default=None)
        result = await services.ask.ask(question.question, request_id=uuid4_str())
    except RecromancerError as exc:
        suffix = f"({exc.failure_kind})" if exc.failure_kind else ""
        return Row(
            question.id,
            question.expect,
            f"error:{exc.code.value}{suffix}",
            top_sim,
            (),
            False,
            clock.monotonic() - started,
        )
    cited = _dedupe([c.item_id for c in result.citations])
    return Row(
        question.id,
        question.expect,
        result.status,
        top_sim,
        cited,
        _passes(question, result.status, cited),
        clock.monotonic() - started,
    )


async def _evaluate_all(
    questions: Sequence[Question], services: Services, clock: Clock, repeat: int = 1
) -> list[Row]:
    rows: list[Row] = []
    for q in questions:
        for run in range(1, repeat + 1):
            row = await _evaluate(q, services, clock)
            rows.append(row if run == 1 else replace(row, id=f"{q.id}#{run}"))
    return rows


def _cells(row: Row) -> tuple[str, ...]:
    return (
        row.id,
        row.expect,
        row.got,
        "n/a" if row.top_sim is None else f"{row.top_sim:.4f}",
        ",".join(row.cited) if row.cited else "-",
        "PASS" if row.passed else "FAIL",
        f"{row.secs:.2f}",
    )


def format_table(rows: Sequence[Row]) -> str:
    """Render the rows as an ASCII table, header first."""
    grid = [COLUMNS] + [tuple(ascii_safe(c) for c in _cells(r)) for r in rows]
    widths = [max(len(line[i]) for line in grid) for i in range(len(COLUMNS))]
    lines = [
        "  ".join(c.ljust(w) for c, w in zip(line, widths, strict=True)).rstrip()
        for line in grid
    ]
    return "\n".join(lines)


def _sims(rows: Sequence[Row], expect: str) -> list[float]:
    return [r.top_sim for r in rows if r.expect == expect and r.top_sim is not None]


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.4f}"


def summarise(rows: Sequence[Row]) -> str:
    """Return the three summary lines."""
    passed = sum(1 for r in rows if r.passed)
    answered = _sims(rows, "answered")
    abstained = _sims(rows, "abstained")
    return "\n".join(
        (
            f"passed={passed} failed={len(rows) - passed} total={len(rows)}",
            f"min_sim_answered={_fmt(min(answered) if answered else None)}",
            f"max_sim_abstained={_fmt(max(abstained) if abstained else None)}",
        )
    )


@contextmanager
def live_builders(clock: Clock, err: TextIO) -> Iterator[Services]:
    """Build the real collaborators through bootstrap (the default ``builders``)."""
    load_dotenv()
    settings = Settings.from_env()
    configure_logging(
        level=_LIBRARY_LOG_LEVEL,
        clock=clock,
        secret_values=settings.redaction_values(),
        stream=err,
    )
    if settings.anthropic_api_key is None or not (
        settings.anthropic_api_key.get_secret_value()
    ):
        raise RecromancerError(ErrorCode.CONFIG_INVALID, "anthropic api key is not set")
    embedder = build_embedder(settings)
    with evidence_store(settings) as store:
        ask = build_ask_service(
            settings,
            store=store,
            embedder=embedder,
            chat_model=build_chat_model(settings, clock=clock),
            clock=clock,
        )
        yield Services(ask, embedder, store, settings)


def _dry_run(questions: Sequence[Question], out: TextIO, repeat: int = 1) -> None:
    for q in questions:
        out.write(f"{ascii_safe(q.id)}  {q.expect}  {ascii_safe(q.question)}\n")
    suffix = f" repeat={repeat}" if repeat > 1 else ""
    out.write(f"total={len(questions)}{suffix}\n")


def _fail(err: TextIO, message: str) -> int:
    err.write(ascii_safe(message) + "\n")
    err.flush()
    return 2


def main(
    argv: Sequence[str] | None = None,
    *,
    builders: Builders | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    clock: Clock | None = None,
) -> int:
    """Run the golden questions. Returns the process exit code (0, 1 or 2)."""
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    use_clock: Clock = SystemClock() if clock is None else clock
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
        if args.limit is not None and args.limit < 1:
            raise _UsageError("--limit must be at least 1")
        if not 1 <= args.repeat <= _MAX_REPEAT:
            raise _UsageError(f"--repeat must be an integer from 1 to {_MAX_REPEAT}")
        questions = load_questions(args.golden)
        if args.only is not None:
            known = {q.id for q in questions}
            unknown = list(dict.fromkeys(i for i in args.only if i not in known))
            if unknown:
                raise _UsageError("unknown --only id(s): " + ", ".join(unknown))
            wanted = set(args.only)
            questions = [q for q in questions if q.id in wanted]
    except _UsageError as exc:
        return _fail(err, f"usage error: {exc}")
    except ValueError as exc:
        return _fail(err, f"golden file error: {exc}")
    if args.limit is not None:
        questions = questions[: args.limit]
    if args.dry_run:
        _dry_run(questions, out, args.repeat)
        return 0

    make = live_builders if builders is None else builders
    try:
        with make(use_clock, err) as services:
            rows = asyncio.run(
                _evaluate_all(questions, services, use_clock, args.repeat)
            )
    except ConfigError as exc:
        return _fail(err, f"configuration error: {exc.message}")
    except RecromancerError as exc:
        return _fail(err, f"{exc.code.value}: {exc.message}")
    except Exception as exc:
        return _fail(err, f"unexpected error: {type(exc).__name__}")

    out.write(format_table(rows) + "\n" + summarise(rows) + "\n")
    out.flush()
    return 0 if all(r.passed for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
