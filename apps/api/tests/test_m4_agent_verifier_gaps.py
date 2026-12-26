"""Milestone 4 tests: Gap Engine, Grounding Verifier, Verified Knowledge Cache, Exports, and E2E."""

import base64
import json
from pathlib import Path
import sqlite3

import chromadb
from fastapi.testclient import TestClient
import httpx
import pytest

from app.analysis import analyze_gaps, format_gap_report_markdown
from app.core.config import Settings
from app.main import create_app
from app.profiler import FileEntry, GitHubClient, PythonStaticProfiler, RepoBlueprint
from app.providers.llm_router import LLMRouter
from app.providers.schemas import LLMRequest, ProviderCandidate, ProviderRawResult
from app.retrieval.tinyfish import TinyFetchClient, TinySearchClient
from app.schemas.deliverables import SoftwarePlan, TargetChange
from app.storage.chroma import ChromaStore
from app.storage.knowledge_cache import (
    KnowledgeCacheService,
    KnowledgeMatcher,
    PythonKnowledgeMatcher,
    compute_repo_delta,
)
from app.storage.sqlite import SQLiteStore
from app.verifiers import render_bibtex, render_pdf_bytes, verify_grounding


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _sample_blueprint(
    *,
    owner: str = "acme",
    repo: str = "api",
    commit_sha: str = "aaaa1111bbbb2222",
    is_private: bool = False,
    files: dict[str, str] | None = None,
    file_shas: dict[str, str] | None = None,
) -> RepoBlueprint:
    source_map = files or {
        "app/main.py": "from app.core import config\n\nclass RateLimiter:\n    def check(self):\n        return True\n",
        "app/core/config.py": "class Settings:\n    pass\n",
        "requirements.txt": "fastapi>=0.115\nhttpx>=0.28\n",
    }
    shas = file_shas or {p: f"sha_{idx}" for idx, p in enumerate(sorted(source_map.keys()))}
    entries = [FileEntry(path=p, sha=shas[p], size_bytes=len(txt)) for p, txt in source_map.items()]
    return PythonStaticProfiler().profile_repository(
        repo_url=f"https://github.com/{owner}/{repo}",
        owner=owner,
        repo=repo,
        default_branch="main",
        commit_sha=commit_sha,
        is_private=is_private,
        tree_entries=entries,
        file_contents=source_map,
    )


def test_gap_engine_multi_paper_contradiction_prerequisite_and_paper_repo_gaps() -> None:
    chunks = [
        {
            "filename": "thermo_equilibrium.pdf",
            "citation": "thermo_equilibrium.pdf · p.2",
            "content": (
                "Equilibrium thermodynamics analyzes ideal gas cycles under reversible conditions. "
                "Entropy balance and enthalpy calculations establish efficiency limits. "
                "Assuming entropy is well-defined for quasi-static states."
            ),
        },
        {
            "filename": "heat_transfer.pdf",
            "citation": "heat_transfer.pdf · p.4",
            "content": (
                "Transient heat conduction in real solids exhibits irreversible gradients. "
                "Fourier conduction and thermal diffusivity govern transient response. "
                "Entropy generation appears throughout, assuming equilibrium thermodynamics is already known."
            ),
        },
    ]
    bp_a = _sample_blueprint(
        owner="acme",
        repo="sim-a",
        files={
            "app/solver.py": "def solve_fourier():\n    return 1\n",
            "tests/test_solver.py": "def test_ok():\n    assert True\n",
            "pyproject.toml": '[project]\ndependencies = ["numpy>=2.0", "scipy>=1.14"]\n',
        },
    )
    bp_b = _sample_blueprint(
        owner="acme",
        repo="sim-b",
        files={
            "src/index.ts": "export function runSim() { return 1; }\n",
            "package.json": '{"dependencies": {"typescript": "5.0.0"}}',
        },
    )

    report = analyze_gaps(
        query="thermodynamics heat transfer simulation",
        repo_blueprints=[bp_a, bp_b],
        chunks=chunks,
    )
    assert len(report.compared_sources) == 4
    assert len(report.concept_matrix) > 0
    assert len(report.bridge_path) >= 3

    gap_types = {g.gap_type for g in report.gaps}
    assert "contradiction" in gap_types
    assert "implementation" in gap_types
    assert "coverage" in gap_types
    assert "prerequisite" in gap_types

    md = format_gap_report_markdown(report)
    assert "## Gap Analysis & Bridge Path" in md
    assert "Recommended Bridge Path / Reading Order" in md


def test_grounding_verifier_catches_hallucinations_and_gates_cache() -> None:
    bp = _sample_blueprint()
    plan = SoftwarePlan(
        summary="Update rate limiter.",
        target_changes=[
            TargetChange(
                file_path="app/main.py",
                symbols=["RateLimiter", "FakeGhostClass"],
                change_summary="Add token bucket check.",
            ),
            TargetChange(
                file_path="app/nonexistent/magic.py",
                symbols=[],
                change_summary="Hallucinated file path.",
            ),
        ],
    )
    markdown = (
        "Edit `app/main.py` and `app/nonexistent/magic.py`. "
        "See [paper.pdf · p.1] and [ghost.pdf · p.9]. "
        "Valid ref: https://arxiv.org/abs/2501.00001 and fake: https://fake.example.org/404."
    )
    gr = verify_grounding(
        markdown_report=markdown,
        repo_blueprints=[bp],
        known_doc_names=["paper.pdf"],
        known_urls=["https://arxiv.org/abs/2501.00001"],
        software_plan=plan,
        degraded=False,
    )
    assert "app/main.py" in gr.verified_paths
    assert "app/nonexistent/magic.py" in gr.unverified_paths
    assert "RateLimiter" in gr.verified_symbols
    assert "FakeGhostClass" in gr.unverified_symbols
    assert "https://arxiv.org/abs/2501.00001" in gr.verified_urls
    assert "https://fake.example.org/404" in gr.unverified_urls
    assert "paper.pdf" in gr.verified_docs
    assert "ghost.pdf" in gr.unverified_docs
    assert gr.grounding_score == 0.5
    assert gr.passed_cache_gate is False

    # Honest score when zero claims are emitted.
    empty_gr = verify_grounding(markdown_report="Generic prose with no citations.", degraded=False)
    assert empty_gr.total_claims == 0
    assert empty_gr.grounding_score == 0.5
    assert empty_gr.passed_cache_gate is False

    # Degraded runs can never enter the cache even with perfect citations.
    deg_gr = verify_grounding(
        markdown_report="See `app/main.py`.",
        repo_blueprints=[bp],
        degraded=True,
    )
    assert deg_gr.grounding_score == 1.0
    assert deg_gr.passed_cache_gate is False


def test_knowledge_cache_exact_refine_delta_privacy_and_quality_gate(tmp_path: Path) -> None:
    sqlite = SQLiteStore(tmp_path / "kc.db")
    sqlite.init_schema()
    cache = KnowledgeCacheService(sqlite=sqlite, min_grounding_score=0.75)
    assert isinstance(cache.matcher, KnowledgeMatcher)
    assert isinstance(PythonKnowledgeMatcher(), KnowledgeMatcher)

    bp_v1 = _sample_blueprint(
        commit_sha="11111111",
        file_shas={"app/main.py": "blob_v1", "app/core/config.py": "cfg_v1", "requirements.txt": "req_v1"},
    )
    bp_v2 = _sample_blueprint(
        commit_sha="22222222",
        files={
            "app/main.py": "class RateLimiter:\n    def check(self):\n        return False\n",
            "app/core/config.py": "class Settings:\n    pass\n",
            "app/new_guard.py": "class Guard:\n    pass\n",
        },
        file_shas={
            "app/main.py": "blob_v2",
            "app/core/config.py": "cfg_v1",
            "app/new_guard.py": "new_v1",
        },
    )

    # Low grounding score & degraded & private are all rejected.
    assert (
        cache.maybe_store(
            mode="codebase",
            query="Add rate limiting",
            repo_blueprints=[bp_v1],
            doc_hashes=[],
            is_private=False,
            degraded=False,
            grounding_score=0.5,
            deliverable={"ok": False},
            markdown_report="weak",
        )
        is None
    )
    assert (
        cache.maybe_store(
            mode="codebase",
            query="Add rate limiting",
            repo_blueprints=[bp_v1],
            doc_hashes=[],
            is_private=True,
            degraded=False,
            grounding_score=1.0,
            deliverable={"secret": True},
            markdown_report="private",
        )
        is None
    )

    # Valid public verified entry stores cleanly.
    key = cache.maybe_store(
        mode="codebase",
        query="Add rate limiting middleware",
        repo_blueprints=[bp_v1],
        doc_hashes=[],
        is_private=False,
        degraded=False,
        grounding_score=0.95,
        deliverable={"plan": "v1"},
        markdown_report="Verified plan v1 citing `app/main.py`.",
    )
    assert key is not None

    # Exact hit at same commit SHA.
    exact = cache.lookup(
        mode="codebase",
        query="Add rate limiting middleware",
        repo_blueprints=[bp_v1],
        doc_hashes=[],
        is_private=False,
    )
    assert exact.decision.status == "HIT_EXACT"
    assert exact.entry is not None

    # force_refresh bypasses exact hit.
    forced = cache.lookup(
        mode="codebase",
        query="Add rate limiting middleware",
        repo_blueprints=[bp_v1],
        doc_hashes=[],
        is_private=False,
        force_refresh=True,
    )
    assert forced.decision.status == "BYPASSED_FORCE_REFRESH"

    # Private request strictly bypasses shared cache read.
    priv = cache.lookup(
        mode="codebase",
        query="Add rate limiting middleware",
        repo_blueprints=[bp_v1],
        doc_hashes=[],
        is_private=True,
    )
    assert priv.decision.status == "BYPASSED_PRIVATE"

    # Newer commit triggers HIT_REFINE with exact blob-SHA RepoDelta.
    refine = cache.lookup(
        mode="codebase",
        query="Add rate limiting middleware",
        repo_blueprints=[bp_v2],
        doc_hashes=[],
        is_private=False,
    )
    assert refine.decision.status == "HIT_REFINE"
    assert len(refine.decision.repo_deltas) == 1
    delta = refine.decision.repo_deltas[0]
    assert delta.has_changes is True
    assert delta.modified_files == ["app/main.py"]
    assert delta.added_files == ["app/new_guard.py"]
    assert delta.removed_files == ["requirements.txt"]

    no_delta = compute_repo_delta(
        repo_url=bp_v1.repo_url,
        old_commit_sha=bp_v1.commit_sha,
        new_commit_sha=bp_v1.commit_sha,
        old_file_shas=bp_v1.file_shas,
        new_file_shas=bp_v1.file_shas,
    )
    assert no_delta.has_changes is False


def test_pdf_and_bibtex_exporters_handle_unicode_and_citations() -> None:
    run = {"id": "run12345678", "mode": "literature", "status": "completed", "query": "Heat transfer → entropy", "created_at": "2026-12-26T00:00:00Z", "provider_used": "groq:qwen"}
    deliverable = {
        "grounding_score": 0.92,
        "knowledge_cache": {"status": "MISS"},
        "web_sources": [
            {"title": "Fourier Heat Law — Review", "url": "https://arxiv.org/abs/2601.00011", "authors": ["Smith", "Lee"], "published_date": "2026-01-10"}
        ],
        "gap_report": {
            "gaps": [
                {
                    "title": "Transient vs steady-state gap",
                    "gap_type": "contradiction",
                    "severity": "high",
                    "missing_piece": "Paper A assumes steady-state.",
                    "bridge_action": "Compare time-dependent boundary terms.",
                    "bridge_links": [{"title": "Transient Conduction Primer", "url": "https://example.org/transient"}],
                }
            ],
            "bridge_path": [
                {"order": 1, "title": "Foundation reading", "source_or_topic": "a.pdf", "rationale": "Baseline concepts."}
            ],
        },
    }
    sources = [{"source_type": "upload", "title": "thermo.pdf", "uri_or_filename": "thermo.pdf"}]

    pdf_bytes = render_pdf_bytes(run, deliverable, "Summary: equilibrium → transient [thermo.pdf · p.1].")
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 500

    bib = render_bibtex(run, sources, deliverable)
    assert "@article{" in bib
    assert "https://arxiv.org/abs/2601.00011" in bib
    assert "https://example.org/transient" in bib
    assert "Smith and Lee" in bib


def test_e2e_m4_multi_repo_gap_grounding_cache_hit_and_exports(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    settings = Settings(
        _env_file=None,
        app_env="test",
        data_dir=data_dir,
        sqlite_path=data_dir / "pf.db",
        checkpoint_sqlite_path=data_dir / "cp.db",
        chroma_dir=data_dir / "chroma",
        google_api_key="test-google-key",
        tinyfish_api_key="test-tf-key",
        enable_ollama_fallback=False,
    )

    llm_calls = {"count": 0}
    search_calls = {"count": 0}

    class _StructuredBackend:
        async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
            llm_calls["count"] += 1
            if "Classify the user's request" in request.prompt:
                return ProviderRawResult(text='{"intent": "software", "sub_queries": ["testing gap"]}')
            payload = {
                "markdown_report": (
                    "## Plan\nUpdate `app/main.py` using `RateLimiter` patterns. "
                    "Verified ref: https://arxiv.org/abs/2602.99999."
                ),
                "software_plan": {
                    "summary": "Align test coverage and rate limiting across repos.",
                    "target_changes": [
                        {
                            "file_path": "app/main.py",
                            "symbols": ["RateLimiter"],
                            "change_summary": "Add unit tests matching repo-a.",
                        }
                    ],
                    "test_specs": ["Test rate limit burst window"],
                    "risks": ["Burst tuning"],
                    "blast_radius_files": [],
                },
            }
            return ProviderRawResult(text=json.dumps(payload))

    def gh_handler(request: httpx.Request) -> httpx.Response:
        p = request.url.path
        if p == "/repos/acme/repo-a":
            return httpx.Response(200, json={"default_branch": "main", "private": False})
        if p == "/repos/acme/repo-a/commits/main":
            return httpx.Response(200, json={"sha": "sha_repo_a_1111"})
        if p == "/repos/acme/repo-a/git/trees/sha_repo_a_1111":
            return httpx.Response(
                200,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": "app/main.py", "type": "blob", "sha": "ba1", "size": 80},
                        {"path": "tests/test_main.py", "type": "blob", "sha": "ba2", "size": 60},
                    ],
                },
            )
        if p == "/repos/acme/repo-a/contents/app/main.py":
            return httpx.Response(200, json={"type": "file", "encoding": "base64", "content": _b64("class RateLimiter:\n    pass\n")})
        if p == "/repos/acme/repo-a/contents/tests/test_main.py":
            return httpx.Response(200, json={"type": "file", "encoding": "base64", "content": _b64("def test_rl():\n    assert True\n")})

        if p == "/repos/acme/repo-b":
            return httpx.Response(200, json={"default_branch": "main", "private": False})
        if p == "/repos/acme/repo-b/commits/main":
            return httpx.Response(200, json={"sha": "sha_repo_b_2222"})
        if p == "/repos/acme/repo-b/git/trees/sha_repo_b_2222":
            return httpx.Response(
                200,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": "src/index.ts", "type": "blob", "sha": "bb1", "size": 70},
                    ],
                },
            )
        if p == "/repos/acme/repo-b/contents/src/index.ts":
            return httpx.Response(200, json={"type": "file", "encoding": "base64", "content": _b64("export const start = () => true;\n")})
        return httpx.Response(404)

    def tf_search_handler(request: httpx.Request) -> httpx.Response:
        search_calls["count"] += 1
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Testing Strategy Guide",
                        "url": "https://arxiv.org/abs/2602.99999",
                        "snippet": "Guide to bridging automated tests across stacks.",
                    }
                ]
            },
        )

    sqlite_gh = SQLiteStore(settings.sqlite_path)
    sqlite_gh.init_schema()
    app = create_app(
        settings=settings,
        chroma_store=ChromaStore(
            client=chromadb.EphemeralClient(chromadb.config.Settings(anonymized_telemetry=False))
        ),
        llm_router=LLMRouter(settings, backend=_StructuredBackend(), retry_base_delay_seconds=0.0),
        github_client=GitHubClient(sqlite=sqlite_gh, transport=httpx.MockTransport(gh_handler)),
        tinysearch_client=TinySearchClient(settings, transport=httpx.MockTransport(tf_search_handler)),
        tinyfetch_client=TinyFetchClient(settings, resolve_dns=False, transport=httpx.MockTransport(lambda r: httpx.Response(404))),
    )

    with TestClient(app) as client:
        # Enforce max 3 repos cap.
        bad_resp = client.post(
            "/api/v1/runs",
            json={
                "mode": "codebase",
                "query": "Compare too many repos",
                "repo_urls": [
                    "https://github.com/a/one",
                    "https://github.com/a/two",
                    "https://github.com/a/three",
                    "https://github.com/a/four",
                ],
            },
        )
        assert bad_resp.status_code == 422

        # Run 1: MISS -> profiles both repos, detects testing gap, attaches bridge link, verifies 1.0, caches!
        r1 = client.post(
            "/api/v1/runs",
            json={
                "mode": "codebase",
                "query": "Compare testing and rate limiting gaps",
                "repo_urls": [
                    "https://github.com/acme/repo-a",
                    "https://github.com/acme/repo-b",
                ],
            },
        )
        assert r1.status_code == 202
        run_id_1 = r1.json()["run_id"]
        with client.stream("GET", f"/api/v1/runs/{run_id_1}/events") as stream:
            events_1 = [line.removeprefix("event: ").strip() for line in stream.iter_lines() if line.startswith("event: ")]
        assert "gap_matrix_built" in events_1
        assert "bridge_links_found" in events_1
        assert "grounding_verified" in events_1
        assert "knowledge_cached" in events_1
        assert events_1[-1] == "run_completed"

        detail_1 = client.get(f"/api/v1/runs/{run_id_1}").json()
        deliv_1 = detail_1["artifact"]["deliverable"]
        assert deliv_1["grounding_score"] == 1.0
        assert deliv_1["grounding_report"]["passed_cache_gate"] is True
        assert len(deliv_1["repo_blueprints"]) == 2
        assert any(g["bridge_links"] for g in deliv_1["gap_report"]["gaps"])
        assert deliv_1["software_plan"]["target_changes"][0]["file_path"] == "app/main.py"

        # Exports return valid PDF and BibTeX.
        pdf_resp = client.get(f"/api/v1/runs/{run_id_1}/export/pdf")
        assert pdf_resp.status_code == 200
        assert pdf_resp.content.startswith(b"%PDF-")
        bib_resp = client.get(f"/api/v1/runs/{run_id_1}/export/bibtex")
        assert bib_resp.status_code == 200
        assert "2602.99999" in bib_resp.text

        # Run 2: exact same public query & commit SHAs -> HIT_EXACT with ZERO extra LLM calls!
        llm_calls_before = llm_calls["count"]
        r2 = client.post(
            "/api/v1/runs",
            json={
                "mode": "codebase",
                "query": "Compare testing and rate limiting gaps",
                "repo_urls": [
                    "https://github.com/acme/repo-a",
                    "https://github.com/acme/repo-b",
                ],
            },
        )
        assert r2.status_code == 202
        run_id_2 = r2.json()["run_id"]
        with client.stream("GET", f"/api/v1/runs/{run_id_2}/events") as stream:
            events_2 = [line.removeprefix("event: ").strip() for line in stream.iter_lines() if line.startswith("event: ")]
        assert "cache_checked" in events_2
        assert events_2[-1] == "run_completed"
        assert llm_calls["count"] == llm_calls_before

        detail_2 = client.get(f"/api/v1/runs/{run_id_2}").json()
        assert detail_2["provider_used"] == "knowledge-cache:verified"
        assert detail_2["artifact"]["deliverable"]["knowledge_cache"]["status"] == "HIT_EXACT"

        # SQLite integrity sanity check.
        conn = sqlite3.connect(str(settings.sqlite_path))
        count = conn.execute("SELECT COUNT(*) FROM public_knowledge_cache").fetchone()[0]
        conn.close()
        assert count == 1
