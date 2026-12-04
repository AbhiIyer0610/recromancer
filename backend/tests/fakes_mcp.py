"""Fakes and builders for the MCP tool tests (recromancer-mcp)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from recromancer.domain.evidence import EvidenceItem, ItemKind, ItemWrite, StoredItem
from recromancer.service.ask import AskResult, Citation
from tests.fakes import FakeEvidenceStore

BUNDLE_ID = "ledgerline"
FIXED_TIME = datetime(2025, 3, 14, 9, 30, 5, tzinfo=UTC)


class FakeAsker:
    """``Asker`` that records calls and returns a scripted result or raises."""

    def __init__(
        self,
        result: AskResult | None = None,
        *,
        error: Exception | None = None,
        on_ask: Callable[[], None] | None = None,
    ) -> None:
        self._result = result
        self._error = error
        self._on_ask = on_ask
        self.calls: list[tuple[str, str]] = []

    async def ask(self, question: str, *, request_id: str) -> AskResult:
        self.calls.append((question, request_id))
        if self._on_ask is not None:
            self._on_ask()
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


class RaisingStore(FakeEvidenceStore):
    """Evidence store whose ``get_item`` raises the given exception."""

    def __init__(self, error: Exception) -> None:
        super().__init__()
        self._error = error
        self.get_item_calls = 0

    async def get_item(self, bundle_id: str, item_id: str) -> StoredItem | None:
        self.get_item_calls += 1
        raise self._error


def make_item(
    item_id: str = "pr-0142",
    *,
    kind: ItemKind = "pull_request",
    author: str = "priya-raman",
    title: str = "Remove the cache",
    body: str = "The cache was removed because it served stale balances.",
    timestamp: datetime = FIXED_TIME,
) -> EvidenceItem:
    return EvidenceItem(
        id=item_id,
        kind=kind,
        author=author,
        timestamp=timestamp,
        title=title,
        body=body,
        url=None,
        path=f"{item_id}.md",
        references=(),
        content_hash="hash",
    )


async def seed(
    store: FakeEvidenceStore, item: EvidenceItem, bundle_id: str = BUNDLE_ID
) -> None:
    await store.replace_item(
        ItemWrite(
            bundle_id=bundle_id,
            subject_handle="priya-raman",
            item=item,
            signature="sig",
            ingested_at=FIXED_TIME,
            chunks=(),
        )
    )


def make_citation(
    n: int = 1,
    *,
    item_id: str | None = None,
    kind: ItemKind = "pull_request",
    author: str = "priya-raman",
    quote: str | None = None,
    timestamp: datetime = FIXED_TIME,
) -> Citation:
    return Citation(
        chunk_id=f"chunk-{n}",
        item_id=item_id if item_id is not None else f"item-{n:04d}",
        quote=quote if quote is not None else f"quoted text {n}",
        kind=kind,
        author=author,
        timestamp=timestamp,
        url=None,
        path="x.md",
    )


def answered(k: int = 2) -> AskResult:
    citations = tuple(make_citation(n) for n in range(1, k + 1))
    answer = "\n".join(f"Statement {n}. [{n}]" for n in range(1, k + 1))
    return AskResult("answered", answer, citations)
