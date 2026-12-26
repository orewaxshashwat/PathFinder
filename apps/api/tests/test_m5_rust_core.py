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

    assert bp_rs.profiler_backend == "rust-pyo3-v1"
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

    assert rust_profiler.get_default_profiler().backend_name == "rust-pyo3-v1"
    assert rust_matcher.get_default_knowledge_matcher().backend_name == "rust-pyo3-v1"

    monkeypatch.setattr(rust_profiler, "load_rust_core", lambda: None)
    monkeypatch.setattr(rust_matcher, "load_rust_core", lambda: None)

    assert isinstance(rust_profiler.get_default_profiler(), PythonStaticProfiler)
    assert isinstance(rust_matcher.get_default_knowledge_matcher(), PythonKnowledgeMatcher)


def test_rust_local_repo_walker_finds_repo_files() -> None:
    core = load_rust_core()
    assert core is not None
    repo_root = str(Path(__file__).resolve().parents[3])
    files = core.walk_repo_files(repo_root)
    assert "README.md" in files
    assert any(p.endswith("crates/pathfinder_core/Cargo.toml") for p in files)
