"""Async run lifecycle manager, checkpointed M2 execution, and real-time SSE event bus."""

import asyncio
from collections import defaultdict
import json
from typing import Any, AsyncIterator
from uuid import uuid4

from app.agents.checkpoint import CheckpointManager
from app.agents.m2_graph import M2AgentState, M2Workflow
from app.core.config import Settings
from app.core.context import RequestSecrets, bind_request_secrets
from app.core.security import ValidatedUpload
from app.profiler.github_client import GitHubClient, GitHubClientError
from app.profiler.schemas import RepoBlueprint
from app.providers.llm_router import LLMRouter
from app.retrieval.embeddings import DefaultEmbeddingProvider, Embedder
from app.retrieval.hybrid_rag import HybridRAG
from app.retrieval.tinyfish import TinyFetchClient, TinySearchClient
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
    """Schedules and executes PathFinder runs via checkpointed LangGraph + Hybrid RAG."""

    def __init__(
        self,
        sqlite: SQLiteStore,
        chroma: ChromaStore,
        event_bus: RunEventBus,
        *,
        settings: Settings | None = None,
        llm_router: LLMRouter | None = None,
        embedder: Embedder | None = None,
        checkpoint_manager: CheckpointManager | None = None,
        github_client: GitHubClient | None = None,
        tinysearch_client: TinySearchClient | None = None,
        tinyfetch_client: TinyFetchClient | None = None,
    ) -> None:
        self.sqlite = sqlite
        self.chroma = chroma
        self.event_bus = event_bus
        self.settings = settings or Settings()
        self.llm_router = llm_router or LLMRouter(self.settings)
        self.embedder: Embedder = embedder or DefaultEmbeddingProvider(self.settings)
        self.hybrid_rag = HybridRAG(sqlite=sqlite, chroma=chroma, embedder=self.embedder)
        self.github_client = github_client or GitHubClient(sqlite=sqlite)
        self.tinysearch_client = tinysearch_client or TinySearchClient(self.settings)
        self.tinyfetch_client = tinyfetch_client or TinyFetchClient(self.settings)
        self.checkpoint_manager = checkpoint_manager or CheckpointManager(
            self.settings.checkpoint_sqlite_path
        )
        self.workflow = M2Workflow(
            llm_router=self.llm_router,
            hybrid_rag=self.hybrid_rag,
            checkpoint_manager=self.checkpoint_manager,
        )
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
        source_id_by_sha: dict[str, str] = {}
        for item in uploads:
            source_id = uuid4().hex
            source_id_by_sha[item.sha256] = source_id
            collection = await asyncio.to_thread(self.chroma.get_or_create_doc_collection, item.sha256)
            await asyncio.to_thread(
                self.sqlite.add_source,
                source_id=source_id,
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
                    "source_id": source_id,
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
                uploads=uploads,
                upload_summaries=upload_summaries,
                source_id_by_sha=source_id_by_sha,
                secrets=secrets,
            )
        )
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)
        return run

    async def resume_run(self, *, run_id: str, secrets: RequestSecrets) -> dict[str, Any]:
        """Resume synthesis from a checkpointed run_id using newly provided RAM-only secrets."""
        run = await asyncio.to_thread(self.sqlite.get_run, run_id)
        if not run:
            raise ValueError("Run not found.")

        checkpoint = await self.checkpoint_manager.get_latest_checkpoint(run_id)
        if not checkpoint:
            raise ValueError("No LangGraph checkpoint exists for this run.")

        await asyncio.to_thread(self.sqlite.update_run_status, run_id, status="running")
        await self._emit(
            run_id=run_id,
            event_type="stage_started",
            node_name="resume",
            message="Resuming checkpointed run directly at synthesis with updated provider context.",
            payload={"has_byok": secrets.has_byok, "checkpoint_id": checkpoint.get("checkpoint_id")},
        )

        sources = await asyncio.to_thread(self.sqlite.list_sources, run_id)
        upload_summaries = [
            {
                "source_id": s["id"],
                "filename": s["uri_or_filename"],
                "sha256": s.get("sha256"),
                "chroma_collection": (s.get("metadata") or {}).get("chroma_collection"),
            }
            for s in sources
            if s.get("source_type") == "upload"
        ]

        task = asyncio.create_task(
            self._execute_resume(
                run_id=run_id,
                upload_summaries=upload_summaries,
                secrets=secrets,
            )
        )
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)
        return await asyncio.to_thread(self.sqlite.get_run, run_id)  # type: ignore[return-value]

    async def shutdown(self) -> None:
        """Cancel active run tasks cleanly and close the SQLite checkpoint connection."""
        if self._active_tasks:
            for task in list(self._active_tasks):
                task.cancel()
            await asyncio.gather(*self._active_tasks, return_exceptions=True)
        await self.checkpoint_manager.close()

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
        uploads: list[ValidatedUpload],
        upload_summaries: list[dict[str, Any]],
        source_id_by_sha: dict[str, str],
        secrets: RequestSecrets,
    ) -> None:
        """Execute Milestone 2 indexing + checkpointed LangGraph pipeline."""
        try:
            with bind_request_secrets(secrets):
                await asyncio.to_thread(self.sqlite.update_run_status, run_id, status="running")
                await self._emit(
                    run_id=run_id,
                    event_type="stage_started",
                    node_name="intake_profiler",
                    message="Bound RAM-only request secrets and started ingestion.",
                    payload={
                        "has_byok": secrets.has_byok,
                        "has_github_token": secrets.has_github_token,
                        "private_cache_bypassed": is_private_repo,
                    },
                )

                source_hashes = [u["sha256"] for u in upload_summaries if u.get("sha256")]
                all_uploads_to_index: list[ValidatedUpload] = list(uploads)
                local_source_id_by_sha = dict(source_id_by_sha)

                repo_blueprint: RepoBlueprint | None = None
                if repo_url:
                    try:
                        repo_blueprint = await self.github_client.fetch_and_profile(
                            repo_url,
                            is_private_repo=is_private_repo,
                            github_token=secrets.github_token,
                        )
                        await self._emit(
                            run_id=run_id,
                            event_type="repo_profiled",
                            node_name="repo_profiler",
                            message=(
                                f"Loaded cached blueprint for {repo_blueprint.owner}/{repo_blueprint.repo} "
                                f"at {repo_blueprint.commit_sha[:8]} (0 fetch calls)."
                                if repo_blueprint.cache_hit
                                else f"Profiled {repo_blueprint.profiled_files}/{repo_blueprint.total_files} files "
                                f"in {repo_blueprint.owner}/{repo_blueprint.repo} via {repo_blueprint.profiler_backend}."
                            ),
                            payload={
                                "repo_url": repo_blueprint.repo_url,
                                "commit_sha": repo_blueprint.commit_sha,
                                "tree_sha": repo_blueprint.tree_sha,
                                "is_private": repo_blueprint.is_private,
                                "cache_hit": repo_blueprint.cache_hit,
                                "private_cache_bypassed": repo_blueprint.is_private,
                                "total_files": repo_blueprint.total_files,
                                "profiled_files": repo_blueprint.profiled_files,
                                "languages": repo_blueprint.languages,
                                "profiler_backend": repo_blueprint.profiler_backend,
                            },
                        )
                    except GitHubClientError as exc:
                        await self._emit(
                            run_id=run_id,
                            event_type="stage_warning",
                            node_name="repo_profiler",
                            message=f"Repository profiling degraded: {exc}",
                            payload={
                                "status_code": exc.status_code,
                                "rate_limit_remaining": exc.rate_limit_remaining,
                            },
                        )

                if doc_url:
                    fetch_resp = await self.tinyfetch_client.fetch_urls([doc_url])
                    fetched_ok = [d for d in fetch_resp.documents if d.ok]
                    for doc in fetched_ok:
                        adapted = doc.to_validated_upload()
                        src_id = uuid4().hex
                        local_source_id_by_sha[adapted.sha256] = src_id
                        if adapted.sha256 not in source_hashes:
                            source_hashes.append(adapted.sha256)
                        all_uploads_to_index.append(adapted)
                        await asyncio.to_thread(
                            self.sqlite.add_source,
                            source_id=src_id,
                            run_id=run_id,
                            source_type="web_fetch",
                            title=doc.title,
                            uri_or_filename=doc.url,
                            sha256=adapted.sha256,
                            metadata={"char_count": doc.char_count},
                        )
                    await self._emit(
                        run_id=run_id,
                        event_type="urls_fetched",
                        node_name="tinyfetch",
                        message=(
                            f"Fetched {len(fetched_ok)} URL(s) into Markdown for hybrid indexing."
                            if fetched_ok
                            else f"TinyFetch returned no content ({fetch_resp.error or 'empty'})."
                        ),
                        payload={
                            "fetched_count": len(fetched_ok),
                            "blocked_urls": fetch_resp.blocked_urls,
                            "degraded": fetch_resp.degraded,
                        },
                    )

                web_search_results: list[dict[str, Any]] = []
                should_search = bool(self.settings.tinyfish_api_key.strip()) or mode == "literature"
                if should_search:
                    search_category = "research_paper" if mode == "literature" else "web"
                    search_resp = await self.tinysearch_client.search(
                        query,
                        category=search_category,
                        max_results=6,
                    )
                    web_search_results = [item.model_dump(mode="json") for item in search_resp.results]
                    for item in search_resp.results:
                        await asyncio.to_thread(
                            self.sqlite.add_source,
                            source_id=uuid4().hex,
                            run_id=run_id,
                            source_type="tinysearch",
                            title=item.title,
                            uri_or_filename=item.url,
                            metadata={
                                "category": search_category,
                                "source": item.source,
                                "published_date": item.published_date,
                            },
                        )
                    await self._emit(
                        run_id=run_id,
                        event_type="web_searched",
                        node_name="tinysearch",
                        message=(
                            f"Discovered {len(web_search_results)} {search_category} source(s) via TinySearch."
                            if web_search_results
                            else f"TinySearch returned no results ({search_resp.error or 'empty'})."
                        ),
                        payload={
                            "category": search_category,
                            "results_count": len(web_search_results),
                            "degraded": search_resp.degraded,
                        },
                    )

                if all_uploads_to_index:
                    index_stats = await self.hybrid_rag.index_uploads(
                        run_id=run_id,
                        uploads=all_uploads_to_index,
                        source_id_by_sha=local_source_id_by_sha,
                    )
                    await self._emit(
                        run_id=run_id,
                        event_type="rag_indexed",
                        node_name="hybrid_rag",
                        message=f"Indexed {index_stats.total_chunks} chunks into SQLite FTS5"
                        + (
                            f" + Chroma ({index_stats.embedder_name})."
                            if index_stats.vector_indexed
                            else " (FTS5 BM25 mode; no local embedding daemon active)."
                        ),
                        payload={
                            "total_chunks": index_stats.total_chunks,
                            "vector_indexed": index_stats.vector_indexed,
                            "embedder": index_stats.embedder_name,
                            "collections": index_stats.indexed_collections,
                        },
                    )

                async def graph_emitter(
                    event_type: str,
                    message: str,
                    node_name: str | None,
                    payload: dict[str, Any] | None,
                ) -> None:
                    await self._emit(
                        run_id=run_id,
                        event_type=event_type,
                        message=message,
                        node_name=node_name,
                        payload=payload,
                    )

                initial_state: M2AgentState = {
                    "run_id": run_id,
                    "mode": mode,
                    "query": query,
                    "repo_url": repo_url,
                    "doc_url": doc_url,
                    "is_private_repo": bool(repo_blueprint.is_private) if repo_blueprint else is_private_repo,
                    "response_language": response_language,
                    "source_hashes": source_hashes,
                    "repo_blueprint_summary": repo_blueprint.to_compact_summary() if repo_blueprint else "",
                    "web_search_results": web_search_results,
                    "provider_attempts": [],
                }
                final_state = await self.workflow.execute(
                    initial_state=initial_state,
                    emitter=graph_emitter,
                )
                await self._finalize_state(
                    run_id=run_id,
                    final_state=final_state,
                    upload_summaries=upload_summaries,
                    repo_blueprint=repo_blueprint,
                    web_search_results=web_search_results,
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

    async def _execute_resume(
        self,
        *,
        run_id: str,
        upload_summaries: list[dict[str, Any]],
        secrets: RequestSecrets,
    ) -> None:
        try:
            with bind_request_secrets(secrets):

                async def graph_emitter(
                    event_type: str,
                    message: str,
                    node_name: str | None,
                    payload: dict[str, Any] | None,
                ) -> None:
                    await self._emit(
                        run_id=run_id,
                        event_type=event_type,
                        message=message,
                        node_name=node_name,
                        payload=payload,
                    )

                final_state = await self.workflow.resume_synthesis(
                    run_id=run_id,
                    emitter=graph_emitter,
                )
                await self._finalize_state(
                    run_id=run_id,
                    final_state=final_state,
                    upload_summaries=upload_summaries,
                )
        except asyncio.CancelledError:
            await asyncio.to_thread(
                self.sqlite.update_run_status,
                run_id,
                status="failed",
                error_message="Resumed run cancelled during server shutdown.",
            )
            raise
        except Exception as exc:  # pragma: no cover - defensive fallback
            await asyncio.to_thread(
                self.sqlite.update_run_status,
                run_id,
                status="failed",
                error_message=f"Resume failed ({type(exc).__name__}).",
            )
            await self._emit(
                run_id=run_id,
                event_type="run_failed",
                node_name="orchestrator",
                message="Resumed run failed unexpectedly.",
                payload={"error_type": type(exc).__name__},
            )

    async def _finalize_state(
        self,
        *,
        run_id: str,
        final_state: M2AgentState,
        upload_summaries: list[dict[str, Any]],
        repo_blueprint: RepoBlueprint | None = None,
        web_search_results: list[dict[str, Any]] | None = None,
    ) -> None:
        degraded = bool(final_state.get("degraded", False))
        chunks = final_state.get("retrieved_chunks") or []
        effective_web_results = (
            web_search_results if web_search_results is not None else (final_state.get("web_search_results") or [])
        )
        provider_used = str(final_state.get("provider_used") or "unknown")
        model_used = str(final_state.get("model_used") or "unknown")
        markdown_report = str(final_state.get("synthesis_markdown") or "")
        grounding_score = 1.0 if (not degraded or chunks or repo_blueprint or effective_web_results) else 0.0

        deliverable = {
            "contract_version": "2.0.0-m3",
            "milestone_stage": "M3_PROFILER_TINYFISH_PIPELINE",
            "mode": final_state.get("mode"),
            "intent": final_state.get("intent"),
            "sub_queries": final_state.get("sub_queries") or [],
            "query": final_state.get("query"),
            "repo_url": final_state.get("repo_url"),
            "doc_url": final_state.get("doc_url"),
            "response_language": final_state.get("response_language"),
            "private_cache_bypassed": bool(final_state.get("is_private_repo", False)),
            "retrieval_mode": final_state.get("retrieval_mode", "empty"),
            "repo_blueprint": repo_blueprint.model_dump(mode="json") if repo_blueprint else None,
            "web_sources": effective_web_results,
            "evidence": chunks,
            "uploads": upload_summaries,
            "provider_used": provider_used,
            "model_used": model_used,
            "fallback_used": bool(final_state.get("fallback_used", False)),
            "degraded": degraded,
            "provider_attempts": final_state.get("provider_attempts") or [],
        }

        await asyncio.to_thread(
            self.sqlite.save_artifact,
            run_id=run_id,
            deliverable=deliverable,
            markdown_report=markdown_report,
        )

        final_status = "degraded" if degraded else "completed"
        terminal_event = "run_degraded" if degraded else "run_completed"
        await asyncio.to_thread(
            self.sqlite.update_run_status,
            run_id,
            status=final_status,
            provider_used=f"{provider_used}:{model_used}",
            grounding_score=grounding_score,
        )
        await self._emit(
            run_id=run_id,
            event_type=terminal_event,
            node_name="verifier",
            message=(
                "Run finished in 0-Token Evidence Workbench mode (all LLM tiers unavailable)."
                if degraded
                else "Run completed cleanly and grounded deliverable persisted."
            ),
            payload={
                "status": final_status,
                "provider_used": provider_used,
                "model_used": model_used,
                "degraded": degraded,
                "grounding_score": grounding_score,
            },
        )
