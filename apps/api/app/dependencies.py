"""FastAPI dependency helpers for accessing app-scoped services."""

from fastapi import Request

from app.services.runner import RunEventBus, RunOrchestrator
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore


def get_sqlite_store(request: Request) -> SQLiteStore:
    return request.app.state.sqlite


def get_chroma_store(request: Request) -> ChromaStore:
    return request.app.state.chroma


def get_event_bus(request: Request) -> RunEventBus:
    return request.app.state.event_bus


def get_orchestrator(request: Request) -> RunOrchestrator:
    return request.app.state.orchestrator
