"""PathFinder 2.0 Milestone 4 Evaluation Harness.

Measures deterministic anti-hallucination accuracy, gap detection coverage,
and Knowledge Cache hit/delta detection latency with zero network calls.

Run from repo root:
    python evals/run_evals.py
"""

from pathlib import Path
import sys
import time

API_ROOT = Path(__file__).resolve().parents[1] / "apps" / "api"
sys.path.insert(0, str(API_ROOT))

from app.analysis import analyze_gaps
from app.profiler import FileEntry, PythonStaticProfiler
from app.schemas.deliverables import SoftwarePlan, TargetChange
from app.storage.knowledge_cache import PythonKnowledgeMatcher
from app.verifiers import verify_grounding


def run_benchmark() -> dict[str, object]:
    profiler = PythonStaticProfiler()
    bp = profiler.profile_repository(
        repo_url="https://github.com/eval/sample-api",
        owner="eval",
        repo="sample-api",
        default_branch="main",
        commit_sha="eval_commit_1",
        is_private=False,
        tree_entries=[
            FileEntry(path="app/main.py", sha="s1", size_bytes=120),
            FileEntry(path="app/auth.py", sha="s2", size_bytes=90),
        ],
        file_contents={
            "app/main.py": "from app.auth import verify_token\nclass AppServer:\n    pass\n",
            "app/auth.py": "def verify_token():\n    return True\n",
        },
    )

    # 1. Fake-path / fake-symbol / fake-URL catch rate.
    hallucinated_plan = SoftwarePlan(
        summary="Eval plan with 1 real and 2 fake claims",
        target_changes=[
            TargetChange(file_path="app/main.py", symbols=["AppServer", "PhantomSymbol"], change_summary="real+fake"),
            TargetChange(file_path="app/phantom_route.py", symbols=[], change_summary="fake"),
        ],
    )
    gr = verify_grounding(
        markdown_report="Modify `app/main.py` and `app/phantom_route.py`. Ref: https://fake.invalid/paper.",
        repo_blueprints=[bp],
        known_urls=[],
        software_plan=hallucinated_plan,
        degraded=False,
    )
    caught_fake_claims = (
        ("app/phantom_route.py" in gr.unverified_paths)
        and ("PhantomSymbol" in gr.unverified_symbols)
        and ("https://fake.invalid/paper" in gr.unverified_urls)
    )

    # 2. Gap matrix recall on thermodynamics contrast fixture.
    gap_report = analyze_gaps(
        query="thermodynamics equilibrium vs transient heat conduction",
        repo_blueprints=[bp],
        chunks=[
            {"filename": "paper_a.pdf", "citation": "paper_a.pdf · p.1", "content": "Equilibrium ideal gas cycle entropy analysis."},
            {"filename": "paper_b.pdf", "citation": "paper_b.pdf · p.2", "content": "Transient real solid heat conduction assuming equilibrium fundamentals."},
        ],
    )
    gap_types_found = sorted({g.gap_type for g in gap_report.gaps})

    # 3. Knowledge Cache matching latency (1000 candidate entries).
    matcher = PythonKnowledgeMatcher()
    candidates = [
        {
            "cache_key": f"key_{i}",
            "mode": "codebase",
            "normalized_query": f"analyze module {i} caching strategy",
            "query_text": f"Analyze module {i} caching strategy",
            "repo_urls": [f"https://github.com/eval/other-{i}"],
            "commit_shas": {f"https://github.com/eval/other-{i}": "abc"},
            "file_shas": {},
            "doc_hashes": [],
            "grounding_score": 0.9,
            "deliverable": {},
            "markdown_report": "",
        }
        for i in range(999)
    ]
    candidates.append(
        {
            "cache_key": "target_exact",
            "mode": "codebase",
            "normalized_query": "audit auth middleware",
            "query_text": "Audit auth middleware",
            "repo_urls": [bp.repo_url],
            "commit_shas": {bp.repo_url: bp.commit_sha},
            "file_shas": {bp.repo_url: bp.file_shas},
            "doc_hashes": [],
            "grounding_score": 0.95,
            "deliverable": {},
            "markdown_report": "Verified auth audit",
        }
    )
    t0 = time.perf_counter()
    match_res = matcher.match(
        mode="codebase",
        query="Audit auth middleware",
        repo_blueprints=[bp],
        doc_hashes=[],
        candidates=candidates,
    )
    match_ms = round((time.perf_counter() - t0) * 1000, 2)

    results = {
        "caught_all_fake_claims": caught_fake_claims,
        "grounding_score_on_mixed_claims": gr.grounding_score,
        "cache_gate_blocked_hallucination": not gr.passed_cache_gate,
        "gap_types_detected": gap_types_found,
        "cache_match_status_1k": match_res.decision.status,
        "cache_match_ms_1k": match_ms,
        "matcher_backend": matcher.backend_name,
    }
    return results


if __name__ == "__main__":
    summary = run_benchmark()
    print("=== PathFinder 2.0 Evaluation Summary ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    assert summary["caught_all_fake_claims"], "Verifier failed to catch synthetic hallucinations!"
    assert summary["cache_gate_blocked_hallucination"], "Cache gate failed to block low-score run!"
    assert summary["cache_match_status_1k"] == "HIT_EXACT", "Cache matcher missed exact hit!"
    print("PASS: All evaluation gates succeeded.")
