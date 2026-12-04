"""Composition root: the only module that wires adapters to ports.

Start the API with ``uvicorn recromancer.bootstrap:app_factory --factory``. uvicorn
installs its own logging config when its ``Config`` is created and calls the factory
later, in ``Config.load``, so ``configure_logging`` (called by ``build_app``) runs last
and routes the uvicorn loggers through the JSON handler.
"""

import functools
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, datetime
from typing import Protocol

import structlog
from fastapi import FastAPI
from psycopg_pool import PoolTimeout
from pydantic import SecretStr

from recromancer.api.app import Lifespan, create_app
from recromancer.config import Settings, load_dotenv
from recromancer.db.evidence_store import EMBEDDING_DIMENSIONS, PostgresEvidenceStore
from recromancer.db.postgres import (
    PostgresDiagnostics,
    PostgresReadinessProbe,
    build_pool,
)
from recromancer.domain.errors import ErrorCode, RecromancerError
from recromancer.embed.fastembed_embedder import FastembedEmbedder
from recromancer.ingest.bundle import read_bundle
from recromancer.ingest.chunking import (
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    chunk_item,
)
from recromancer.llm.anthropic_chat import AnthropicChatModel
from recromancer.mcp.tools import GhostTools
from recromancer.observability import configure_logging
from recromancer.service.ask import AskService
from recromancer.service.ingestion import IngestionService
from recromancer.service.ports import (
    ChatModel,
    Clock,
    DbDiagnostics,
    Embedder,
    EvidenceStore,
    ReadinessProbe,
)

__all__ = [
    "SystemClock",
    "app_factory",
    "build_app",
    "build_ask_service",
    "build_chat_model",
    "build_db_diagnostics",
    "build_embedder",
    "build_ingestion_service",
    "evidence_store",
    "ghost_tools",
    "pool_lifespan",
    "uuid4_str",
]


class SystemClock:
    """Wall-clock and monotonic time from the operating system."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def monotonic(self) -> float:
        return time.perf_counter()


def uuid4_str() -> str:
    return str(uuid.uuid4())


class _Pool(Protocol):
    def open(self, *, wait: bool) -> None: ...

    def close(self) -> None: ...


def pool_lifespan(pool: _Pool) -> Lifespan:
    """Open the pool without waiting on startup and always close it on shutdown."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        pool.open(wait=False)
        try:
            yield
        finally:
            pool.close()

    return lifespan


def build_app(settings: Settings, *, clock: Clock | None = None) -> FastAPI:
    """Build the app. Never opens the pool or touches the network."""
    clock = clock or SystemClock()
    configure_logging(
        level=settings.log_level,
        clock=clock,
        secret_values=settings.secret_values(),
    )
    pool = build_pool(settings.database_url)
    probe: ReadinessProbe = PostgresReadinessProbe(pool)
    # The evidence store shares the lazily opened pool (opened by pool_lifespan
    # with wait=False). No embedder warm-up (design Decision 2): the embedding
    # model loads on the first ask.
    store: EvidenceStore = PostgresEvidenceStore(pool)
    ask_service = build_ask_service(
        settings,
        store=store,
        embedder=build_embedder(settings),
        chat_model=build_chat_model(settings, clock=clock),
        clock=clock,
    )
    app = create_app(
        readiness=probe,
        clock=clock,
        new_id=uuid4_str,
        lifespan=pool_lifespan(pool),
        demo_mode=settings.demo_mode,
        production=settings.production,
        ask_service=ask_service,
        evidence_store=store,
        chat_bundle_id=settings.chat_bundle_id,
    )
    structlog.get_logger(__name__).info(
        "starting", settings=settings.log_safe_summary()
    )
    return app


def app_factory() -> FastAPI:
    """Load ``.env`` (development only), read settings and build the app."""
    load_dotenv()
    return build_app(Settings.from_env())


def build_db_diagnostics(settings: Settings) -> DbDiagnostics:
    return PostgresDiagnostics(settings.database_url)


@contextmanager
def evidence_store(settings: Settings) -> Iterator[EvidenceStore]:
    """Open a pool, yield the Postgres evidence store and always close the pool."""
    if not settings.database_url.get_secret_value():
        raise RecromancerError(ErrorCode.CONFIG_INVALID, "database url is not set")
    pool = build_pool(settings.database_url)
    try:
        try:
            pool.open(wait=True, timeout=10)
        except PoolTimeout:
            raise RecromancerError(
                ErrorCode.DEPENDENCY_UNAVAILABLE, "database unavailable"
            ) from None
        store: EvidenceStore = PostgresEvidenceStore(pool)
        yield store
    finally:
        pool.close()


@contextmanager
def ghost_tools(
    settings: Settings, *, clock: Clock | None = None
) -> Iterator[GhostTools]:
    """Wire the MCP tools: the ask service and the evidence store over one pool.

    The pool opens without waiting (like ``pool_lifespan``), so a stopped database
    gives a tool failure at call time instead of stopping the server at start. No
    network call and no model load happen here; the embedder is lazy.
    """
    use_clock = clock or SystemClock()
    pool = build_pool(settings.database_url)
    pool.open(wait=False)
    try:
        store: EvidenceStore = PostgresEvidenceStore(pool)
        ask_service = build_ask_service(
            settings,
            store=store,
            embedder=build_embedder(settings),
            chat_model=build_chat_model(settings, clock=use_clock),
            clock=use_clock,
        )
        yield GhostTools(
            ask_service,
            store,
            bundle_id=settings.chat_bundle_id,
            new_id=uuid4_str,
        )
    finally:
        pool.close()


def build_embedder(settings: Settings) -> Embedder:
    """Build the local fastembed adapter; it loads no model until first use."""
    cache_dir = settings.embedding_cache_dir
    embedder: Embedder = FastembedEmbedder(
        model_id=settings.embedding_model_id,
        cache_dir=str(cache_dir) if cache_dir is not None else None,
        offline=settings.embedding_offline,
    )
    return embedder


def build_chat_model(settings: Settings, *, clock: Clock) -> ChatModel:
    """Build the Anthropic adapter. A blank key fails per request, never here."""
    chat_model: ChatModel = AnthropicChatModel(
        api_key=settings.anthropic_api_key or SecretStr(""),
        model_id=settings.anthropic_model_id,
        base_url=settings.anthropic_base_url,
        timeout_seconds=settings.anthropic_timeout_seconds,
        clock=clock,
    )
    return chat_model


def build_ask_service(
    settings: Settings,
    *,
    store: EvidenceStore,
    embedder: Embedder,
    chat_model: ChatModel,
    clock: Clock,
) -> AskService:
    return AskService(
        embedder=embedder,
        store=store,
        chat_model=chat_model,
        bundle_id=settings.chat_bundle_id,
        k=settings.retrieval_k,
        similarity_floor=settings.similarity_floor,
        max_tokens=settings.anthropic_max_tokens,
        clock=clock,
        retrieval_mode=settings.retrieval_mode,
        retrieval_list_size=settings.retrieval_list_size,
        trigram_threshold=settings.trigram_threshold,
    )


def build_ingestion_service(
    settings: Settings,
    *,
    store: EvidenceStore,
    embedder: Embedder,
    clock: Clock,
) -> IngestionService:
    """Wire the ingestion service; reject an embedder that does not fit the column."""
    if embedder.dimensions != EMBEDDING_DIMENSIONS:
        raise RecromancerError(
            ErrorCode.CONFIG_INVALID,
            f"embedder dimensions {embedder.dimensions} != column dimensions "
            f"{EMBEDDING_DIMENSIONS}",
        )
    return IngestionService(
        read=read_bundle,
        chunk=functools.partial(
            chunk_item, size=DEFAULT_CHUNK_SIZE, overlap=DEFAULT_CHUNK_OVERLAP
        ),
        chunk_size=DEFAULT_CHUNK_SIZE,
        chunk_overlap=DEFAULT_CHUNK_OVERLAP,
        embedder=embedder,
        store=store,
        clock=clock,
    )
