"""Async run lifecycle manager, checkpointed M4 execution, Knowledge Cache, and SSE event bus."""

import asyncio
from collections import defaultdict
import json
from typing import Any, AsyncIterator
from uuid import uuid4

from app.agents.checkpoint import CheckpointManager
from app.agents.m4_graph import M4AgentState, M4Workflow
from app.core.config import Settings
from app.core.context import RequestSecrets, bind_request_secrets
from app.core.security import ValidatedUpload
from app.profiler.github_client import GitHubClient, GitHubClientError
from app.profiler.rust_profiler import get_default_profiler
from app.profiler.schemas import RepoBlueprint
from app.providers.llm_router import LLMRouter
from app.retrieval.embeddings import DefaultEmbeddingProvider, Embedder
from app.retrieval.hybrid_rag import HybridRAG
from app.retrieval.tinyfish import TinyFetchClient, TinySearchClient
from app.storage.chroma import ChromaStore
from app.storage.knowledge_cache import KnowledgeCacheService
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
        self.github_client = github_client or GitHubClient(sqlite=sqlite, profiler=get_default_profiler())
        self.tinysearch_client = tinysearch_client or TinySearchClient(self.settings)
        self.tinyfetch_client = tinyfetch_client or TinyFetchClient(self.settings)
        from app.storage.rust_matcher import get_default_knowledge_matcher

        self.knowledge_cache = KnowledgeCacheService(
            sqlite=sqlite, matcher=get_default_knowledge_matcher()
        )
        self.checkpoint_manager = checkpoint_manager or CheckpointManager(
            self.settings.checkpoint_sqlite_path
        )
        self.workflow = M4Workflow(
            llm_router=self.llm_router,
            hybrid_rag=self.hybrid_rag,
            checkpoint_manager=self.checkpoint_manager,
            tinysearch_client=self.tinysearch_client,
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
        repo_urls: list[str] | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Persist a new run, register isolated Chroma collections for uploads, and launch execution."""
        all_repo_urls: list[str] = []
        for candidate in [*(repo_urls or []), *([repo_url] if repo_url else [])]:
            if candidate and candidate not in all_repo_urls:
                all_repo_urls.append(candidate)
        primary_repo_url = all_repo_urls[0] if all_repo_urls else None

        run_id = uuid4().hex
        run = await asyncio.to_thread(
            self.sqlite.create_run,
            run_id=run_id,
            mode=mode,
            query=query,
            repo_url=primary_repo_url,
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

        for rurl in all_repo_urls:
            await asyncio.to_thread(
                self.sqlite.add_source,
                source_id=uuid4().hex,
                run_id=run_id,
                source_type="github_repo",
                title=rurl,
                uri_or_filename=rurl,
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
                repo_urls=all_repo_urls,
                doc_url=doc_url,
                is_private_repo=is_private_repo,
                force_refresh=force_refresh,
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
        repo_urls: list[str],
        doc_url: str | None,
        is_private_repo: bool,
        force_refresh: bool,
        response_language: str,
        uploads: list[ValidatedUpload],
        upload_summaries: list[dict[str, Any]],
        source_id_by_sha: dict[str, str],
        secrets: RequestSecrets,
    ) -> None:
        """Execute Milestone 4 profiling, Knowledge Cache check, bounded LangGraph, and grounding audit."""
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
                        "repos_count": len(repo_urls),
                        "force_refresh": force_refresh,
                    },
                )

                source_hashes = [u["sha256"] for u in upload_summaries if u.get("sha256")]
                known_doc_names = [u["filename"] for u in upload_summaries if u.get("filename")]
                known_urls: list[str] = [doc_url] if doc_url else []
                all_uploads_to_index: list[ValidatedUpload] = list(uploads)
                local_source_id_by_sha = dict(source_id_by_sha)

                repo_blueprints: list[RepoBlueprint] = []
                any_private = is_private_repo
                for rurl in repo_urls:
                    try:
                        bp = await self.github_client.fetch_and_profile(
                            rurl,
                            is_private_repo=is_private_repo,
                            github_token=secrets.github_token,
                        )
                        repo_blueprints.append(bp)
                        if bp.is_private:
                            any_private = True
                        await self._emit(
                            run_id=run_id,
                            event_type="repo_profiled",
                            node_name="repo_profiler",
                            message=(
                                f"Loaded cached blueprint for {bp.owner}/{bp.repo} "
                                f"at {bp.commit_sha[:8]} (0 fetch calls)."
                                if bp.cache_hit
                                else f"Profiled {bp.profiled_files}/{bp.total_files} files "
                                f"in {bp.owner}/{bp.repo} via {bp.profiler_backend}."
                            ),
                            payload={
                                "repo_url": bp.repo_url,
                                "commit_sha": bp.commit_sha,
                                "tree_sha": bp.tree_sha,
                                "is_private": bp.is_private,
                                "cache_hit": bp.cache_hit,
                                "private_cache_bypassed": bp.is_private,
                                "total_files": bp.total_files,
                                "profiled_files": bp.profiled_files,
                                "languages": bp.languages,
                                "profiler_backend": bp.profiler_backend,
                            },
                        )
                    except GitHubClientError as exc:
                        await self._emit(
                            run_id=run_id,
                            event_type="stage_warning",
                            node_name="repo_profiler",
                            message=f"Repository profiling degraded for {rurl}: {exc}",
                            payload={
                                "repo_url": rurl,
                                "status_code": exc.status_code,
                                "rate_limit_remaining": exc.rate_limit_remaining,
                            },
                        )

                # Check Verified-Only Public Knowledge Cache (strictly bypassed for private repos).
                cache_match = await asyncio.to_thread(
                    self.knowledge_cache.lookup,
                    mode=mode,
                    query=query,
                    repo_blueprints=repo_blueprints,
                    doc_hashes=source_hashes,
                    is_private=any_private,
                    force_refresh=force_refresh,
                )
                cache_decision = cache_match.decision
                await self._emit(
                    run_id=run_id,
                    event_type="cache_checked",
                    node_name="knowledge_cache",
                    message=f"Knowledge Cache: {cache_decision.status} — {cache_decision.reason}",
                    payload=cache_decision.model_dump(mode="json"),
                )

                # HIT_EXACT: return verified cached deliverable immediately at 0 LLM tokens!
                if cache_decision.status == "HIT_EXACT" and cache_match.entry is not None:
                    cached_deliv = dict(cache_match.entry["deliverable"])
                    cached_deliv["knowledge_cache"] = cache_decision.model_dump(mode="json")
                    cached_md = str(cache_match.entry["markdown_report"])
                    score = float(cache_match.entry["grounding_score"])
                    await asyncio.to_thread(
                        self.sqlite.save_artifact,
                        run_id=run_id,
                        deliverable=cached_deliv,
                        markdown_report=cached_md,
                    )
                    await asyncio.to_thread(
                        self.sqlite.update_run_status,
                        run_id,
                        status="completed",
                        provider_used="knowledge-cache:verified",
                        grounding_score=score,
                    )
                    await self._emit(
                        run_id=run_id,
                        event_type="run_completed",
                        node_name="knowledge_cache",
                        message="Served verified exact match from Public Knowledge Cache (0 LLM tokens).",
                        payload={
                            "status": "completed",
                            "provider_used": "knowledge-cache",
                            "model_used": "verified",
                            "degraded": False,
                            "grounding_score": score,
                            "cache_status": "HIT_EXACT",
                        },
                    )
                    return

                if doc_url:
                    fetch_resp = await self.tinyfetch_client.fetch_urls([doc_url])
                    fetched_ok = [d for d in fetch_resp.documents if d.ok]
                    for doc in fetched_ok:
                        adapted = doc.to_validated_upload()
                        src_id = uuid4().hex
                        local_source_id_by_sha[adapted.sha256] = src_id
                        if adapted.sha256 not in source_hashes:
                            source_hashes.append(adapted.sha256)
                        if adapted.filename not in known_doc_names:
                            known_doc_names.append(adapted.filename)
                        if doc.url not in known_urls:
                            known_urls.append(doc.url)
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
                        if item.url not in known_urls:
                            known_urls.append(item.url)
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

                blueprint_summary = "\n\n---\n\n".join(
                    bp.to_compact_summary() for bp in repo_blueprints
                )
                deltas_summary = "\n".join(d.compact_summary() for d in cache_decision.repo_deltas)

                initial_state: M4AgentState = {
                    "run_id": run_id,
                    "mode": mode,
                    "query": query,
                    "repo_url": repo_urls[0] if repo_urls else None,
                    "repo_urls": repo_urls,
                    "doc_url": doc_url,
                    "is_private_repo": any_private,
                    "response_language": response_language,
                    "source_hashes": source_hashes,
                    "known_doc_names": known_doc_names,
                    "known_urls": known_urls,
                    "repo_blueprints_json": [bp.model_dump(mode="json") for bp in repo_blueprints],
                    "repo_blueprint_summary": blueprint_summary,
                    "web_search_results": web_search_results,
                    "cache_decision": cache_decision.model_dump(mode="json"),
                    "cached_draft_markdown": (
                        str(cache_match.entry["markdown_report"])
                        if cache_decision.status == "HIT_REFINE" and cache_match.entry is not None
                        else ""
                    ),
                    "repo_deltas_summary": deltas_summary,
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
                    repo_blueprints=repo_blueprints,
                    web_search_results=web_search_results,
                    cache_decision=cache_decision.model_dump(mode="json"),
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
        final_state: M4AgentState,
        upload_summaries: list[dict[str, Any]],
        repo_blueprints: list[RepoBlueprint] | None = None,
        web_search_results: list[dict[str, Any]] | None = None,
        cache_decision: dict[str, Any] | None = None,
    ) -> None:
        degraded = bool(final_state.get("degraded", False))
        chunks = final_state.get("retrieved_chunks") or []
        effective_bps = (
            repo_blueprints
            if repo_blueprints is not None
            else [RepoBlueprint.model_validate(bp) for bp in (final_state.get("repo_blueprints_json") or [])]
        )
        effective_web_results = (
            web_search_results if web_search_results is not None else (final_state.get("web_search_results") or [])
        )
        provider_used = str(final_state.get("provider_used") or "unknown")
        model_used = str(final_state.get("model_used") or "unknown")
        markdown_report = str(final_state.get("synthesis_markdown") or "")
        grounding_report = final_state.get("grounding_report_json") or {}
        grounding_score = float(final_state.get("grounding_score", grounding_report.get("grounding_score", 0.0)))
        effective_cache_dec = cache_decision or (final_state.get("cache_decision") or {})

        deliverable = {
            "contract_version": "2.0.0-m4",
            "milestone_stage": "M4_AGENT_VERIFIER_GAP_PIPELINE",
            "mode": final_state.get("mode"),
            "intent": final_state.get("intent"),
            "sub_queries": final_state.get("sub_queries") or [],
            "query": final_state.get("query"),
            "repo_url": final_state.get("repo_url"),
            "repo_urls": final_state.get("repo_urls") or [],
            "doc_url": final_state.get("doc_url"),
            "response_language": final_state.get("response_language"),
            "private_cache_bypassed": bool(final_state.get("is_private_repo", False)),
            "retrieval_mode": final_state.get("retrieval_mode", "empty"),
            "repo_blueprint": effective_bps[0].model_dump(mode="json") if effective_bps else None,
            "repo_blueprints": [bp.model_dump(mode="json") for bp in effective_bps],
            "web_sources": effective_web_results,
            "evidence": chunks,
            "uploads": upload_summaries,
            "gap_report": final_state.get("gap_report_json"),
            "software_plan": final_state.get("software_plan_json"),
            "literature_report": final_state.get("literature_report_json"),
            "grounding_report": grounding_report,
            "grounding_score": grounding_score,
            "knowledge_cache": effective_cache_dec,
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

        # Save into Verified-Only Public Knowledge Cache strictly when all gates pass.
        cached_key = await asyncio.to_thread(
            self.knowledge_cache.maybe_store,
            mode=str(final_state.get("mode") or "literature"),
            query=str(final_state.get("query") or ""),
            repo_blueprints=effective_bps,
            doc_hashes=list(final_state.get("source_hashes") or []),
            is_private=bool(final_state.get("is_private_repo", False)),
            degraded=degraded,
            grounding_score=grounding_score,
            deliverable=deliverable,
            markdown_report=markdown_report,
        )
        if cached_key:
            await self._emit(
                run_id=run_id,
                event_type="knowledge_cached",
                node_name="knowledge_cache",
                message=f"Saved verified synthesis to Public Knowledge Cache (score={grounding_score:.2f}).",
                payload={"cache_key": cached_key, "grounding_score": grounding_score},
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
                else f"Run completed cleanly (grounding_score={grounding_score:.2f})."
            ),
            payload={
                "status": final_status,
                "provider_used": provider_used,
                "model_used": model_used,
                "degraded": degraded,
                "grounding_score": grounding_score,
            },
        )
