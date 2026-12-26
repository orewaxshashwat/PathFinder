"""Milestone 5 tests verifying parity between Pure Python and Native Rust PyO3 core."""

from pathlib import Path

import pytest

from app.native import is_rust_available, load_rust_core
from app.profiler import (
    FileEntry,
    PythonStaticProfiler,
    RepoProfiler,
    RustHybridProfiler,
    compute_blast_radius,
    compute_tree_sha,
)
from app.storage.knowledge_cache import KnowledgeMatcher, PythonKnowledgeMatcher, compute_repo_delta
from app.storage.rust_matcher import RustKnowledgeMatcher

pytestmark = pytest.mark.skipif(not is_rust_available(), reason="pathfinder_core Rust extension not built")


def test_rust_core_tree_sha_and_delta_match_python_byte_for_byte() -> None:
    core = load_rust_core()
    assert core is not None
    rs_profiler = RustHybridProfiler()
    assert isinstance(rs_profiler, RepoProfiler)

    old_shas = {"app/a.py": "111", "app/b.py": "222", "app/removed.py": "333"}
    new_shas = {"app/a.py": "111", "app/b.py": "999", "app/added.py": "444"}
    assert rs_profiler.compute_tree_sha(old_shas) == compute_tree_sha(old_shas)
    assert rs_profiler.compute_tree_sha(new_shas) == compute_tree_sha(new_shas)

    import json

    raw_delta = json.loads(
        core.compute_repo_delta_json(
            "https://github.com/acme/demo",
            "c1",
            "c2",
            json.dumps(old_shas),
            json.dumps(new_shas),
        )
    )
    py_delta = compute_repo_delta(
        repo_url="https://github.com/acme/demo",
        old_commit_sha="c1",
        new_commit_sha="c2",
        old_file_shas=old_shas,
        new_file_shas=new_shas,
    ).model_dump(mode="json")
    assert raw_delta == py_delta


def test_rust_profiler_symbols_imports_and_petgraph_blast_radius() -> None:
    entries = [
        FileEntry(path="app/core/config.py", sha="s1", size_bytes=80, language="python"),
        FileEntry(path="app/services/auth.py", sha="s2", size_bytes=120, language="python"),
        FileEntry(path="app/routes/login.py", sha="s3", size_bytes=100, language="python"),
        FileEntry(path="web/api.ts", sha="s4", size_bytes=110, language="typescript"),
        FileEntry(path="crates/core/src/lib.rs", sha="s5", size_bytes=90, language="rust"),
    ]
    contents = {
        "app/core/config.py": "class Settings:\n    def load(self):\n        return True\n",
        "app/services/auth.py": "from app.core.config import Settings\n\nasync def verify():\n    return Settings()\n",
        "app/routes/login.py": "from app.services.auth import verify\n\ndef login():\n    return verify\n",
        "web/api.ts": "export interface RunDto { id: string }\nexport const fetchRun = async (r: RunDto) => r.id;\n",
        "crates/core/src/lib.rs": "pub struct CoreEngine;\npub fn run_core() {}\n",
    }

    bp_py = PythonStaticProfiler().profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="abc",
        is_private=False,
        tree_entries=entries,
        file_contents=contents,
    )
    bp_rs = RustHybridProfiler().profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="abc",
        is_private=False,
        tree_entries=entries,
        file_contents=contents,
    )

    assert bp_rs.profiler_backend == "rust-pyo3-v2"
    assert bp_rs.tree_sha == bp_py.tree_sha
    assert bp_rs.import_graph == bp_py.import_graph
    assert bp_rs.reverse_import_graph == bp_py.reverse_import_graph
    assert "Settings" in bp_rs.all_symbol_names()
    assert "Settings.load" in bp_rs.all_symbol_names()
    assert "RunDto" in bp_rs.all_symbol_names()
    assert "CoreEngine" in bp_rs.all_symbol_names()

    br_py = compute_blast_radius(bp_py.reverse_import_graph, ["app/core/config.py"], max_depth=3)
    br_rs = RustHybridProfiler().compute_blast_radius(
        bp_rs.reverse_import_graph, ["app/core/config.py"], max_depth=3
    )
    assert br_rs == br_py


def test_rust_knowledge_matcher_matches_python_decisions() -> None:
    rs_matcher = RustKnowledgeMatcher()
    py_matcher = PythonKnowledgeMatcher()
    assert isinstance(rs_matcher, KnowledgeMatcher)

    entries = [FileEntry(path="app/main.py", sha="blob_v2", size_bytes=50, language="python")]
    bp = RustHybridProfiler().profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="commit_v2",
        is_private=False,
        tree_entries=entries,
        file_contents={"app/main.py": "def run(): pass\n"},
    )
    candidates = [
        {
            "cache_key": "k_exact",
            "normalized_query": "audit rate limiting middleware",
            "query_text": "Audit rate limiting middleware",
            "repo_urls": [bp.repo_url],
            "commit_shas": {bp.repo_url: "commit_v1"},
            "file_shas": {bp.repo_url: {"app/main.py": "blob_v1"}},
            "doc_hashes": [],
        }
    ]
    res_py = py_matcher.match(
        mode="codebase",
        query="Audit rate limiting middleware",
        repo_blueprints=[bp],
        doc_hashes=[],
        candidates=candidates,
    )
    res_rs = rs_matcher.match(
        mode="codebase",
        query="Audit rate limiting middleware",
        repo_blueprints=[bp],
        doc_hashes=[],
        candidates=candidates,
    )
    assert res_rs.decision.status == res_py.decision.status == "HIT_REFINE"
    assert res_rs.decision.cache_key == res_py.decision.cache_key == "k_exact"
    assert res_rs.decision.repo_deltas == res_py.decision.repo_deltas

    index = rs_matcher.build_index(candidates)
    assert index.len() == 1
    res_idx = rs_matcher.match_with_index(
        index=index,
        query="Audit rate limiting middleware",
        repo_blueprints=[bp],
        doc_hashes=[],
        candidates_by_key={c["cache_key"]: c for c in candidates},
    )
    assert res_idx.decision == res_rs.decision
    assert res_idx.entry is not None and res_idx.entry["cache_key"] == "k_exact"


def test_rust_profiler_handles_nested_helpers_and_multiline_imports() -> None:
    entries = [
        FileEntry(path="app/core/config.py", sha="s1", size_bytes=80, language="python"),
        FileEntry(path="app/core/db.py", sha="s2", size_bytes=80, language="python"),
        FileEntry(path="app/svc.py", sha="s3", size_bytes=160, language="python"),
    ]
    contents = {
        "app/core/config.py": "CONFIG = True\n",
        "app/core/db.py": "DB = True\n",
        "app/svc.py": (
            "from app.core import (\n"
            "    config,\n"
            "    db,\n"
            ")\n\n"
            "class Worker:\n"
            "    def run(self):\n"
            "        def _inner_helper():\n"
            "            return 1\n"
            "        return _inner_helper()\n"
        ),
    }
    bp_py = PythonStaticProfiler().profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="abc",
        is_private=False,
        tree_entries=entries,
        file_contents=contents,
    )
    bp_rs = RustHybridProfiler().profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="abc",
        is_private=False,
        tree_entries=entries,
        file_contents=contents,
    )
    assert bp_rs.import_graph == bp_py.import_graph
    assert [s.name for s in bp_rs.file_profiles["app/svc.py"].symbols] == ["Worker", "Worker.run"]


def test_default_factories_use_rust_and_fallback_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.profiler import rust_profiler
    from app.storage import rust_matcher

    assert rust_profiler.get_default_profiler().backend_name == "rust-pyo3-v2"
    assert rust_matcher.get_default_knowledge_matcher().backend_name == "rust-pyo3-v2"

    monkeypatch.setattr(rust_profiler, "load_rust_core", lambda: None)
    monkeypatch.setattr(rust_matcher, "load_rust_core", lambda: None)

    assert isinstance(rust_profiler.get_default_profiler(), PythonStaticProfiler)
    assert isinstance(rust_matcher.get_default_knowledge_matcher(), PythonKnowledgeMatcher)


def test_rust_docstring_block_comment_safety_and_indexed_blast_graph() -> None:
    entries = [
        FileEntry(path="app/a.py", sha="1", size_bytes=100, language="python"),
        FileEntry(path="app/b.py", sha="2", size_bytes=100, language="python"),
        FileEntry(path="web/c.ts", sha="3", size_bytes=100, language="typescript"),
    ]
    contents = {
        "app/a.py": (
            '"""Example:\n'
            "def phantom_doc_fn():\n"
            "    import nonexistent_mod\n"
            '"""\n'
            "def real_fn():\n"
            "    return 42\n"
        ),
        "app/b.py": "from app.a import real_fn\n",
        "web/c.ts": "/*\nexport function GhostTs() {}\nimport 'ghost';\n*/\nexport const RealTs = () => 1;\n",
    }
    rs = RustHybridProfiler()
    bp = rs.profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="c1",
        is_private=False,
        tree_entries=entries,
        file_contents=contents,
    )
    syms = bp.all_symbol_names()
    assert "real_fn" in syms and "phantom_doc_fn" not in syms
    assert "RealTs" in syms and "GhostTs" not in syms
    assert "nonexistent_mod" not in bp.file_profiles["app/a.py"].raw_imports
    assert "ghost" not in bp.file_profiles["web/c.ts"].raw_imports

    graph = rs.build_blast_graph(bp.reverse_import_graph)
    br_indexed = rs.compute_blast_radius_with_graph(graph, ["app/a.py"], max_depth=3)
    br_py = compute_blast_radius(bp.reverse_import_graph, ["app/a.py"], max_depth=3)
    assert br_indexed == br_py


def test_knowledge_cache_service_uses_versioned_rust_index_and_invalidates(tmp_path: Path) -> None:
    from app.storage.knowledge_cache import KnowledgeCacheService
    from app.storage.sqlite import SQLiteStore

    sqlite = SQLiteStore(tmp_path / "kc_rust.db")
    sqlite.init_schema()
    cache = KnowledgeCacheService(sqlite=sqlite, matcher=RustKnowledgeMatcher(), min_grounding_score=0.75)

    bp_v1 = RustHybridProfiler().profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="c1",
        is_private=False,
        tree_entries=[FileEntry(path="app/main.py", sha="s1", size_bytes=20, language="python")],
        file_contents={"app/main.py": "def run(): pass\n"},
    )
    bp_v2 = RustHybridProfiler().profile_repository(
        repo_url="https://github.com/acme/demo",
        owner="acme",
        repo="demo",
        default_branch="main",
        commit_sha="c2",
        is_private=False,
        tree_entries=[FileEntry(path="app/main.py", sha="s2", size_bytes=20, language="python")],
        file_contents={"app/main.py": "def run(): return 1\n"},
    )

    k1 = cache.maybe_store(
        mode="codebase",
        query="Optimize rate limiter",
        repo_blueprints=[bp_v1],
        doc_hashes=[],
        is_private=False,
        degraded=False,
        grounding_score=0.95,
        deliverable={"version": 1},
        markdown_report="v1 report",
    )
    assert k1 is not None

    hit1 = cache.lookup(
        mode="codebase",
        query="Optimize rate limiter",
        repo_blueprints=[bp_v1],
        doc_hashes=[],
        is_private=False,
    )
    assert hit1.decision.status == "HIT_EXACT"
    assert hit1.entry is not None and hit1.entry["deliverable"] == {"version": 1}

    # Update the exact same cache_key with newer commit SHA — index must invalidate cleanly!
    cache.maybe_store(
        mode="codebase",
        query="Optimize rate limiter",
        repo_blueprints=[bp_v2],
        doc_hashes=[],
        is_private=False,
        degraded=False,
        grounding_score=0.98,
        deliverable={"version": 2},
        markdown_report="v2 report",
    )
    hit2 = cache.lookup(
        mode="codebase",
        query="Optimize rate limiter",
        repo_blueprints=[bp_v2],
        doc_hashes=[],
        is_private=False,
    )
    assert hit2.decision.status == "HIT_EXACT"
    assert hit2.entry is not None and hit2.entry["deliverable"] == {"version": 2}


def test_rust_local_repo_walker_finds_repo_files() -> None:
    core = load_rust_core()
    assert core is not None
    repo_root = str(Path(__file__).resolve().parents[3])
    files = core.walk_repo_files(repo_root)
    assert "README.md" in files
    assert any(p.endswith("crates/pathfinder_core/Cargo.toml") for p in files)
