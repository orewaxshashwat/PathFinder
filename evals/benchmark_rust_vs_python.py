"""Milestone 5 Benchmark: Pure Python vs. Native Rust PyO3 (pathfinder_core).

Measures apples-to-apples performance across:
1. Parallel static symbol/import extraction (400 synthetic Python + TS + JS files)
2. Reverse-import BFS blast-radius traversal (1,500-node DAG)
3. Knowledge Cache fuzzy matching + blob-SHA delta diffing (2,000 candidates)
4. SHA-256 tree fingerprinting (1,000 files)

Run from repo root:
    python evals/benchmark_rust_vs_python.py
"""

from pathlib import Path
import sys
import time

API_ROOT = Path(__file__).resolve().parents[1] / "apps" / "api"
sys.path.insert(0, str(API_ROOT))

from app.native import is_rust_available, rust_backend_name
from app.profiler import (
    FileEntry,
    PythonStaticProfiler,
    RustHybridProfiler,
    compute_blast_radius,
    compute_tree_sha,
)
from app.storage.knowledge_cache import PythonKnowledgeMatcher
from app.storage.rust_matcher import RustKnowledgeMatcher


def _make_synthetic_repo(num_files: int = 400):
    entries = []
    contents = {}
    for i in range(num_files):
        if i % 2 == 0:
            path = f"apps/api/app/mod_{i}.py"
            prev = f"mod_{i - 2}" if i >= 2 else "config"
            code = (
                f"from app.{prev} import Helper{max(0, i - 2)}\n\n"
                f"class Service{i}:\n"
                f"    def execute(self, payload):\n"
                f"        return payload\n\n"
                f"async def handle_{i}(req):\n"
                f"    return Service{i}().execute(req)\n"
            )
            lang = "python"
        else:
            path = f"apps/web/src/comp_{i}.ts"
            code = (
                f"import {{ helper{max(0, i - 2)} }} from './comp_{max(0, i - 2)}';\n"
                f"export interface Props{i} {{ id: string; count: number }}\n"
                f"export type Key{i} = string;\n"
                f"export const render{i} = async (p: Props{i}) => p.id;\n"
            )
            lang = "typescript"
        entries.append(FileEntry(path=path, sha=f"sha_{i:06x}", size_bytes=len(code), language=lang))
        contents[path] = code
    return entries, contents


def _make_blast_graph(num_nodes: int = 1500):
    reverse_graph: dict[str, list[str]] = {}
    for i in range(num_nodes):
        children = []
        if i + 1 < num_nodes:
            children.append(f"src/node_{i + 1}.py")
        if i + 3 < num_nodes:
            children.append(f"src/node_{i + 3}.py")
        reverse_graph[f"src/node_{i}.py"] = children
    return reverse_graph


def _make_cache_candidates(count: int = 2000, repo_url: str = "https://github.com/bench/repo", commit_sha: str = "c1"):
    file_shas = {f"app/file_{j}.py": f"blob_{j}" for j in range(15)}
    candidates = [
        {
            "cache_key": f"k_{i}",
            "mode": "codebase",
            "normalized_query": f"analyze rate limiting strategy for service {i}",
            "query_text": f"Analyze rate limiting strategy for service {i}",
            "repo_urls": [f"https://github.com/bench/other-{i}"],
            "commit_shas": {f"https://github.com/bench/other-{i}": "old"},
            "file_shas": {f"https://github.com/bench/other-{i}": file_shas},
            "doc_hashes": [],
        }
        for i in range(count - 1)
    ]
    candidates.append(
        {
            "cache_key": "target_refine",
            "mode": "codebase",
            "normalized_query": "add token bucket rate limiting middleware",
            "query_text": "Add token bucket rate limiting middleware",
            "repo_urls": [repo_url],
            "commit_shas": {repo_url: "old_commit"},
            "file_shas": {repo_url: file_shas},
            "doc_hashes": [],
        }
    )
    return candidates, file_shas


def _bench_ms(fn, rounds: int = 5) -> float:
    fn()  # warmup
    t0 = time.perf_counter()
    for _ in range(rounds):
        fn()
    return round(((time.perf_counter() - t0) / rounds) * 1000.0, 3)


def main() -> None:
    if not is_rust_available():
        print("Rust extension `pathfinder_core` is NOT installed yet.")
        print("Build with: cd crates/pathfinder_core && maturin build --release")
        raise SystemExit(1)

    print(f"=== PathFinder 2.0 Benchmark: Pure Python vs. {rust_backend_name()} ===")

    py_profiler = PythonStaticProfiler()
    rs_profiler = RustHybridProfiler()
    py_matcher = PythonKnowledgeMatcher()
    rs_matcher = RustKnowledgeMatcher()

    # 1. File profiling (400 Python + TS files)
    entries, contents = _make_synthetic_repo(400)
    bp_py = py_profiler.profile_repository(
        repo_url="https://github.com/bench/repo",
        owner="bench",
        repo="repo",
        default_branch="main",
        commit_sha="c1",
        is_private=False,
        tree_entries=entries,
        file_contents=contents,
    )
    bp_rs = rs_profiler.profile_repository(
        repo_url="https://github.com/bench/repo",
        owner="bench",
        repo="repo",
        default_branch="main",
        commit_sha="c1",
        is_private=False,
        tree_entries=entries,
        file_contents=contents,
    )
    assert bp_py.tree_sha == bp_rs.tree_sha, "tree_sha mismatch between Python and Rust!"

    prof_py_ms = _bench_ms(
        lambda: py_profiler.profile_repository(
            repo_url="https://github.com/bench/repo",
            owner="bench",
            repo="repo",
            default_branch="main",
            commit_sha="c1",
            is_private=False,
            tree_entries=entries,
            file_contents=contents,
        ),
        rounds=5,
    )
    prof_rs_ms = _bench_ms(
        lambda: rs_profiler.profile_repository(
            repo_url="https://github.com/bench/repo",
            owner="bench",
            repo="repo",
            default_branch="main",
            commit_sha="c1",
            is_private=False,
            tree_entries=entries,
            file_contents=contents,
        ),
        rounds=5,
    )

    # 2. Blast-radius BFS (1,500-node graph)
    rev_graph = _make_blast_graph(1500)
    br_py = compute_blast_radius(rev_graph, ["src/node_0.py"], max_depth=8)
    br_rs = rs_profiler.compute_blast_radius(rev_graph, ["src/node_0.py"], max_depth=8)
    assert br_py.direct_dependents == br_rs.direct_dependents
    assert br_py.transitive_dependents == br_rs.transitive_dependents

    br_py_ms = _bench_ms(lambda: compute_blast_radius(rev_graph, ["src/node_0.py"], max_depth=8), rounds=20)
    br_rs_ms = _bench_ms(lambda: rs_profiler.compute_blast_radius(rev_graph, ["src/node_0.py"], max_depth=8), rounds=20)

    # 3. Knowledge Cache matching + delta diff (2,000 entries)
    candidates, _ = _make_cache_candidates(2000, repo_url=bp_py.repo_url, commit_sha=bp_py.commit_sha)
    m_py = py_matcher.match(
        mode="codebase",
        query="Add token bucket rate limiting middleware",
        repo_blueprints=[bp_py],
        doc_hashes=[],
        candidates=candidates,
    )
    m_rs = rs_matcher.match(
        mode="codebase",
        query="Add token bucket rate limiting middleware",
        repo_blueprints=[bp_rs],
        doc_hashes=[],
        candidates=candidates,
    )
    assert m_py.decision.status == m_rs.decision.status == "HIT_REFINE"
    assert m_py.decision.cache_key == m_rs.decision.cache_key == "target_refine"

    match_py_ms = _bench_ms(
        lambda: py_matcher.match(
            mode="codebase",
            query="Add token bucket rate limiting middleware",
            repo_blueprints=[bp_py],
            doc_hashes=[],
            candidates=candidates,
        ),
        rounds=5,
    )
    match_rs_cold_ms = _bench_ms(
        lambda: rs_matcher.match(
            mode="codebase",
            query="Add token bucket rate limiting middleware",
            repo_blueprints=[bp_rs],
            doc_hashes=[],
            candidates=candidates,
        ),
        rounds=5,
    )

    rust_index = rs_matcher.build_index(candidates)
    by_key = {c["cache_key"]: c for c in candidates}
    m_idx = rs_matcher.match_with_index(
        index=rust_index,
        query="Add token bucket rate limiting middleware",
        repo_blueprints=[bp_rs],
        doc_hashes=[],
        candidates_by_key=by_key,
    )
    assert m_idx.decision.cache_key == "target_refine"
    match_rs_idx_ms = _bench_ms(
        lambda: rs_matcher.match_with_index(
            index=rust_index,
            query="Add token bucket rate limiting middleware",
            repo_blueprints=[bp_rs],
            doc_hashes=[],
            candidates_by_key=by_key,
        ),
        rounds=20,
    )

    # 4. SHA-256 tree fingerprinting (1,000 files)
    big_shas = {f"pkg/mod_{i}/file_{i}.py": f"deadbeef{i:08x}" for i in range(1000)}
    assert compute_tree_sha(big_shas) == rs_profiler.compute_tree_sha(big_shas)
    sha_py_ms = _bench_ms(lambda: compute_tree_sha(big_shas), rounds=20)
    sha_rs_ms = _bench_ms(lambda: rs_profiler.compute_tree_sha(big_shas), rounds=20)

    rows = [
        ("Repo Profile (400 Py+TS files)", prof_py_ms, prof_rs_ms),
        ("Blast-Radius BFS (1,500 nodes)", br_py_ms, br_rs_ms),
        ("Knowledge Matcher (cold 2k)", match_py_ms, match_rs_cold_ms),
        ("Knowledge Matcher (indexed 2k)", match_py_ms, match_rs_idx_ms),
        ("SHA-256 Tree Hash (1,000 files)", sha_py_ms, sha_rs_ms),
    ]
    print(f"\n{'Workload':<36} {'Python (ms)':>12} {'Rust PyO3 (ms)':>16} {'Speedup':>10}")
    print("-" * 78)
    for label, py_t, rs_t in rows:
        speedup = (py_t / rs_t) if rs_t > 0 else float("inf")
        print(f"{label:<36} {py_t:>12.3f} {rs_t:>16.3f} {speedup:>9.2f}x")


if __name__ == "__main__":
    main()
