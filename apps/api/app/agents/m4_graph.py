"""Milestone 4 Bounded Checkpointed LangGraph workflow.

Stages (strictly max 2 LLM calls + max 2 TinySearch bridge lookups — no runaway loops):
1. retrieve_and_align  -> Hybrid RAG (RRF k=60) + O(N) GapEngine matrix (0 LLM tokens)
2. plan_and_classify   -> Fast LLM intent & sub-query router (or heuristic on 429)
3. synthesize_report   -> Grounded synthesis (supports HIT_REFINE + RepoDelta or 0-Token Workbench)
4. verify_and_bridge   -> Deterministic Grounding Verifier + bounded TinySearch bridge links
"""

from collections.abc import Awaitable, Callable
import json
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.agents.checkpoint import CheckpointManager
from app.analysis.gap_engine import analyze_gaps, format_gap_report_markdown
from app.profiler.schemas import RepoBlueprint
from app.providers.llm_router import LLMRouter
from app.providers.schemas import AllProvidersExhaustedError, LLMRequest
from app.retrieval.hybrid_rag import HybridRAG
from app.retrieval.tinyfish import TinySearchClient
from app.schemas.deliverables import (
    BridgeLink,
    GapItem,
    GapReport,
    GroundingReport,
    LiteratureReport,
    SoftwarePlan,
)
from app.verifiers.grounding import verify_grounding

EventEmitter = Callable[[str, str, str | None, dict[str, Any] | None], Awaitable[None]]


class M4AgentState(TypedDict, total=False):
    """Serializable LangGraph state persisted by AsyncSqliteSaver.

    SECURITY INVARIANT: Never store API keys, GitHub PATs, or RequestSecrets here.
    """

    run_id: str
    mode: str
    query: str
    repo_url: str | None
    repo_urls: list[str]
    doc_url: str | None
    is_private_repo: bool
    response_language: str
    source_hashes: list[str]
    known_doc_names: list[str]
    known_urls: list[str]
    repo_blueprints_json: list[dict[str, Any]]
    repo_blueprint_summary: str
    web_search_results: list[dict[str, Any]]
    cache_decision: dict[str, Any]
    cached_draft_markdown: str
    repo_deltas_summary: str
    retrieval_mode: str
    retrieved_chunks: list[dict[str, Any]]
    gap_report_json: dict[str, Any]
    intent: str
    sub_queries: list[str]
    software_plan_json: dict[str, Any] | None
    literature_report_json: dict[str, Any] | None
    synthesis_markdown: str
    grounding_report_json: dict[str, Any]
    grounding_score: float
    provider_used: str
    model_used: str
    fallback_used: bool
    degraded: bool
    provider_attempts: list[dict[str, Any]]


def _heuristic_intent(mode: str, query: str, repo_urls: list[str]) -> tuple[str, list[str]]:
    lowered = query.lower()
    if mode == "codebase" or repo_urls or any(
        kw in lowered for kw in ("repo", "implement", "refactor", "endpoint", "bug", "codebase", "api")
    ):
        return "software", [query]
    return "theoretical", [query]


def _format_evidence_context(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return "No local uploaded or fetched document chunks were provided for this run."
    blocks: list[str] = []
    for idx, ch in enumerate(chunks, start=1):
        citation = ch.get("citation") or ch.get("filename") or f"Source {idx}"
        blocks.append(f"[{idx}] ({citation}) — {ch.get('title', '')}\n{ch.get('content', '')}")
    return "\n\n---\n\n".join(blocks)


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def _parse_structured_synthesis(
    raw_text: str,
    *,
    intent: str,
) -> tuple[str, SoftwarePlan | None, LiteratureReport | None]:
    """Extract optional structured Pydantic contract alongside clean Markdown."""
    cleaned = _strip_json_fences(raw_text)
    if not cleaned.startswith("{"):
        return raw_text.strip(), None, None
    try:
        data = json.loads(cleaned)
    except Exception:
        return raw_text.strip(), None, None

    if not isinstance(data, dict):
        return raw_text.strip(), None, None

    markdown = str(data.get("markdown_report") or "").strip()
    software_plan: SoftwarePlan | None = None
    literature_report: LiteratureReport | None = None

    if isinstance(data.get("software_plan"), dict):
        try:
            software_plan = SoftwarePlan.model_validate(data["software_plan"])
        except Exception:
            software_plan = None
    if isinstance(data.get("literature_report"), dict):
        try:
            literature_report = LiteratureReport.model_validate(data["literature_report"])
        except Exception:
            literature_report = None

    if not markdown:
        if software_plan is not None:
            lines = ["## Implementation Plan", "", software_plan.summary]
            if software_plan.target_changes:
                lines.extend(["", "### Target Changes"])
                for ch in software_plan.target_changes:
                    syms = f" ({', '.join(ch.symbols)})" if ch.symbols else ""
                    lines.append(f"- `{ch.file_path}`{syms}: {ch.change_summary}")
            if software_plan.test_specs:
                lines.extend(["", "### Test Specifications", *(f"- {t}" for t in software_plan.test_specs)])
            if software_plan.risks:
                lines.extend(["", "### Risks", *(f"- {r}" for r in software_plan.risks)])
            markdown = "\n".join(lines)
        elif literature_report is not None:
            lines = ["## Literature Synthesis", "", literature_report.executive_summary]
            if literature_report.key_findings:
                lines.extend(["", "### Key Findings", *(f"- {f}" for f in literature_report.key_findings)])
            if literature_report.open_questions:
                lines.extend(["", "### Open Questions", *(f"- {q}" for q in literature_report.open_questions)])
            markdown = "\n".join(lines)
        else:
            markdown = raw_text.strip()

    return markdown, software_plan, literature_report


def _build_zero_token_workbench(
    state: M4AgentState,
    attempts: list[dict[str, Any]],
    gap_report: GapReport | None,
) -> str:
    """Produce a high-utility deterministic Evidence Workbench when all LLM tiers fail."""
    query = state.get("query", "")
    chunks = state.get("retrieved_chunks") or []
    retrieval_mode = state.get("retrieval_mode", "empty")
    repo_urls = state.get("repo_urls") or ([state["repo_url"]] if state.get("repo_url") else [])
    doc_url = state.get("doc_url")

    lines = [
        "# PathFinder 2.0 — Zero-Token Offline Evidence Workbench",
        "",
        "> **Quota-Resilient Degraded Mode:** All configured cloud/local LLM providers were unavailable "
        "or rate-limited, so PathFinder preserved your indexed evidence, repo blueprints, and gap matrix "
        "deterministically with **0 generative tokens**.",
        "",
        f"- **Query:** {query}",
        f"- **Mode / Intent:** `{state.get('mode', 'literature')}` / `{state.get('intent', 'theoretical')}`",
        f"- **Retrieval Mode:** `{retrieval_mode}` ({len(chunks)} ranked passages)",
    ]
    for rurl in repo_urls:
        lines.append(f"- **Repository URL:** `{rurl}`")
    if doc_url:
        lines.append(f"- **Reference URL:** `{doc_url}`")

    blueprint_summary = (state.get("repo_blueprint_summary") or "").strip()
    if blueprint_summary:
        lines.extend(["", "## Deterministic Repository Blueprint (0 Tokens)", "", blueprint_summary])

    if gap_report is not None and gap_report.compared_sources:
        lines.extend(["", format_gap_report_markdown(gap_report)])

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


class M4Workflow:
    """Bounded Milestone 4 LangGraph workflow with Gap Engine, Grounding Verifier, and TinySearch bridges."""

    MAX_BRIDGE_SEARCHES = 2

    def __init__(
        self,
        *,
        llm_router: LLMRouter,
        hybrid_rag: HybridRAG,
        checkpoint_manager: CheckpointManager,
        tinysearch_client: TinySearchClient | None = None,
    ) -> None:
        self.llm_router = llm_router
        self.hybrid_rag = hybrid_rag
        self.checkpoint_manager = checkpoint_manager
        self.tinysearch_client = tinysearch_client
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
        graph = StateGraph(M4AgentState)

        async def retrieve_and_align(state: M4AgentState) -> dict[str, Any]:
            run_id = state["run_id"]
            source_hashes = state.get("source_hashes") or []
            result = await self.hybrid_rag.retrieve(
                run_id=run_id,
                query=state["query"],
                source_hashes=source_hashes,
                top_k=8,
            )
            serialized_chunks = [ch.to_dict() for ch in result.chunks]
            await self._emit(
                run_id,
                "rag_retrieved",
                f"Retrieved {len(serialized_chunks)} evidence passages via {result.retrieval_mode}.",
                node_name="retrieve_and_align",
                payload={
                    "retrieval_mode": result.retrieval_mode,
                    "fts_hits": result.fts_hits,
                    "vector_hits": result.vector_hits,
                    "chunks_returned": len(serialized_chunks),
                },
            )

            blueprints = [
                RepoBlueprint.model_validate(bp) for bp in (state.get("repo_blueprints_json") or [])
            ]
            gap_report = analyze_gaps(
                query=state["query"],
                repo_blueprints=blueprints,
                chunks=serialized_chunks,
            )
            if gap_report.compared_sources:
                await self._emit(
                    run_id,
                    "gap_matrix_built",
                    gap_report.summary,
                    node_name="retrieve_and_align",
                    payload={
                        "compared_sources": gap_report.compared_sources,
                        "matrix_rows": len(gap_report.concept_matrix),
                        "gaps_found": len(gap_report.gaps),
                        "bridge_steps": len(gap_report.bridge_path),
                    },
                )

            return {
                "retrieval_mode": result.retrieval_mode,
                "retrieved_chunks": serialized_chunks,
                "gap_report_json": gap_report.model_dump(mode="json"),
            }

        async def plan_and_classify(state: M4AgentState) -> dict[str, Any]:
            run_id = state["run_id"]
            repo_urls = state.get("repo_urls") or ([state["repo_url"]] if state.get("repo_url") else [])
            fallback_intent, fallback_queries = _heuristic_intent(
                state.get("mode", "literature"),
                state["query"],
                repo_urls,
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
                f"Repo URLs: {', '.join(repo_urls) if repo_urls else 'none'}\n"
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
                    data = json.loads(_strip_json_fences(resp.text))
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

        async def synthesize_report(state: M4AgentState) -> dict[str, Any]:
            run_id = state["run_id"]
            attempts = list(state.get("provider_attempts") or [])
            gap_report = (
                GapReport.model_validate(state["gap_report_json"])
                if state.get("gap_report_json")
                else None
            )

            if state.get("degraded"):
                workbench_md = _build_zero_token_workbench(state, attempts, gap_report)
                return {
                    "synthesis_markdown": workbench_md,
                    "software_plan_json": None,
                    "literature_report_json": None,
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
                    node_name="synthesize_report",
                    payload=dict(info),
                )

            evidence_block = _format_evidence_context(state.get("retrieved_chunks") or [])
            blueprint_summary = (state.get("repo_blueprint_summary") or "").strip()
            gap_md = format_gap_report_markdown(gap_report) if gap_report else ""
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

            refine_section = ""
            cache_dec = state.get("cache_decision") or {}
            if cache_dec.get("status") == "HIT_REFINE" and state.get("cached_draft_markdown"):
                deltas_txt = (state.get("repo_deltas_summary") or "No repo file changes detected.").strip()
                refine_section = (
                    "\n\n### Prior Verified Draft to Refine (Do NOT blindly copy — verify against fresh evidence below!)\n"
                    f"Delta since cached run: {deltas_txt}\n\n"
                    f"{str(state['cached_draft_markdown'])[:3000]}\n"
                )

            language = state.get("response_language", "English")
            intent = state.get("intent", "theoretical")
            repo_urls = state.get("repo_urls") or ([state["repo_url"]] if state.get("repo_url") else [])

            schema_hint = (
                'Return strictly valid JSON with keys: '
                '{"markdown_report": "<detailed grounded markdown>", '
                '"software_plan": {"summary": "...", "target_changes": [{"file_path": "...", "symbols": ["..."], "change_summary": "...", "risk": "..."}], "diff_blueprint": ["..."], "test_specs": ["..."], "risks": ["..."], "blast_radius_files": ["..."]}}'
                if intent == "software"
                else 'Return strictly valid JSON with keys: '
                '{"markdown_report": "<detailed grounded markdown>", '
                '"literature_report": {"executive_summary": "...", "key_findings": ["..."], "comparison_table": [{"source": "...", "method_or_focus": "...", "key_assumptions": "...", "strengths_or_metrics": "...", "limitations": "..."}], "open_questions": ["..."], "cited_urls": ["..."]}}'
            )

            prompt = (
                f"Respond in {language}.\n"
                f"User Objective: {state['query']}\n"
                f"Classified Intent: {intent}\n"
                f"Repository URLs: {', '.join(repo_urls) if repo_urls else 'None'}\n"
                f"Reference Doc URL: {state.get('doc_url') or 'None'}\n\n"
                "Ground every factual claim strictly in the deterministic repository blueprint(s), "
                "gap matrix, discovered URLs, and retrieved evidence below. Cite documents inline using "
                "exact bracket labels (e.g. `[paper.pdf · p.2]`), cite only file paths and symbols present "
                "in the Repository Blueprint(s), and cite only URLs listed below. "
                "If evidence is missing, explicitly state what is missing instead of guessing.\n\n"
                f"{schema_hint}\n\n"
                f"Repository Blueprint(s):\n{blueprint_summary or 'No GitHub repository profiled for this run.'}\n\n"
                f"Deterministic Gap Analysis:\n{gap_md or 'Not enough sources for cross-source gap comparison.'}\n\n"
                f"Discovered Papers / Web Sources (TinySearch):\n{web_block}\n\n"
                f"Retrieved Evidence:\n{evidence_block}"
                f"{refine_section}"
            )

            try:
                resp = await self.llm_router.generate(
                    LLMRequest(
                        prompt=prompt,
                        system_prompt=(
                            "You are PATHFINDER 2.0, an anti-hallucination research and engineering architect. "
                            "Never invent citations, metrics, URLs, symbols, or file paths."
                        ),
                        profile="reasoning",
                        temperature=0.2,
                        max_output_tokens=2048,
                        json_mode=True,
                    ),
                    on_fallback=on_fallback,
                )
                attempts.extend([a.to_dict() for a in resp.attempts])
                markdown, software_plan, literature_report = _parse_structured_synthesis(
                    resp.text, intent=intent
                )
                await self._emit(
                    run_id,
                    "llm_completed",
                    f"Synthesized grounded deliverable via {resp.provider}:{resp.model}.",
                    node_name="synthesize_report",
                    payload={
                        "provider": resp.provider,
                        "model": resp.model,
                        "fallback_used": bool(state.get("fallback_used") or resp.fallback_used),
                        "input_tokens": resp.input_tokens,
                        "output_tokens": resp.output_tokens,
                        "latency_ms": resp.latency_ms,
                        "refined_from_cache": cache_dec.get("status") == "HIT_REFINE",
                    },
                )
                return {
                    "synthesis_markdown": markdown,
                    "software_plan_json": software_plan.model_dump(mode="json") if software_plan else None,
                    "literature_report_json": literature_report.model_dump(mode="json") if literature_report else None,
                    "provider_used": resp.provider,
                    "model_used": resp.model,
                    "fallback_used": bool(state.get("fallback_used") or resp.fallback_used),
                    "degraded": False,
                    "provider_attempts": attempts,
                }
            except AllProvidersExhaustedError as exc:
                attempts.extend([a.to_dict() for a in exc.attempts])
                workbench_md = _build_zero_token_workbench(state, attempts, gap_report)
                await self._emit(
                    run_id,
                    "provider_fallback",
                    "All LLM tiers exhausted during synthesis; delivering 0-Token Evidence Workbench.",
                    node_name="synthesize_report",
                    payload={"attempts_count": len(exc.attempts)},
                )
                return {
                    "synthesis_markdown": workbench_md,
                    "software_plan_json": None,
                    "literature_report_json": None,
                    "provider_used": "zero-token-fallback",
                    "model_used": "deterministic",
                    "fallback_used": True,
                    "degraded": True,
                    "provider_attempts": attempts,
                }

        async def verify_and_bridge(state: M4AgentState) -> dict[str, Any]:
            run_id = state["run_id"]
            blueprints = [
                RepoBlueprint.model_validate(bp) for bp in (state.get("repo_blueprints_json") or [])
            ]
            software_plan = (
                SoftwarePlan.model_validate(state["software_plan_json"])
                if state.get("software_plan_json")
                else None
            )
            literature_report = (
                LiteratureReport.model_validate(state["literature_report_json"])
                if state.get("literature_report_json")
                else None
            )
            gap_report = (
                GapReport.model_validate(state["gap_report_json"])
                if state.get("gap_report_json")
                else None
            )
            known_urls = list(state.get("known_urls") or [])
            known_doc_names = list(state.get("known_doc_names") or [])
            markdown = str(state.get("synthesis_markdown") or "")

            # Bounded TinySearch bridge discovery for top 1-2 highest-severity gaps.
            bridge_links_added = 0
            if (
                self.tinysearch_client is not None
                and gap_report is not None
                and gap_report.gaps
            ):
                updated_gaps: list[GapItem] = []
                searches_done = 0
                for gap in gap_report.gaps:
                    if searches_done < self.MAX_BRIDGE_SEARCHES and gap.search_query:
                        searches_done += 1
                        s_resp = await self.tinysearch_client.search(
                            gap.search_query,
                            category="research_paper" if gap.gap_type != "implementation" else "web",
                            max_results=2,
                        )
                        links: list[BridgeLink] = []
                        for item in s_resp.results[:2]:
                            links.append(
                                BridgeLink(
                                    title=item.title,
                                    url=item.url,
                                    snippet=item.snippet[:240],
                                    gap_title=gap.title,
                                )
                            )
                            if item.url not in known_urls:
                                known_urls.append(item.url)
                        bridge_links_added += len(links)
                        updated_gaps.append(gap.model_copy(update={"bridge_links": links}))
                    else:
                        updated_gaps.append(gap)
                gap_report = gap_report.model_copy(update={"gaps": updated_gaps})
                if bridge_links_added > 0:
                    await self._emit(
                        run_id,
                        "bridge_links_found",
                        f"Attached {bridge_links_added} verified TinySearch bridge link(s) for top gaps.",
                        node_name="verify_and_bridge",
                        payload={"bridge_links_count": bridge_links_added, "searches_used": searches_done},
                    )

            grounding = verify_grounding(
                markdown_report=markdown,
                repo_blueprints=blueprints,
                known_doc_names=known_doc_names,
                known_urls=known_urls,
                software_plan=software_plan,
                literature_report=literature_report,
                gap_report=gap_report,
                degraded=bool(state.get("degraded", False)),
            )
            await self._emit(
                run_id,
                "grounding_verified",
                f"Grounding audit score: {grounding.grounding_score:.2f} "
                f"({grounding.verified_claims}/{grounding.total_claims} claims verified).",
                node_name="verify_and_bridge",
                payload={
                    "grounding_score": grounding.grounding_score,
                    "verified_claims": grounding.verified_claims,
                    "total_claims": grounding.total_claims,
                    "unverified_paths": len(grounding.unverified_paths),
                    "unverified_symbols": len(grounding.unverified_symbols),
                    "unverified_urls": len(grounding.unverified_urls),
                    "passed_cache_gate": grounding.passed_cache_gate,
                },
            )

            return {
                "known_urls": known_urls,
                "gap_report_json": gap_report.model_dump(mode="json") if gap_report else None,
                "grounding_report_json": grounding.model_dump(mode="json"),
                "grounding_score": grounding.grounding_score,
            }

        graph.add_node("retrieve_and_align", retrieve_and_align)
        graph.add_node("plan_and_classify", plan_and_classify)
        graph.add_node("synthesize_report", synthesize_report)
        graph.add_node("verify_and_bridge", verify_and_bridge)

        graph.set_entry_point("retrieve_and_align")
        graph.add_edge("retrieve_and_align", "plan_and_classify")
        graph.add_edge("plan_and_classify", "synthesize_report")
        graph.add_edge("synthesize_report", "verify_and_bridge")
        graph.add_edge("verify_and_bridge", END)

        self._graph = graph.compile(checkpointer=saver)
        return self._graph

    async def execute(
        self,
        *,
        initial_state: M4AgentState,
        emitter: EventEmitter | None = None,
    ) -> M4AgentState:
        run_id = initial_state["run_id"]
        compiled = await self._build_graph()
        if emitter is not None:
            self._emitters[run_id] = emitter
        try:
            config = {"configurable": {"thread_id": run_id}}
            return await compiled.ainvoke(initial_state, config=config)
        finally:
            self._emitters.pop(run_id, None)

    async def resume_synthesis(
        self,
        *,
        run_id: str,
        emitter: EventEmitter | None = None,
    ) -> M4AgentState:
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
            return await compiled.ainvoke(None, config=config)
        finally:
            self._emitters.pop(run_id, None)
