"""Milestone 5.5 tests: concept normalization, balanced per-doc retrieval, sub-query expansion, and grounded LLM deep_gaps."""

import asyncio
import json
from pathlib import Path

import chromadb
from fastapi.testclient import TestClient

from app.agents.m4_graph import _merge_verified_deep_gaps, _parse_structured_synthesis
from app.analysis import analyze_gaps, canonicalize_concept, format_gap_report_markdown
from app.core.config import Settings
from app.main import create_app
from app.profiler import FileEntry, PythonStaticProfiler
from app.providers.llm_router import LLMRouter
from app.providers.schemas import LLMRequest, ProviderCandidate, ProviderRawResult
from app.retrieval.hybrid_rag import HybridRAG
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore


def test_concept_normalization_matches_aliases_and_avoids_false_repo_gaps() -> None:
    assert canonicalize_concept("auth") == canonicalize_concept("authentication") == "authentication"
    assert canonicalize_concept("embeddings") == canonicalize_concept("embedding")
    assert canonicalize_concept("throttling") == canonicalize_concept("rate-limiter") == "rate-limit"
    assert canonicalize_concept("tests") == canonicalize_concept("pytest") == "testing"
    assert canonicalize_concept("equilibrium") == "equilibrium"
    assert canonicalize_concept("transient") == "transient"

    bp = PythonStaticProfiler().profile_repository(
        repo_url="https://github.com/acme/auth-api",
        owner="acme",
        repo="auth-api",
        default_branch="main",
        commit_sha="c1",
        is_private=False,
        tree_entries=[
            FileEntry(path="app/auth.py", sha="s1", size_bytes=80, language="python"),
            FileEntry(path="app/rate_limiter.py", sha="s2", size_bytes=80, language="python"),
        ],
        file_contents={
            "app/auth.py": "def verify_auth(token):\n    return bool(token)\n",
            "app/rate_limiter.py": "class RateLimiter:\n    pass\n",
        },
    )
    chunks = [
        {
            "filename": "design_spec.pdf",
            "citation": "design_spec.pdf · p.1",
            "content": (
                "Authentication and authentication flows protect endpoints. "
                "Throttling and rate-limiting prevent abuse under load."
            ),
        }
    ]
    report = analyze_gaps(query="authentication and throttling", repo_blueprints=[bp], chunks=chunks)
    auth_rows = [row for row in report.concept_matrix if row.concept == "authentication"]
    assert auth_rows, "Expected canonical 'authentication' row in concept matrix"
    assert auth_rows[0].source_status["acme/auth-api"] == "covered"
    # Should NOT emit a false Paper -> Repo implementation gap for authentication!
    assert not any(
        g.gap_type == "implementation" and "authentication" in g.title.lower()
        for g in report.gaps
    )


def test_balanced_per_doc_retrieval_prevents_paper_starvation(tmp_path: Path) -> None:
    sqlite = SQLiteStore(tmp_path / "bal.db")
    sqlite.init_schema()
    sqlite.create_run(
        run_id="r1",
        mode="literature",
        query="transformers attention scaling",
        repo_url=None,
        doc_url=None,
        is_private_repo=False,
        response_language="English",
    )

    chunks = []
    # Paper A dominates the query terms (8 chunks).
    for i in range(8):
        chunks.append(
            {
                "chunk_id": f"a_{i}",
                "source_id": "src_a",
                "filename": "paper_a_dominant.pdf",
                "page_or_slide": i + 1,
                "chunk_index": i,
                "title": "Dominant",
                "content": f"Transformers attention scaling laws part {i} with multihead attention.",
                "sha256": "sha_a",
            }
        )
    # Paper B uses completely different phrasing (0 literal hits for main query).
    for i in range(3):
        chunks.append(
            {
                "chunk_id": f"b_{i}",
                "source_id": "src_b",
                "filename": "paper_b_quiet.pdf",
                "page_or_slide": i + 1,
                "chunk_index": i,
                "title": "Quiet Paper",
                "content": f"Sparse mixture routing and quantization stability appendix {i}.",
                "sha256": "sha_b",
            }
        )
    sqlite.index_chunks("r1", chunks)

    rag = HybridRAG(
        sqlite=sqlite,
        chroma=ChromaStore(
            client=chromadb.EphemeralClient(chromadb.config.Settings(anonymized_telemetry=False))
        ),
        embedder=None,
    )
    res = asyncio.run(
        rag.retrieve_balanced(
            run_id="r1",
            query="transformers attention scaling",
            queries=["sparse mixture quantization"],
            top_k=6,
            min_per_doc=2,
        )
    )
    filenames = {ch.filename for ch in res.chunks}
    assert "paper_a_dominant.pdf" in filenames
    assert "paper_b_quiet.pdf" in filenames
    assert sum(1 for ch in res.chunks if ch.filename == "paper_b_quiet.pdf") >= 2

    grouped = sqlite.list_chunks_by_run_grouped("r1", per_doc_limit=2, max_docs=10)
    assert len(grouped) == 4
    assert {g["filename"] for g in grouped} == {"paper_a_dominant.pdf", "paper_b_quiet.pdf"}


def test_merge_verified_deep_gaps_filters_ungrounded_and_dedups() -> None:
    bp = PythonStaticProfiler().profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="c1",
        is_private=False,
        tree_entries=[FileEntry(path="app/solver.py", sha="1", size_bytes=40, language="python")],
        file_contents={"app/solver.py": "def solve(): pass\n"},
    )
    base = analyze_gaps(
        query="heat transfer",
        repo_blueprints=[bp],
        chunks=[{"filename": "paper_a.pdf", "citation": "paper_a.pdf · p.1", "content": "Fourier conduction model."}],
    )
    raw = json.dumps(
        {
            "markdown_report": "Grounded analysis citing [paper_a.pdf · p.1] and `app/solver.py`.",
            "literature_report": {"executive_summary": "Summary."},
            "deep_gaps": [
                {
                    "title": "Subtle boundary condition mismatch in solver",
                    "gap_type": "contradiction",
                    "severity": "high",
                    "missing_piece": "Paper assumes Neumann boundary; solver has no boundary argument.",
                    "affected_sources": ["paper_a.pdf", "acme/demo"],
                    "evidence_refs": ["paper_a.pdf · p.1", "app/solver.py", "phantom_paper.pdf · p.9"],
                    "bridge_action": "Add explicit boundary condition parameter to solve().",
                },
                {
                    "title": "Hallucinated ungrounded gap",
                    "gap_type": "coverage",
                    "severity": "high",
                    "missing_piece": "Invented claim with zero real citations.",
                    "evidence_refs": ["fake_ghost.pdf · p.4", "app/does_not_exist.py"],
                },
            ],
        }
    )
    md, _sp, _lr, raw_deep = _parse_structured_synthesis(raw, intent="theoretical")
    assert "Grounded analysis" in md
    merged, added, dropped = _merge_verified_deep_gaps(
        base,
        raw_deep,
        known_doc_names=["paper_a.pdf"],
        repo_blueprints=[bp],
    )
    assert merged is not None
    assert added == 1
    assert dropped == 1
    llm_gaps = [g for g in merged.gaps if g.origin == "llm_verified"]
    assert len(llm_gaps) == 1
    assert llm_gaps[0].title == "Subtle boundary condition mismatch in solver"
    # Ungrounded ref stripped even from the accepted gap!
    assert "phantom_paper.pdf · p.9" not in llm_gaps[0].evidence_refs
    assert "paper_a.pdf · p.1" in llm_gaps[0].evidence_refs
    assert "llm_verified" in format_gap_report_markdown(merged)


def test_e2e_workflow_emits_deep_gaps_merged_and_uses_balanced_retrieval(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    settings = Settings(
        _env_file=None,
        app_env="test",
        data_dir=data_dir,
        sqlite_path=data_dir / "pf.db",
        checkpoint_sqlite_path=data_dir / "cp.db",
        chroma_dir=data_dir / "chroma",
        google_api_key="test-key",
        enable_ollama_fallback=False,
    )

    class _DeepGapBackend:
        async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
            if "Classify the user's request" in request.prompt:
                return ProviderRawResult(
                    text='{"intent": "theoretical", "sub_queries": ["quantization appendix"]}'
                )
            # Verify balanced retrieval brought BOTH uploaded docs into the synthesis prompt!
            assert "paper_one.txt" in request.prompt
            assert "paper_two.txt" in request.prompt
            payload = {
                "markdown_report": "Compared [paper_one.txt] and [paper_two.txt] thoroughly.",
                "literature_report": {"executive_summary": "Balanced comparison complete."},
                "deep_gaps": [
                    {
                        "title": "Latency vs quantization accuracy trade-off unmeasured",
                        "gap_type": "coverage",
                        "severity": "high",
                        "missing_piece": "Neither paper reports p95 latency after quantization.",
                        "affected_sources": ["paper_one.txt", "paper_two.txt"],
                        "evidence_refs": ["paper_one.txt", "paper_two.txt"],
                        "bridge_action": "Benchmark p95 latency before deployment.",
                    },
                    {
                        "title": "Should be dropped because ungrounded",
                        "gap_type": "contradiction",
                        "severity": "high",
                        "missing_piece": "Fake ref.",
                        "evidence_refs": ["nonexistent.pdf · p.2"],
                    },
                ],
            }
            return ProviderRawResult(text=json.dumps(payload))

    app = create_app(
        settings=settings,
        chroma_store=ChromaStore(
            client=chromadb.EphemeralClient(chromadb.config.Settings(anonymized_telemetry=False))
        ),
        llm_router=LLMRouter(settings, backend=_DeepGapBackend(), retry_base_delay_seconds=0.0),
    )
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/runs/upload",
            data={"query": "transformer attention scaling", "mode": "literature"},
            files=[
                ("files", ("paper_one.txt", b"Transformer attention scaling laws dominate compute budgets.", "text/plain")),
                ("files", ("paper_two.txt", b"Quantization appendix discusses INT4 weight compression stability.", "text/plain")),
            ],
        )
        assert resp.status_code == 202
        run_id = resp.json()["run_id"]
        with client.stream("GET", f"/api/v1/runs/{run_id}/events") as stream_resp:
            events = [
                line.removeprefix("event: ").strip()
                for line in stream_resp.iter_lines()
                if line.startswith("event: ")
            ]
        assert "deep_gaps_merged" in events
        assert events[-1] == "run_completed"

        detail = client.get(f"/api/v1/runs/{run_id}").json()
        gaps = detail["artifact"]["deliverable"]["gap_report"]["gaps"]
        llm_gaps = [g for g in gaps if g["origin"] == "llm_verified"]
        assert len(llm_gaps) == 1
        assert llm_gaps[0]["title"] == "Latency vs quantization accuracy trade-off unmeasured"
        assert not any("Should be dropped" in g["title"] for g in gaps)
