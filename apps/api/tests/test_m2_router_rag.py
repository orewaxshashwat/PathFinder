"""Milestone 2 tests: Tiered LLM Gateway, Loaders, Hybrid FTS5+Chroma RRF, Checkpoints, and 0-Token Fallback."""

import asyncio
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import time
from typing import Sequence

import chromadb
from fastapi.testclient import TestClient
from fpdf import FPDF
from pptx import Presentation
import pytest

from app.core.config import Settings
from app.core.context import RequestSecrets
from app.core.security import ValidatedUpload
from app.main import create_app
from app.providers.llm_router import LLMRouter, infer_byok_provider
from app.providers.schemas import (
    AllProvidersExhaustedError,
    LLMRequest,
    ProviderCallError,
    ProviderCandidate,
    ProviderRawResult,
)
from app.retrieval.chunker import chunk_sections
from app.retrieval.hybrid_rag import HybridRAG, reciprocal_rank_fusion
from app.retrieval.loaders import extract_sections_from_upload
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore


class _DummyEmbedder:
    """Deterministic bag-of-characters 4D vector embedder for offline hybrid RAG tests."""

    def __init__(self, *, enabled: bool = True) -> None:
        self._enabled = enabled

    @property
    def name(self) -> str:
        return "dummy-4d" if self._enabled else "none"

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]] | None:
        if not self._enabled:
            return None
        vectors: list[list[float]] = []
        for txt in texts:
            low = txt.lower()
            vectors.append(
                [
                    1.0 if ("colbert" in low or "retrieval" in low or "hybrid" in low) else 0.05,
                    1.0 if ("speculative" in low or "latency" in low or "draft" in low) else 0.05,
                    1.0 if ("quantum" in low or "tensor" in low) else 0.05,
                    float(min(len(low), 500)) / 500.0,
                ]
            )
        return vectors


def _build_pdf_bytes(pages: list[str]) -> bytes:
    pdf = FPDF()
    for text in pages:
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        pdf.multi_cell(0, 8, text)
    return bytes(pdf.output())


def _build_pptx_bytes() -> bytes:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Hybrid RAG Architecture"
    slide.placeholders[1].text = "Combines BM25 lexical matching with dense embeddings."
    table_shape = slide.shapes.add_table(2, 2, 100000, 3000000, 4000000, 1000000)
    table_shape.table.cell(0, 0).text = "Retriever"
    table_shape.table.cell(0, 1).text = "Recall@10"
    table_shape.table.cell(1, 0).text = "RRF Hybrid"
    table_shape.table.cell(1, 1).text = "0.94"
    slide.notes_slide.notes_text_frame.text = "Speaker note: benchmarked on MS MARCO."
    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def test_byok_provider_prefix_inference() -> None:
    assert infer_byok_provider("AIzaSyFakeKey123") == "gemini"
    assert infer_byok_provider("gsk_FakeKey123") == "groq"
    assert infer_byok_provider("sk-or-v1-FakeKey") == "openrouter"
    assert infer_byok_provider("sk-proj-FakeKey") == "openai"
    assert infer_byok_provider("custom-key", "groq") == "groq"


def test_llm_router_failover_retries_and_scrubs_secrets(tmp_path: Path) -> None:
    secret_byok = "AIza_SUPER_SECRET_BYOK_KEY"
    secret_gemini = "AIza_SERVER_GEMINI_SECRET"
    secret_groq = "gsk_SERVER_GROQ_SECRET"

    settings = Settings(
        _env_file=None,
        app_env="test",
        data_dir=tmp_path,
        sqlite_path=tmp_path / "pf.db",
        checkpoint_sqlite_path=tmp_path / "cp.db",
        chroma_dir=tmp_path / "chroma",
        google_api_key=secret_gemini,
        groq_api_key=secret_groq,
        openrouter_api_key="",
        enable_ollama_fallback=False,
        llm_max_retries=1,
    )

    calls: list[tuple[str, str]] = []
    fallbacks: list[dict[str, object]] = []

    class FakeFailoverBackend:
        async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
            calls.append((candidate.tier, candidate.model))
            if candidate.tier == "byok":
                # 401 should fail over immediately without wasting retry attempts.
                raise ProviderCallError(
                    f"Bad key {secret_byok}", status_code=401, retryable=False, error_type="AuthError"
                )
            if candidate.tier == "gemini":
                # 429 retries once (llm_max_retries=1), then fails over to groq.
                raise ProviderCallError(
                    f"Quota exceeded for {secret_gemini}", status_code=429, retryable=True, error_type="RateLimit"
                )
            return ProviderRawResult(text="Groq failover succeeded", input_tokens=30, output_tokens=12)

    router = LLMRouter(settings, backend=FakeFailoverBackend(), retry_base_delay_seconds=0.0)
    response = asyncio.run(
        router.generate(
            LLMRequest(prompt="Explain RRF", profile="fast"),
            secrets=RequestSecrets(llm_api_key=secret_byok, llm_provider="gemini"),
            on_fallback=lambda info: fallbacks.append(info),
        )
    )

    assert response.provider == "groq"
    assert response.fallback_used is True
    assert response.text == "Groq failover succeeded"
    # 1 byok call (non-retryable 401) + 2 gemini calls (initial + 1 retry) + 1 groq call
    assert [tier for tier, _ in calls] == ["byok", "gemini", "gemini", "groq"]
    assert len(fallbacks) == 2
    assert fallbacks[0]["from_tier"] == "byok" and fallbacks[0]["to_tier"] == "gemini"
    assert fallbacks[1]["from_tier"] == "gemini" and fallbacks[1]["to_tier"] == "groq"

    # Secrets must be scrubbed from attempt logs.
    serialized = json.dumps([a.to_dict() for a in response.attempts])
    assert secret_byok not in serialized
    assert secret_gemini not in serialized
    assert secret_groq not in serialized


def test_llm_router_raises_exhausted_when_all_tiers_fail(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        data_dir=tmp_path,
        sqlite_path=tmp_path / "pf.db",
        checkpoint_sqlite_path=tmp_path / "cp.db",
        chroma_dir=tmp_path / "chroma",
        google_api_key="g-key",
        enable_ollama_fallback=False,
        llm_max_retries=0,
    )

    class AlwaysFailBackend:
        async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
            raise ProviderCallError("Out of quota", status_code=429, retryable=True, error_type="RateLimit")

    router = LLMRouter(settings, backend=AlwaysFailBackend(), retry_base_delay_seconds=0.0)
    with pytest.raises(AllProvidersExhaustedError) as exc_info:
        asyncio.run(router.generate(LLMRequest(prompt="Test")))
    assert len(exc_info.value.attempts) == 1
    assert exc_info.value.attempts[0].tier == "gemini"


def test_pdf_pptx_and_markdown_loaders_preserve_provenance() -> None:
    pdf_bytes = _build_pdf_bytes(
        [
            "Page one introduces ColBERTv2 late interaction retrieval.",
            "Page two benchmarks latency and token-level MaxSim scoring.",
        ]
    )
    pdf_upload = ValidatedUpload(
        filename="colbert_paper.pdf",
        extension=".pdf",
        size_bytes=len(pdf_bytes),
        sha256="a" * 64,
        content=pdf_bytes,
    )
    pdf_sections = extract_sections_from_upload(pdf_upload, source_id="src-pdf")
    assert len(pdf_sections) == 2
    assert [s.page_or_slide for s in pdf_sections] == [1, 2]
    assert "ColBERTv2" in pdf_sections[0].text

    pptx_bytes = _build_pptx_bytes()
    pptx_upload = ValidatedUpload(
        filename="slides.pptx",
        extension=".pptx",
        size_bytes=len(pptx_bytes),
        sha256="b" * 64,
        content=pptx_bytes,
    )
    pptx_sections = extract_sections_from_upload(pptx_upload, source_id="src-pptx")
    assert len(pptx_sections) == 1
    assert pptx_sections[0].page_or_slide == 1
    assert "RRF Hybrid | 0.94" in pptx_sections[0].text
    assert "Speaker note: benchmarked on MS MARCO." in pptx_sections[0].text

    md_text = b"# Introduction\nHybrid search matters.\n\n# Benchmarks\nRRF beats single retriever."
    md_upload = ValidatedUpload(
        filename="notes.txt",
        extension=".txt",
        size_bytes=len(md_text),
        sha256="c" * 64,
        content=md_text,
    )
    md_sections = extract_sections_from_upload(md_upload, source_id="src-md")
    assert len(md_sections) == 2
    assert md_sections[0].title == "notes.txt — Introduction"
    assert md_sections[1].title == "notes.txt — Benchmarks"
    chunks = chunk_sections(md_sections, chunk_size=500, chunk_overlap=50)
    assert len(chunks) == 2


def test_reciprocal_rank_fusion_prefers_multi_retriever_consensus() -> None:
    fts_hits = [
        {"chunk_id": "only-fts", "source_id": "s1", "filename": "a.pdf", "title": "A", "content": "x"},
        {"chunk_id": "both", "source_id": "s1", "filename": "a.pdf", "title": "A", "content": "y"},
    ]
    vector_hits = [
        {"chunk_id": "only-vec", "content": "z", "metadata": {"filename": "b.pdf", "title": "B"}},
        {"chunk_id": "both", "content": "y", "metadata": {"filename": "a.pdf", "title": "A"}},
    ]
    fused = reciprocal_rank_fusion(fts_hits, vector_hits, k=60, top_k=3)
    assert fused[0].chunk_id == "both"
    assert fused[0].fts_rank == 2
    assert fused[0].vector_rank == 2


def test_hybrid_rag_fts5_sanitization_and_graceful_degradation(tmp_path: Path) -> None:
    sqlite = SQLiteStore(tmp_path / "rag.db")
    sqlite.init_schema()
    sqlite.create_run(run_id="run-1", mode="literature", query="ColBERTv2")
    chroma = ChromaStore(
        client=chromadb.EphemeralClient(chromadb.config.Settings(anonymized_telemetry=False))
    )

    txt = b"# Retrieval\nColBERTv2 uses late interaction and BM25 hybrid retrieval for high recall."
    upload = ValidatedUpload(
        filename="retrieval.txt",
        extension=".txt",
        size_bytes=len(txt),
        sha256="d" * 64,
        content=txt,
    )

    # 1. With embeddings available -> hybrid_rrf
    hybrid_rag = HybridRAG(sqlite=sqlite, chroma=chroma, embedder=_DummyEmbedder(enabled=True))
    stats = asyncio.run(hybrid_rag.index_uploads(run_id="run-1", uploads=[upload]))
    assert stats.vector_indexed is True
    assert stats.total_chunks == 1

    # Query includes FTS5 special characters (?, (), :, /) that would crash unsanitized MATCH.
    res = asyncio.run(
        hybrid_rag.retrieve(
            run_id="run-1",
            query='How does "ColBERTv2" (BM25/hybrid)? work: [test]+1!',
            source_hashes=["d" * 64],
        )
    )
    assert res.retrieval_mode == "hybrid_rrf"
    assert len(res.chunks) == 1
    assert "ColBERTv2" in res.chunks[0].content

    # 2. Without embeddings on a new uncached document -> fts5_only degradation (no crash)
    sqlite.create_run(run_id="run-2", mode="literature", query="ColBERTv2")
    upload2 = ValidatedUpload(
        filename="retrieval_offline.txt",
        extension=".txt",
        size_bytes=len(txt),
        sha256="e" * 64,
        content=txt,
    )
    fts_only_rag = HybridRAG(sqlite=sqlite, chroma=chroma, embedder=_DummyEmbedder(enabled=False))
    stats2 = asyncio.run(fts_only_rag.index_uploads(run_id="run-2", uploads=[upload2]))
    assert stats2.vector_indexed is False
    res2 = asyncio.run(
        fts_only_rag.retrieve(run_id="run-2", query="late interaction BM25", source_hashes=["e" * 64])
    )
    assert res2.retrieval_mode == "fts5_only"
    assert len(res2.chunks) == 1


def test_degraded_zero_token_run_persists_checkpoint_and_resumes_with_byok(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    settings = Settings(
        _env_file=None,
        app_env="test",
        data_dir=data_dir,
        sqlite_path=data_dir / "pathfinder.db",
        checkpoint_sqlite_path=data_dir / "checkpoints.db",
        chroma_dir=data_dir / "chroma",
        enable_ollama_fallback=False,
        llm_max_retries=0,
    )
    chroma_store = ChromaStore(
        client=chromadb.EphemeralClient(chromadb.config.Settings(anonymized_telemetry=False))
    )

    class ByokControlledBackend:
        def __init__(self) -> None:
            self.synthesis_calls = 0

        async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
            if candidate.tier == "byok" and candidate.api_key == "AIza_WORKING_RESUME_KEY":
                self.synthesis_calls += 1
                return ProviderRawResult(
                    text="Synthesized answer citing [paper.pdf · p.1]: Speculative decoding cuts latency 2.4x.",
                    input_tokens=40,
                    output_tokens=20,
                )
            raise ProviderCallError("Invalid or exhausted key", status_code=401, retryable=False, error_type="AuthError")

    backend = ByokControlledBackend()
    llm_router = LLMRouter(settings, backend=backend, retry_base_delay_seconds=0.0)
    app = create_app(
        settings=settings,
        chroma_store=chroma_store,
        llm_router=llm_router,
        embedder=_DummyEmbedder(enabled=True),
    )

    pdf_bytes = _build_pdf_bytes(
        ["Speculative decoding uses a small draft model to accelerate LLM generation by 2.4x."]
    )
    secret_bad = "AIza_EXHAUSTED_KEY"
    secret_good = "AIza_WORKING_RESUME_KEY"

    with TestClient(app) as client:
        # Step 1: Initial upload run with exhausted BYOK -> falls into 0-Token Evidence Workbench
        create_resp = client.post(
            "/api/v1/runs/upload",
            data={"query": "How much speedup does speculative decoding give?", "mode": "literature"},
            files={"files": ("paper.pdf", pdf_bytes, "application/pdf")},
            headers={"X-LLM-Api-Key": secret_bad},
        )
        assert create_resp.status_code == 202
        run_id = create_resp.json()["run_id"]

        sse_events: list[str] = []
        with client.stream("GET", f"/api/v1/runs/{run_id}/events") as stream:
            for line in stream.iter_lines():
                if line.startswith("event: "):
                    sse_events.append(line.removeprefix("event: ").strip())

        assert "rag_indexed" in sse_events
        assert "rag_retrieved" in sse_events
        assert sse_events[-1] == "run_degraded"

        degraded_detail = client.get(f"/api/v1/runs/{run_id}").json()
        assert degraded_detail["status"] == "degraded"
        assert "Zero-Token Offline Evidence Workbench" in degraded_detail["artifact"]["markdown_report"]
        assert "2.4x" in degraded_detail["artifact"]["markdown_report"]
        assert degraded_detail["artifact"]["deliverable"]["retrieval_mode"] == "hybrid_rrf"

        # Step 2: Resume directly at synthesis using a working BYOK key
        resume_resp = client.post(
            f"/api/v1/runs/{run_id}/resume",
            headers={"X-LLM-Api-Key": secret_good},
        )
        assert resume_resp.status_code == 202

        resumed_detail = None
        for _ in range(40):
            resumed_detail = client.get(f"/api/v1/runs/{run_id}").json()
            if resumed_detail["status"] == "completed":
                break
            time.sleep(0.05)

        assert resumed_detail is not None
        assert resumed_detail["status"] == "completed"
        assert resumed_detail["provider_used"].startswith("byok:")
        assert "[paper.pdf · p.1]" in resumed_detail["artifact"]["markdown_report"]
        # Resume jumped directly to synthesis_deliverable without re-running plan_and_classify!
        assert backend.synthesis_calls == 1

    # Step 3: Security audit — neither pathfinder.db nor checkpoints.db persisted any BYOK key
    for db_file in (settings.sqlite_path, settings.checkpoint_sqlite_path):
        conn = sqlite3.connect(str(db_file))
        dump = "\n".join(conn.iterdump())
        conn.close()
        assert secret_bad not in dump
        assert secret_good not in dump
