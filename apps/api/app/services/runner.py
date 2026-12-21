"""Async run lifecycle manager and real-time SSE event bus."""

import asyncio
from collections import defaultdict
import json
from typing import Any, AsyncIterator
from uuid import uuid4

from app.core.context import RequestSecrets, bind_request_secrets
from app.core.security import ValidatedUpload
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore

TERMINAL_STATUSES = {"completed", "degraded", "failed"}


class RunEventBus:
    """In-memory pub/sub notifier paired with SQLite persistence for reliable SSE replay."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def publish(self, run_id: str, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(run_id, ())):
            queue.put_nowait(event)

    async def stream(
        self,
        sqlite: SQLiteStore,
        run_id: str,
        *,
        after_seq: int = 0,
    ) -> AsyncIterator[str]:
        """Yield formatted SSE frames: replay missed DB rows, then stream live events."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers[run_id].add(queue)
        last_seq = after_seq
        try:
            history = await asyncio.to_thread(sqlite.list_events, run_id, after_seq=last_seq)
            for event in history:
                last_seq = max(last_seq, int(event["seq"]))
                yield _format_sse(event)

            run = await asyncio.to_thread(sqlite.get_run, run_id)
            if run and run["status"] in TERMINAL_STATUSES:
                return

            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    run = await asyncio.to_thread(sqlite.get_run, run_id)
                    if run and run["status"] in TERMINAL_STATUSES:
                        return
                    yield ": heartbeat\n\n"
                    continue

                seq = int(event["seq"])
                if seq <= last_seq:
                    continue
                last_seq = seq
                yield _format_sse(event)
                if event.get("event_type") in {"run_completed", "run_degraded", "run_failed"}:
                    return
        finally:
            self._subscribers[run_id].discard(queue)
            if not self._subscribers[run_id]:
                self._subscribers.pop(run_id, None)


def _format_sse(event: dict[str, Any]) -> str:
    payload = json.dumps(event, ensure_ascii=False)
    return f"id: {event['seq']}\nevent: {event['event_type']}\ndata: {payload}\n\n"


class RunOrchestrator:
    """Schedules and executes PathFinder runs without blocking the FastAPI event loop."""

    def __init__(self, sqlite: SQLiteStore, chroma: ChromaStore, event_bus: RunEventBus) -> None:
        self.sqlite = sqlite
        self.chroma = chroma
        self.event_bus = event_bus
        self._active_tasks: set[asyncio.Task[Any]] = set()

    async def start_run(
        self,
        *,
        mode: str,
        query: str,
        repo_url: str | None,
        doc_url: str | None,
        is_private_repo: bool,
        response_language: str,
        uploads: list[ValidatedUpload],
        secrets: RequestSecrets,
    ) -> dict[str, Any]:
        """Persist a new run, register isolated Chroma collections for uploads, and launch execution."""
        run_id = uuid4().hex
        run = await asyncio.to_thread(
            self.sqlite.create_run,
            run_id=run_id,
            mode=mode,
            query=query,
            repo_url=repo_url,
            doc_url=doc_url,
            is_private_repo=is_private_repo,
            response_language=response_language,
        )

        upload_summaries: list[dict[str, Any]] = []
        for item in uploads:
            collection = await asyncio.to_thread(self.chroma.get_or_create_doc_collection, item.sha256)
            await asyncio.to_thread(
                self.sqlite.add_source,
                source_id=uuid4().hex,
                run_id=run_id,
                source_type="upload",
                title=item.filename,
                uri_or_filename=item.filename,
                sha256=item.sha256,
                metadata={
                    "extension": item.extension,
                    "size_bytes": item.size_bytes,
                    "chroma_collection": collection.name,
                },
            )
            upload_summaries.append(
                {
                    "filename": item.filename,
                    "sha256": item.sha256,
                    "chroma_collection": collection.name,
                }
            )

        if repo_url:
            await asyncio.to_thread(
                self.sqlite.add_source,
                source_id=uuid4().hex,
                run_id=run_id,
                source_type="github_repo",
                title=repo_url,
                uri_or_filename=repo_url,
                metadata={"is_private": is_private_repo},
            )

        if doc_url:
            await asyncio.to_thread(
                self.sqlite.add_source,
                source_id=uuid4().hex,
                run_id=run_id,
                source_type="reference_url",
                title=doc_url,
                uri_or_filename=doc_url,
            )

        await self._emit(
            run_id=run_id,
            event_type="run_queued",
            node_name="intake",
            message="Run accepted and persisted; awaiting worker execution.",
            payload={"mode": mode, "uploads_count": len(upload_summaries)},
        )

        task = asyncio.create_task(
            self._execute_run(
                run_id=run_id,
                mode=mode,
                query=query,
                repo_url=repo_url,
                doc_url=doc_url,
                is_private_repo=is_private_repo,
                response_language=response_language,
                upload_summaries=upload_summaries,
                secrets=secrets,
            )
        )
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)
        return run

    async def shutdown(self) -> None:
        """Wait briefly for active tasks or cancel cleanly on server shutdown."""
        if not self._active_tasks:
            return
        for task in list(self._active_tasks):
            task.cancel()
        await asyncio.gather(*self._active_tasks, return_exceptions=True)

    async def _emit(
        self,
        *,
        run_id: str,
        event_type: str,
        message: str,
        node_name: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        event = await asyncio.to_thread(
            self.sqlite.append_event,
            run_id=run_id,
            event_type=event_type,
            node_name=node_name,
            message=message,
            payload=payload,
        )
        self.event_bus.publish(run_id, event)

    async def _execute_run(
        self,
        *,
        run_id: str,
        mode: str,
        query: str,
        repo_url: str | None,
        doc_url: str | None,
        is_private_repo: bool,
        response_language: str,
        upload_summaries: list[dict[str, Any]],
        secrets: RequestSecrets,
    ) -> None:
        """Milestone 1 deterministic pipeline exercising storage, isolation, and SSE streaming."""
        try:
            with bind_request_secrets(secrets):
                await asyncio.to_thread(self.sqlite.update_run_status, run_id, status="running")
                await self._emit(
                    run_id=run_id,
                    event_type="stage_started",
                    node_name="intake_profiler",
                    message="Validated inputs, isolated Chroma collections, and bound RAM-only request context.",
                    payload={
                        "has_byok": secrets.has_byok,
                        "has_github_token": secrets.has_github_token,
                        "private_cache_bypassed": is_private_repo,
                    },
                )

                # Yield once to event loop so SSE subscribers receive ordered transitions.
                await asyncio.sleep(0.01)

                await self._emit(
                    run_id=run_id,
                    event_type="stage_completed",
                    node_name="pipeline_stub",
                    message="Milestone 1 foundation pipeline prepared structured contract output (full LLM/AST agent arrives in M2-M4).",
                    payload={"uploads": upload_summaries},
                )

                deliverable = {
                    "contract_version": "2.0.0-m1",
                    "milestone_stage": "M1_FOUNDATION_STUB",
                    "mode": mode,
                    "query": query,
                    "repo_url": repo_url,
                    "doc_url": doc_url,
                    "response_language": response_language,
                    "private_cache_bypassed": is_private_repo,
                    "uploads": upload_summaries,
                    "notes": "Milestone 1 verifies async SQLite WAL persistence, Chroma SHA-256 isolation, security guards, and SSE contracts.",
                }
                markdown_report = (
                    f"# PathFinder 2.0 Run Summary ({mode.title()})\n\n"
                    f"- **Run ID:** `{run_id}`\n"
                    f"- **Query:** {query}\n"
                    f"- **Language:** {response_language}\n"
                    f"- **Stage:** Milestone 1 Foundation Contract Stub (LLM/AST synthesis ships in M2-M4)\n"
                )
                await asyncio.to_thread(
                    self.sqlite.save_artifact,
                    run_id=run_id,
                    deliverable=deliverable,
                    markdown_report=markdown_report,
                )
                await asyncio.to_thread(
                    self.sqlite.update_run_status,
                    run_id,
                    status="completed",
                    provider_used="m1-deterministic-stub",
                    grounding_score=1.0,
                )
                await self._emit(
                    run_id=run_id,
                    event_type="run_completed",
                    node_name="verifier",
                    message="Run completed cleanly and artifact persisted.",
                    payload={"status": "completed", "grounding_score": 1.0},
                )
        except asyncio.CancelledError:
            await asyncio.to_thread(
                self.sqlite.update_run_status,
                run_id,
                status="failed",
                error_message="Run cancelled during server shutdown.",
            )
            raise
        except Exception as exc:  # pragma: no cover - defensive fallback
            await asyncio.to_thread(
                self.sqlite.update_run_status,
                run_id,
                status="failed",
                error_message=f"Execution failed ({type(exc).__name__}).",
            )
            await self._emit(
                run_id=run_id,
                event_type="run_failed",
                node_name="orchestrator",
                message="Run failed unexpectedly.",
                payload={"error_type": type(exc).__name__},
            )
