"""FastAPI application factory with CORS, SQLite/Chroma lifecycle, and versioned routers."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.checkpoint import CheckpointManager
from app.core.config import Settings, get_settings
from app.profiler.github_client import GitHubClient
from app.providers.llm_router import LLMRouter
from app.retrieval.embeddings import Embedder
from app.retrieval.tinyfish import TinyFetchClient, TinySearchClient
from app.routes import health, runs
from app.services.runner import RunEventBus, RunOrchestrator
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore


def create_app(
    settings: Settings | None = None,
    *,
    chroma_store: ChromaStore | None = None,
    llm_router: LLMRouter | None = None,
    embedder: Embedder | None = None,
    github_client: GitHubClient | None = None,
    tinysearch_client: TinySearchClient | None = None,
    tinyfetch_client: TinyFetchClient | None = None,
) -> FastAPI:
    """Construct and configure the PathFinder FastAPI application."""
    cfg = settings or get_settings()
    cfg.ensure_data_dirs()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        sqlite = SQLiteStore(cfg.sqlite_path)
        sqlite.init_schema()
        chroma = chroma_store or ChromaStore(persist_dir=cfg.chroma_dir)
        checkpoint_manager = CheckpointManager(cfg.checkpoint_sqlite_path)
        await checkpoint_manager.start()
        event_bus = RunEventBus()
        orchestrator = RunOrchestrator(
            sqlite=sqlite,
            chroma=chroma,
            event_bus=event_bus,
            settings=cfg,
            llm_router=llm_router,
            embedder=embedder,
            checkpoint_manager=checkpoint_manager,
            github_client=github_client,
            tinysearch_client=tinysearch_client,
            tinyfetch_client=tinyfetch_client,
        )

        app.state.sqlite = sqlite
        app.state.chroma = chroma
        app.state.event_bus = event_bus
        app.state.orchestrator = orchestrator
        try:
            yield
        finally:
            await orchestrator.shutdown()

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="Verifiable Research-to-Code Backend API with SSE streaming and hybrid storage.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            "Last-Event-ID",
            "X-LLM-Api-Key",
            "X-LLM-Provider",
            "X-GitHub-Token",
        ],
    )

    application.dependency_overrides[get_settings] = lambda: cfg
    application.include_router(health.router)
    application.include_router(runs.router)
    return application


app = create_app()
