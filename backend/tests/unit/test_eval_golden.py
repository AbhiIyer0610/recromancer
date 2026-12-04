"""Unit tests for scripts/eval_golden.py (task 2.4). Fakes only, no network."""

from __future__ import annotations

import io
import json
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import eval_golden
import pytest

from recromancer.config import Settings
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.service.ask import AskResult, Citation
from recromancer.service.ports import Clock, EvidenceStore
from tests.fakes import FakeEmbedder, FakeEvidenceStore

KEY = "sk-ant-SENTINEL-KEY-123"
RAW_TEXT = "RAW-MODEL-TEXT-SENTINEL"
GOLDEN = [
    {
        "id": "q-ok",
        "question": "Why was X removed?",
        "expect": "answered",
        "expected_item_ids": ["item-a", "item-b"],
    },
    {
        "id": "q-silent",
        "question": "What about Kafka?",
        "expect": "abstained",
    },
    {
        "id": "q-third",
        "question": "Third question?",
        "expect": "answered",
        "expected_item_ids": ["item-c"],
    },
]


class StepClock:
    """Each ``monotonic`` call advances 0.25 s."""

    def __init__(self) -> None:
        self._t = 0.0

    def now(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC)

    def monotonic(self) -> float:
        self._t += 0.25
        return self._t


def _cite(item_id: str) -> Citation:
    return Citation(
        chunk_id=f"{item_id}#0",
        item_id=item_id,
        quote=RAW_TEXT,
        kind="pull_request",
        author="a",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        url="https://example.test/x",
        path=None,
    )


class StubAsk:
    def __init__(self, results: dict[str, AskResult | RecromancerError]) -> None:
        self.results = results
        self.asked: list[str] = []

    async def ask(self, question: str, *, request_id: str) -> AskResult:
        assert request_id
        self.asked.append(question)
        outcome = self.results[question]
        if isinstance(outcome, RecromancerError):
            raise outcome
        return outcome


@dataclass(frozen=True)
class _Hit:
    similarity: float


class StubStore(FakeEvidenceStore):
    def __init__(self, sims: Sequence[float]) -> None:
        super().__init__()
        self._sims = sims

    async def search(
        self, vector: Sequence[float], k: int, bundle_id: str, embedding_model: str
    ) -> list[Any]:
        return [_Hit(s) for s in self._sims]


def _golden_file(tmp_path: Path, entries: object = GOLDEN) -> Path:
    path = tmp_path / "golden.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def _builders(ask: StubAsk, store: EvidenceStore | None = None) -> eval_golden.Builders:
    settings = Settings.from_env({})

    @contextmanager
    def build(clock: Clock, err: Any) -> Iterator[eval_golden.Services]:
        yield eval_golden.Services(
            cast(Any, ask),
            FakeEmbedder(),
            store if store is not None else StubStore([0.8123, 0.5]),
            settings,
        )

    return build


def _never(clock: Clock, err: Any) -> AbstractContextManager[eval_golden.Services]:
    raise AssertionError("builders must not be called")


def _run(argv: Sequence[str], builders: eval_golden.Builders) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = eval_golden.main(
        argv, builders=builders, stdout=out, stderr=err, clock=StepClock()
    )
    return code, out.getvalue(), err.getvalue()


def _all_pass() -> StubAsk:
    return StubAsk(
        {
            "Why was X removed?": AskResult(
                "answered",
                RAW_TEXT,
                (_cite("item-a"), _cite("item-b"), _cite("item-a")),
            ),
            "What about Kafka?": AskResult("abstained", RAW_TEXT, ()),
            "Third question?": AskResult("answered", RAW_TEXT, (_cite("item-c"),)),
        }
    )


def test_dry_run_lists_every_question_and_builds_nothing() -> None:
    questions = eval_golden.load_questions(eval_golden.DEFAULT_GOLDEN)
    code, out, err = _run(["--dry-run"], _never)
    assert code == 0
    assert err == ""
    lines = out.splitlines()
    assert len(lines) == len(questions) + 1
    assert lines[-1] == f"total={len(questions)}"
    assert all(q.id in out for q in questions)


def test_limit_runs_exactly_the_first_n(tmp_path: Path) -> None:
    ask = _all_pass()
    code, out, _ = _run(
        ["--golden", str(_golden_file(tmp_path)), "--limit", "2"], _builders(ask)
    )
    assert code == 0
    assert ask.asked == ["Why was X removed?", "What about Kafka?"]
    assert "total=2" in out


@pytest.mark.parametrize("bad", ["0", "-3", "abc"])
def test_bad_limit_exits_2_with_one_stderr_line(bad: str) -> None:
    code, out, err = _run(["--limit", bad], _never)
    assert code == 2
    assert out == ""
    assert len(err.splitlines()) == 1


def test_unreadable_golden_file_exits_2(tmp_path: Path) -> None:
    code, out, err = _run(["--golden", str(tmp_path / "missing.json")], _never)
    assert (code, out) == (2, "")
    assert len(err.splitlines()) == 1


def test_all_pass_table_and_summary(tmp_path: Path) -> None:
    code, out, err = _run(
        ["--golden", str(_golden_file(tmp_path))], _builders(_all_pass())
    )
    print(out)
    assert code == 0
    assert err == ""
    lines = out.splitlines()
    assert lines[0].split() == list(eval_golden.COLUMNS)
    assert lines[1].split() == [
        "q-ok",
        "answered",
        "answered",
        "0.8123",
        "item-a,item-b",
        "PASS",
        "0.25",
    ]
    assert lines[2].split()[2:6] == ["abstained", "0.8123", "-", "PASS"]
    assert lines[-3:] == [
        "passed=3 failed=0 total=3",
        "min_sim_answered=0.8123",
        "max_sim_abstained=0.8123",
    ]
    assert out.isascii()
    for banned in (KEY, RAW_TEXT, "Bearer"):
        assert banned not in out


def test_one_failure_exits_1(tmp_path: Path) -> None:
    ask = _all_pass()
    ask.results["Third question?"] = AskResult(
        "answered", RAW_TEXT, (_cite("other-item"),)
    )
    ask.results["What about Kafka?"] = AskResult("answered", RAW_TEXT, (_cite("x"),))
    code, out, _ = _run(["--golden", str(_golden_file(tmp_path))], _builders(ask))
    assert code == 1
    assert out.count("FAIL") == 2
    assert "passed=1 failed=2 total=3" in out


def test_missing_expected_citation_fails(tmp_path: Path) -> None:
    ask = _all_pass()
    ask.results["Why was X removed?"] = AskResult(
        "answered", RAW_TEXT, (_cite("item-a"),)
    )
    code, out, _ = _run(["--golden", str(_golden_file(tmp_path))], _builders(ask))
    assert code == 1
    assert "passed=2 failed=1 total=3" in out


def test_error_row_continues_and_prints_only_the_code(tmp_path: Path) -> None:
    ask = _all_pass()
    ask.results["Why was X removed?"] = RecromancerError(
        ErrorCode.DEPENDENCY_UNAVAILABLE, f"boom {KEY} {RAW_TEXT}"
    )
    code, out, err = _run(["--golden", str(_golden_file(tmp_path))], _builders(ask))
    assert code == 1
    assert "error:DEPENDENCY_UNAVAILABLE" in out
    assert "passed=2 failed=1 total=3" in out
    assert len(ask.asked) == 3
    for banned in (KEY, RAW_TEXT, "boom", "Bearer"):
        assert banned not in out + err


def test_empty_search_gives_n_a_and_non_ascii_is_replaced(tmp_path: Path) -> None:
    entries = [
        {"id": "caf\u00e9", "question": "Q?", "expect": "abstained"},
    ]
    ask = StubAsk({"Q?": AskResult("abstained", "", ())})
    code, out, _ = _run(
        ["--golden", str(_golden_file(tmp_path, entries))],
        _builders(ask, FakeEvidenceStore()),
    )
    assert code == 0
    assert out.isascii()
    assert "caf?" in out
    assert out.splitlines()[1].split()[3] == "n/a"
    assert "min_sim_answered=n/a" in out
    assert "max_sim_abstained=n/a" in out


def test_builder_failure_exits_2_with_one_line_and_no_summary(
    tmp_path: Path,
) -> None:
    def failing(clock: Clock, err: Any) -> AbstractContextManager[Any]:
        raise RecromancerError(ErrorCode.DEPENDENCY_UNAVAILABLE, "database unavailable")

    code, out, err = _run(["--golden", str(_golden_file(tmp_path))], failing)
    assert code == 2
    assert out == ""
    assert err.splitlines() == ["DEPENDENCY_UNAVAILABLE: database unavailable"]


def _golden_args(tmp_path: Path, *extra: str) -> list[str]:
    return ["--golden", str(_golden_file(tmp_path)), *extra]


def test_only_single_and_repeated_keep_golden_order(tmp_path: Path) -> None:
    ask = _all_pass()
    code, out, _ = _run(_golden_args(tmp_path, "--only", "q-silent"), _builders(ask))
    assert code == 0
    assert ask.asked == ["What about Kafka?"]
    assert "total=1" in out

    ask = _all_pass()
    code, out, _ = _run(
        _golden_args(tmp_path, "--only", "q-third", "--only", "q-ok"), _builders(ask)
    )
    assert code == 0
    assert ask.asked == ["Why was X removed?", "Third question?"]
    assert "total=2" in out


def test_only_unknown_id_exits_2_with_one_ascii_line(tmp_path: Path) -> None:
    code, out, err = _run(
        _golden_args(
            tmp_path, "--only", "q-ok", "--only", "nope", "--only", "caf\u00e9"
        ),
        _never,
    )
    assert (code, out) == (2, "")
    assert len(err.splitlines()) == 1
    assert err.isascii()
    assert "nope" in err
    assert "caf?" in err
    assert "q-ok" not in err


def test_only_is_applied_before_limit(tmp_path: Path) -> None:
    ask = _all_pass()
    code, out, _ = _run(
        _golden_args(
            tmp_path, "--only", "q-silent", "--only", "q-third", "--limit", "1"
        ),
        _builders(ask),
    )
    assert code == 0
    assert ask.asked == ["What about Kafka?"]
    assert "total=1" in out


def test_repeat_runs_each_question_n_times_and_counts_every_row(
    tmp_path: Path,
) -> None:
    ask = _all_pass()
    code, out, _ = _run(_golden_args(tmp_path, "--repeat", "3"), _builders(ask))
    assert code == 0
    assert len(ask.asked) == 9
    lines = out.splitlines()
    assert lines[0].split() == list(eval_golden.COLUMNS)
    ids = [line.split()[0] for line in lines[1:10]]
    assert ids == [
        "q-ok",
        "q-ok#2",
        "q-ok#3",
        "q-silent",
        "q-silent#2",
        "q-silent#3",
        "q-third",
        "q-third#2",
        "q-third#3",
    ]
    assert "passed=9 failed=0 total=9" in out


@pytest.mark.parametrize("bad", ["0", "11", "abc"])
def test_bad_repeat_exits_2_with_one_stderr_line(bad: str) -> None:
    code, out, err = _run(["--repeat", bad], _never)
    assert (code, out) == (2, "")
    assert len(err.splitlines()) == 1


def test_error_row_shows_failure_kind_when_set(tmp_path: Path) -> None:
    ask = _all_pass()
    exc = RecromancerError(ErrorCode.DEPENDENCY_UNAVAILABLE, f"boom {KEY}")
    exc.failure_kind = "timeout"
    ask.results["Why was X removed?"] = exc
    code, out, err = _run(_golden_args(tmp_path), _builders(ask))
    assert code == 1
    assert "error:DEPENDENCY_UNAVAILABLE(timeout)" in out
    for banned in (KEY, "boom"):
        assert banned not in out + err


def test_error_row_without_kind_has_no_parentheses(tmp_path: Path) -> None:
    ask = _all_pass()
    ask.results["Why was X removed?"] = RecromancerError(
        ErrorCode.DEPENDENCY_UNAVAILABLE, "boom"
    )
    _, out, _ = _run(_golden_args(tmp_path), _builders(ask))
    row = out.splitlines()[1].split()
    assert row[2] == "error:DEPENDENCY_UNAVAILABLE"


def test_dry_run_with_only_and_repeat_builds_nothing(tmp_path: Path) -> None:
    code, out, err = _run(
        _golden_args(tmp_path, "--dry-run", "--only", "q-third", "--repeat", "4"),
        _never,
    )
    assert (code, err) == (0, "")
    lines = out.splitlines()
    assert len(lines) == 2
    assert lines[0].startswith("q-third")
    assert lines[1] == "total=1 repeat=4"
