"""Composition-root wiring of grounded chat (R9.4, 9.9, 9.10, 9.11): no network."""

import ast
import io
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

import recromancer
from recromancer import bootstrap
from recromancer import observability as obs
from recromancer.api.app import create_app
from recromancer.config import Settings
from recromancer.db.evidence_store import PostgresEvidenceStore
from recromancer.db.postgres import build_pool
from recromancer.domain.evidence import Chunk, ScoredChunk, SourceLocator
from recromancer.embed.fastembed_embedder import FastembedEmbedder
from recromancer.llm.anthropic_chat import AnthropicChatModel
from recromancer.service.ask import AskService
from tests.fakes import FakeEmbedder, FakeEvidenceStore
from tests.fakes_api import FakeClock, FakeProbe, log_records

URL = "postgresql://svc:" + "pw" + "x" * 10 + "@db.internal:6543/app"
SENTINEL_KEY = "sk-test-" + "z" * 20
SRC = Path(recromancer.__file__).parent


def make_settings(**overrides: str) -> Settings:
    env = {"RECROMANCER_DATABASE_URL": URL}
    env.update(overrides)
    return Settings.from_env(env)


@pytest.fixture
def no_connect(
    log_stream: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> list[ConnectionPool]:
    """Route logging to the test stream; make opening a pool or connecting fail."""
    real = obs.configure_logging

    def forced(**kwargs: object) -> None:
        kwargs["stream"] = log_stream
        real(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(bootstrap, "configure_logging", forced)
    built: list[ConnectionPool] = []
    real_build = build_pool

    def spy(url: object) -> ConnectionPool:
        pool = real_build(url)  # type: ignore[arg-type]
        built.append(pool)
        return pool

    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("network or pool use during build_app")

    monkeypatch.setattr("recromancer.bootstrap.build_pool", spy)
    monkeypatch.setattr(ConnectionPool, "open", boom)
    monkeypatch.setattr(psycopg, "connect", boom)
    monkeypatch.setattr(psycopg.Connection, "connect", boom)
    return built


class OneChunkStore(FakeEvidenceStore):
    """Always finds one chunk, so a model call would be made if the key allowed it."""

    async def search(
        self,
        vector: Sequence[float],
        k: int,
        bundle_id: str,
        embedding_model: str,
    ) -> list[ScoredChunk]:
        text = "The Redis cache was removed because of stale reads."
        chunk = Chunk(
            chunk_id="c1",
            position=0,
            item_id="item-1",
            kind="doc",
            author="priya",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            text=text,
            locator=SourceLocator("item-1", 0, len(text), None, "docs/a.md"),
        )
        return [
            ScoredChunk(
                bundle_id=bundle_id,
                chunk=chunk,
                embedding_model=embedding_model,
                title="t",
                similarity=0.9,
            )
        ]


def test_blank_key_ask_is_503_and_makes_no_request() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"content": []})

    clock = FakeClock()
    chat_model = AnthropicChatModel(
        api_key=SecretStr(""),
        model_id="m",
        base_url="https://api.invalid",
        timeout_seconds=5.0,
        transport=httpx.MockTransport(handler),
        clock=clock,
    )
    service = bootstrap.build_ask_service(
        make_settings(RECROMANCER_RETRIEVAL_MODE="vector"),
        store=OneChunkStore(),
        embedder=FakeEmbedder(),
        chat_model=chat_model,
        clock=clock,
    )
    app = create_app(
        readiness=FakeProbe(),
        clock=clock,
        new_id=bootstrap.uuid4_str,
        ask_service=service,
    )
    response = TestClient(app).post("/api/ask", json={"question": "Why Redis?"})
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "DEPENDENCY_UNAVAILABLE"
    assert "answer" not in body
    assert requests == []


def test_build_app_without_key_does_not_raise_and_healthz_ok(
    no_connect: list[ConnectionPool],
) -> None:
    settings = make_settings()
    assert settings.anthropic_api_key is None
    app = bootstrap.build_app(settings, clock=FakeClock())
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
    assert len(no_connect) == 1
    assert no_connect[0].closed  # never opened


def test_build_app_mounts_chat_routes_without_pool_use(
    no_connect: list[ConnectionPool], log_stream: io.StringIO
) -> None:
    app = bootstrap.build_app(
        make_settings(RECROMANCER_ANTHROPIC_API_KEY=SENTINEL_KEY), clock=FakeClock()
    )
    paths = set(app.openapi()["paths"])
    assert "/api/ask" in paths
    assert any(p.startswith("/api/evidence/") for p in paths)
    assert no_connect[0].closed
    assert SENTINEL_KEY not in log_stream.getvalue()
    assert [r for r in log_records(log_stream) if r["message"] == "starting"]


def test_build_app_passes_chat_wiring_to_create_app(
    no_connect: list[ConnectionPool], monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, object] = {}

    def spy(**kwargs: object) -> object:
        captured.update(kwargs)
        return create_app(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("recromancer.bootstrap.create_app", spy)
    bootstrap.build_app(
        make_settings(RECROMANCER_CHAT_BUNDLE_ID="other"), clock=FakeClock()
    )
    assert isinstance(captured["ask_service"], AskService)
    assert isinstance(captured["evidence_store"], PostgresEvidenceStore)
    assert captured["chat_bundle_id"] == "other"


def test_default_mode_is_hybrid_in_built_service() -> None:
    settings = make_settings()
    service = bootstrap.build_ask_service(
        settings,
        store=FakeEvidenceStore(),
        embedder=FakeEmbedder(),
        chat_model=bootstrap.build_chat_model(settings, clock=FakeClock()),
        clock=FakeClock(),
    )
    assert service._mode == "hybrid"
    assert service._list_size == settings.retrieval_list_size == 20
    assert service._trigram_threshold == settings.trigram_threshold == 0.3


def test_hybrid_settings_reach_the_built_service() -> None:
    settings = make_settings(
        RECROMANCER_RETRIEVAL_MODE="hybrid",
        RECROMANCER_RETRIEVAL_LIST_SIZE="35",
        RECROMANCER_TRIGRAM_THRESHOLD="0.45",
    )
    service = bootstrap.build_ask_service(
        settings,
        store=FakeEvidenceStore(),
        embedder=FakeEmbedder(),
        chat_model=bootstrap.build_chat_model(settings, clock=FakeClock()),
        clock=FakeClock(),
    )
    assert service._mode == "hybrid"
    assert service._list_size == 35
    assert service._trigram_threshold == 0.45


@pytest.mark.parametrize("mode", ["vector", "hybrid"])
def test_build_app_wires_the_real_store_in_both_modes(
    no_connect: list[ConnectionPool],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    captured: dict[str, object] = {}

    def spy(**kwargs: object) -> object:
        captured.update(kwargs)
        return create_app(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("recromancer.bootstrap.create_app", spy)
    bootstrap.build_app(
        make_settings(RECROMANCER_RETRIEVAL_MODE=mode), clock=FakeClock()
    )
    service = captured["ask_service"]
    assert isinstance(service, AskService)
    assert service._mode == mode
    assert type(service._store) is PostgresEvidenceStore
    assert type(captured["evidence_store"]) is PostgresEvidenceStore
    assert service._store is captured["evidence_store"]
    assert no_connect[0].closed  # never opened


def _reads_retrieval_mode(tree: ast.AST) -> bool:
    """True when the tree reads ``<expr>.retrieval_mode`` (attribute access, Load).

    A parameter, a keyword argument or a string named ``retrieval_mode`` is not a
    read of the setting, so ``AskService(retrieval_mode=...)`` is allowed.
    """
    return any(
        isinstance(node, ast.Attribute)
        and node.attr == "retrieval_mode"
        and isinstance(node.ctx, ast.Load)
        for node in ast.walk(tree)
    )


def test_only_bootstrap_and_config_read_retrieval_mode() -> None:
    allowed = {SRC / "bootstrap.py", SRC / "config.py"}
    offenders = [
        str(path.relative_to(SRC))
        for path in SRC.rglob("*.py")
        if path not in allowed
        and _reads_retrieval_mode(ast.parse(path.read_text(encoding="utf-8")))
    ]
    assert offenders == []
    # Positive controls: the rule sees the read in bootstrap, and ignores the
    # AskService parameter and keyword that share the name.
    bootstrap_tree = ast.parse((SRC / "bootstrap.py").read_text(encoding="utf-8"))
    assert _reads_retrieval_mode(bootstrap_tree)
    ask_source = (SRC / "service" / "ask.py").read_text(encoding="utf-8")
    assert "retrieval_mode" in ask_source
    assert not _reads_retrieval_mode(ast.parse(ask_source))


def test_builders_compose_real_adapter_types() -> None:
    clock = FakeClock()
    settings = make_settings(RECROMANCER_ANTHROPIC_API_KEY=SENTINEL_KEY)
    chat_model = bootstrap.build_chat_model(settings, clock=clock)
    assert isinstance(chat_model, AnthropicChatModel)
    assert chat_model.model_id == settings.anthropic_model_id
    assert isinstance(
        bootstrap.build_chat_model(make_settings(), clock=clock), AnthropicChatModel
    )
    embedder = bootstrap.build_embedder(settings)
    assert isinstance(embedder, FastembedEmbedder)
    service = bootstrap.build_ask_service(
        settings,
        store=FakeEvidenceStore(),
        embedder=embedder,
        chat_model=chat_model,
        clock=clock,
    )
    assert isinstance(service, AskService)
    assert service._chat_model is chat_model
    assert service._bundle_id == settings.chat_bundle_id
    assert service._k == settings.retrieval_k
    assert service._floor == settings.similarity_floor
    assert service._max_tokens == settings.anthropic_max_tokens


def _imported_names(tree: ast.AST) -> tuple[set[str], set[str]]:
    modules: set[str] = set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.add(node.module or "")
            names.update(alias.name for alias in node.names)
    return modules, names


def test_bootstrap_imports_nothing_from_tests_and_no_fakes() -> None:
    tree = ast.parse((SRC / "bootstrap.py").read_text(encoding="utf-8"))
    modules, names = _imported_names(tree)
    assert not any(m == "tests" or m.startswith("tests.") for m in modules)
    assert not {n for n in names if n.startswith("Fake")}
    identifiers = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not {n for n in identifiers if n.startswith("Fake")}


def test_only_bootstrap_wires_adapter_and_service() -> None:
    offenders: list[str] = []
    for path in SRC.rglob("*.py"):
        if path.name == "bootstrap.py" and path.parent == SRC:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules, _ = _imported_names(tree)
        if "recromancer.llm.anthropic_chat" in modules:
            offenders.append(f"{path.name}: imports anthropic_chat")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                called = (
                    func.id
                    if isinstance(func, ast.Name)
                    else func.attr
                    if isinstance(func, ast.Attribute)
                    else ""
                )
                if called == "AskService":
                    offenders.append(f"{path.name}: constructs AskService")
    assert offenders == []
