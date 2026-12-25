"""Milestone 2 Checkpointed LangGraph workflow: Hybrid RAG + Layered LLM Router + 0-Token Fallback."""

from collections.abc import Awaitable, Callable
import json
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.agents.checkpoint import CheckpointManager
from app.providers.llm_router import LLMRouter
from app.providers.schemas import AllProvidersExhaustedError, LLMRequest
from app.retrieval.hybrid_rag import HybridRAG

EventEmitter = Callable[[str, str, str | None, dict[str, Any] | None], Awaitable[None]]


class M2AgentState(TypedDict, total=False):
    """Serializable LangGraph state persisted by SqliteSaver.

    SECURITY INVARIANT: Never store API keys, GitHub PATs, or RequestSecrets here.
    """

    run_id: str
    mode: str
    query: str
    repo_url: str | None
    doc_url: str | None
    is_private_repo: bool
    response_language: str
    source_hashes: list[str]
    repo_blueprint_summary: str
    web_search_results: list[dict[str, Any]]
    retrieval_mode: str
    retrieved_chunks: list[dict[str, Any]]
    intent: str
    sub_queries: list[str]
    synthesis_markdown: str
    provider_used: str
    model_used: str
    fallback_used: bool
    degraded: bool
    provider_attempts: list[dict[str, Any]]


def _heuristic_intent(mode: str, query: str, repo_url: str | None) -> tuple[str, list[str]]:
    lowered = query.lower()
    if mode == "codebase" or repo_url or any(
        kw in lowered for kw in ("repo", "implement", "refactor", "endpoint", "bug", "codebase", "api")
    ):
        intent = "software"
    else:
        intent = "theoretical"
    return intent, [query]


def _format_evidence_context(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return "No local uploaded document chunks were provided for this run."
    blocks: list[str] = []
    for idx, ch in enumerate(chunks, start=1):
        citation = ch.get("citation") or ch.get("filename") or f"Source {idx}"
        blocks.append(f"[{idx}] ({citation}) — {ch.get('title', '')}\n{ch.get('content', '')}")
    return "\n\n---\n\n".join(blocks)


def _build_zero_token_workbench(state: M2AgentState, attempts: list[dict[str, Any]]) -> str:
    """Produce a helpful deterministic Evidence Workbench report when all LLM providers fail."""
    query = state.get("query", "")
    chunks = state.get("retrieved_chunks") or []
    retrieval_mode = state.get("retrieval_mode", "empty")
    repo_url = state.get("repo_url")
    doc_url = state.get("doc_url")

    lines = [
        "# PathFinder 2.0 — Zero-Token Offline Evidence Workbench",
        "",
        "> **Quota-Resilient Degraded Mode:** All configured cloud/local LLM providers were unavailable or rate-limited, "
        "so PathFinder preserved your indexed evidence deterministically with **0 generative tokens**.",
        "",
        f"- **Query:** {query}",
        f"- **Mode / Intent:** `{state.get('mode', 'literature')}` / `{state.get('intent', 'theoretical')}`",
        f"- **Retrieval Mode:** `{retrieval_mode}` ({len(chunks)} ranked passages)",
    ]
    if repo_url:
        lines.append(f"- **Repository URL:** `{repo_url}`")
    if doc_url:
        lines.append(f"- **Reference URL:** `{doc_url}`")

    blueprint_summary = (state.get("repo_blueprint_summary") or "").strip()
    if blueprint_summary:
        lines.extend(["", "## Deterministic Repository Blueprint (0 Tokens)", "", blueprint_summary])

    web_results = state.get("web_search_results") or []
    if web_results:
        lines.extend(["", "## Discovered Papers & Web Sources (TinySearch)", ""])
        for idx, item in enumerate(web_results, start=1):
            title = item.get("title") or item.get("url") or f"Result {idx}"
            url = item.get("url") or ""
            snippet = (item.get("snippet") or "").strip()
            lines.append(f"{idx}. **[{title}]({url})**" + (f" — {snippet[:260]}" if snippet else ""))

    lines.extend(["", "## Top Retrieved Evidence Passages", ""])
    if chunks:
        for idx, ch in enumerate(chunks, start=1):
            citation = ch.get("citation") or ch.get("filename") or f"Source {idx}"
            rrf = ch.get("rrf_score", 0.0)
            lines.append(f"### {idx}. `{citation}` (RRF score: `{rrf}`)")
            lines.append(ch.get("content", "").strip())
            lines.append("")
    else:
        lines.append("_No uploaded document chunks were indexed for this run._")
        lines.append("")

    if attempts:
        lines.extend(["## Provider Failover Audit", ""])
        for att in attempts:
            lines.append(
                f"- **{att.get('tier')}** (`{att.get('model')}`): "
                f"`{att.get('error_type') or att.get('status_code') or 'failed'}`"
            )
    return "\n".join(lines).strip()


class M2Workflow:
    """Builds and runs the checkpointed Milestone 2 LangGraph workflow."""

    def __init__(
        self,
        *,
        llm_router: LLMRouter,
        hybrid_rag: HybridRAG,
        checkpoint_manager: CheckpointManager,
    ) -> None:
        self.llm_router = llm_router
        self.hybrid_rag = hybrid_rag
        self.checkpoint_manager = checkpoint_manager
        self._emitters: dict[str, EventEmitter] = {}
        self._graph: Any | None = None

    async def _emit(
        self,
        run_id: str,
        event_type: str,
        message: str,
        *,
        node_name: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        emitter = self._emitters.get(run_id)
        if emitter is not None:
            await emitter(event_type, message, node_name, payload)

    async def _build_graph(self) -> Any:
        if self._graph is not None:
            return self._graph

        saver = await self.checkpoint_manager.start()
        graph = StateGraph(M2AgentState)

        async def retrieve_evidence(state: M2AgentState) -> dict[str, Any]:
            run_id = state["run_id"]
            source_hashes = state.get("source_hashes") or []
            result = await self.hybrid_rag.retrieve(
                run_id=run_id,
                query=state["query"],
                source_hashes=source_hashes,
                top_k=6,
            )
            serialized = [ch.to_dict() for ch in result.chunks]
            await self._emit(
                run_id,
                "rag_retrieved",
                f"Retrieved {len(serialized)} evidence passages via {result.retrieval_mode}.",
                node_name="retrieve_evidence",
                payload={
                    "retrieval_mode": result.retrieval_mode,
                    "fts_hits": result.fts_hits,
                    "vector_hits": result.vector_hits,
                    "chunks_returned": len(serialized),
                },
            )
            return {
                "retrieval_mode": result.retrieval_mode,
                "retrieved_chunks": serialized,
            }

        async def plan_and_classify(state: M2AgentState) -> dict[str, Any]:
            run_id = state["run_id"]
            fallback_intent, fallback_queries = _heuristic_intent(
                state.get("mode", "literature"),
                state["query"],
                state.get("repo_url"),
            )

            async def on_fallback(info: dict[str, object]) -> None:
                await self._emit(
                    run_id,
                    "provider_fallback",
                    f"Provider {info['from_tier']} failed ({info['reason']}); failing over to {info['to_tier']}.",
                    node_name="plan_and_classify",
                    payload=dict(info),
                )

            prompt = (
                "Classify the user's request as 'software' (engineering/codebase implementation) or "
                "'theoretical' (research/literature synthesis) and generate up to 3 concise search queries.\n"
                'Return strictly valid JSON: {"intent": "software"|"theoretical", "sub_queries": ["..."]}\n\n'
                f"Mode: {state.get('mode', 'literature')}\n"
                f"Repo URL: {state.get('repo_url') or 'none'}\n"
                f"Query: {state['query']}"
            )
            attempts = list(state.get("provider_attempts") or [])
            try:
                resp = await self.llm_router.generate(
                    LLMRequest(
                        prompt=prompt,
                        system_prompt="You are a precise technical query router. Output strict JSON only.",
                        profile="fast",
                        temperature=0.0,
                        max_output_tokens=256,
                        json_mode=True,
                    ),
                    on_fallback=on_fallback,
                )
                attempts.extend([a.to_dict() for a in resp.attempts])
                parsed_intent = fallback_intent
                parsed_queries = fallback_queries
                try:
                    raw_text = resp.text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                    data = json.loads(raw_text)
                    if data.get("intent") in {"software", "theoretical"}:
                        parsed_intent = str(data["intent"])
                    if isinstance(data.get("sub_queries"), list) and data["sub_queries"]:
                        parsed_queries = [str(q) for q in data["sub_queries"][:3] if str(q).strip()]
                except Exception:
                    pass

                await self._emit(
                    run_id,
                    "stage_completed",
                    f"Classified intent as '{parsed_intent}' using {resp.provider}:{resp.model}.",
                    node_name="plan_and_classify",
                    payload={
                        "intent": parsed_intent,
                        "sub_queries": parsed_queries,
                        "provider": resp.provider,
                        "model": resp.model,
                    },
                )
                return {
                    "intent": parsed_intent,
                    "sub_queries": parsed_queries,
                    "provider_used": resp.provider,
                    "model_used": resp.model,
                    "fallback_used": resp.fallback_used,
                    "degraded": False,
                    "provider_attempts": attempts,
                }
            except AllProvidersExhaustedError as exc:
                attempts.extend([a.to_dict() for a in exc.attempts])
                await self._emit(
                    run_id,
                    "provider_fallback",
                    "All LLM tiers unavailable during planning; switching to 0-Token Evidence Workbench.",
                    node_name="plan_and_classify",
                    payload={"attempts_count": len(exc.attempts)},
                )
                return {
                    "intent": fallback_intent,
                    "sub_queries": fallback_queries,
                    "provider_used": "zero-token-fallback",
                    "model_used": "deterministic",
                    "fallback_used": True,
                    "degraded": True,
                    "provider_attempts": attempts,
                }

        async def synthesize_deliverable(state: M2AgentState) -> dict[str, Any]:
            run_id = state["run_id"]
            attempts = list(state.get("provider_attempts") or [])

            if state.get("degraded"):
                workbench_md = _build_zero_token_workbench(state, attempts)
                return {
                    "synthesis_markdown": workbench_md,
                    "provider_used": "zero-token-fallback",
                    "model_used": "deterministic",
                    "fallback_used": True,
                    "degraded": True,
                    "provider_attempts": attempts,
                }

            async def on_fallback(info: dict[str, object]) -> None:
                await self._emit(
                    run_id,
                    "provider_fallback",
                    f"Synthesis failover: {info['from_tier']} -> {info['to_tier']} ({info['reason']}).",
                    node_name="synthesize_deliverable",
                    payload=dict(info),
                )

            evidence_block = _format_evidence_context(state.get("retrieved_chunks") or [])
            blueprint_summary = (state.get("repo_blueprint_summary") or "").strip()
            web_results = state.get("web_search_results") or []
            web_block = (
                "\n".join(
                    f"- [{item.get('title', item.get('url', 'Source'))}]({item.get('url', '')}): "
                    f"{(item.get('snippet') or '')[:300]}"
                    for item in web_results[:8]
                )
                if web_results
                else "No external web/paper search results were retrieved."
            )
            language = state.get("response_language", "English")
            intent = state.get("intent", "theoretical")

            prompt = (
                f"Respond in {language}.\n"
                f"User Objective: {state['query']}\n"
                f"Classified Intent: {intent}\n"
                f"Repository URL: {state.get('repo_url') or 'None'}\n"
                f"Reference Doc URL: {state.get('doc_url') or 'None'}\n\n"
                "Ground every factual claim strictly in the deterministic repository blueprint, "
                "discovered URLs, and retrieved evidence below. Cite documents inline using their "
                "exact bracket label (for example `[paper.pdf · p.2]`), cite only file paths and "
                "symbols present in the Repository Blueprint, and cite only URLs listed below. "
                "If evidence is missing, state explicitly what is missing instead of guessing.\n\n"
                f"Repository Blueprint:\n{blueprint_summary or 'No GitHub repository profiled for this run.'}\n\n"
                f"Discovered Papers / Web Sources (TinySearch):\n{web_block}\n\n"
                f"Retrieved Evidence:\n{evidence_block}"
            )

            try:
                resp = await self.llm_router.generate(
                    LLMRequest(
                        prompt=prompt,
                        system_prompt=(
                            "You are PATHFINDER 2.0, an evidence-first research and engineering architect. "
                            "Never invent citations, metrics, or file paths."
                        ),
                        profile="reasoning",
                        temperature=0.2,
                        max_output_tokens=2048,
                    ),
                    on_fallback=on_fallback,
                )
                attempts.extend([a.to_dict() for a in resp.attempts])
                await self._emit(
                    run_id,
                    "llm_completed",
                    f"Synthesized grounded deliverable via {resp.provider}:{resp.model}.",
                    node_name="synthesize_deliverable",
                    payload={
                        "provider": resp.provider,
                        "model": resp.model,
                        "fallback_used": bool(state.get("fallback_used") or resp.fallback_used),
                        "input_tokens": resp.input_tokens,
                        "output_tokens": resp.output_tokens,
                        "latency_ms": resp.latency_ms,
                    },
                )
                return {
                    "synthesis_markdown": resp.text,
                    "provider_used": resp.provider,
                    "model_used": resp.model,
                    "fallback_used": bool(state.get("fallback_used") or resp.fallback_used),
                    "degraded": False,
                    "provider_attempts": attempts,
                }
            except AllProvidersExhaustedError as exc:
                attempts.extend([a.to_dict() for a in exc.attempts])
                workbench_md = _build_zero_token_workbench(state, attempts)
                await self._emit(
                    run_id,
                    "provider_fallback",
                    "All LLM tiers exhausted during synthesis; delivering 0-Token Evidence Workbench.",
                    node_name="synthesize_deliverable",
                    payload={"attempts_count": len(exc.attempts)},
                )
                return {
                    "synthesis_markdown": workbench_md,
                    "provider_used": "zero-token-fallback",
                    "model_used": "deterministic",
                    "fallback_used": True,
                    "degraded": True,
                    "provider_attempts": attempts,
                }

        graph.add_node("retrieve_evidence", retrieve_evidence)
        graph.add_node("plan_and_classify", plan_and_classify)
        graph.add_node("synthesize_deliverable", synthesize_deliverable)
        graph.set_entry_point("retrieve_evidence")
        graph.add_edge("retrieve_evidence", "plan_and_classify")
        graph.add_edge("plan_and_classify", "synthesize_deliverable")
        graph.add_edge("synthesize_deliverable", END)

        self._graph = graph.compile(checkpointer=saver)
        return self._graph

    async def execute(
        self,
        *,
        initial_state: M2AgentState,
        emitter: EventEmitter | None = None,
    ) -> M2AgentState:
        """Run the checkpointed LangGraph workflow for ``initial_state['run_id']``."""
        run_id = initial_state["run_id"]
        compiled = await self._build_graph()
        if emitter is not None:
            self._emitters[run_id] = emitter
        try:
            config = {"configurable": {"thread_id": run_id}}
            final_state = await compiled.ainvoke(initial_state, config=config)
            return final_state
        finally:
            self._emitters.pop(run_id, None)

    async def resume_synthesis(
        self,
        *,
        run_id: str,
        emitter: EventEmitter | None = None,
    ) -> M2AgentState:
        """Resume a checkpointed run directly at synthesis without re-indexing or re-planning."""
        compiled = await self._build_graph()
        if emitter is not None:
            self._emitters[run_id] = emitter
        try:
            config = {"configurable": {"thread_id": run_id}}
            await compiled.aupdate_state(
                config,
                {"degraded": False},
                as_node="plan_and_classify",
            )
            final_state = await compiled.ainvoke(None, config=config)
            return final_state
        finally:
            self._emitters.pop(run_id, None)
