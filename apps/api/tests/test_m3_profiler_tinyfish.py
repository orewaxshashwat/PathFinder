"""Milestone 3 tests: Static AST Profiler, Blast Radius, GitHub REST Client, TinyFish, and E2E Wiring."""

import asyncio
import base64
import json
from pathlib import Path
import sqlite3

import chromadb
from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.config import Settings
from app.main import create_app
from app.profiler import (
    FileEntry,
    GitHubClient,
    GitHubClientError,
    PythonStaticProfiler,
    RepoProfiler,
    compute_tree_sha,
    detect_language,
)
from app.profiler.github_client import _is_ignored_path, _source_priority_score
from app.providers.llm_router import LLMRouter
from app.providers.schemas import LLMRequest, ProviderCandidate, ProviderRawResult
from app.retrieval.tinyfish import TinyFetchClient, TinySearchClient
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def test_python_and_js_profiler_symbols_imports_manifests_and_blast_radius() -> None:
    profiler = PythonStaticProfiler()
    assert isinstance(profiler, RepoProfiler)

    entries = [
        FileEntry(path="apps/api/app/core/config.py", sha="sha_cfg", size_bytes=120, language="python"),
        FileEntry(path="apps/api/app/services/auth.py", sha="sha_auth", size_bytes=140, language="python"),
        FileEntry(path="apps/api/app/routes/login.py", sha="sha_login", size_bytes=150, language="python"),
        FileEntry(path="apps/api/app/broken.py", sha="sha_brk", size_bytes=40, language="python"),
        FileEntry(path="apps/web/src/lib/api.ts", sha="sha_api", size_bytes=100, language="typescript"),
        FileEntry(path="apps/web/src/components/Panel.tsx", sha="sha_panel", size_bytes=120, language="typescript"),
        FileEntry(path="pyproject.toml", sha="sha_py", size_bytes=90, language="toml"),
        FileEntry(path="apps/web/package.json", sha="sha_pkg", size_bytes=90, language="json"),
        FileEntry(path="crates/core/Cargo.toml", sha="sha_cargo", size_bytes=60, language="toml"),
        FileEntry(path="go.mod", sha="sha_go", size_bytes=50, language="other"),
    ]
    contents = {
        "apps/api/app/core/config.py": "class Settings:\n    def load(self):\n        return True\n",
        "apps/api/app/services/auth.py": "from app.core.config import Settings\n\nasync def verify_user():\n    return Settings()\n",
        "apps/api/app/routes/login.py": "from ..services.auth import verify_user\n\ndef login():\n    return verify_user\n",
        "apps/api/app/broken.py": "def oops(:\n    pass\n",
        "apps/web/src/lib/api.ts": "export interface RunItem { id: string }\nexport type RunId = string;\nexport const fetchRun = async (id: RunId) => id;\n",
        "apps/web/src/components/Panel.tsx": "import { fetchRun } from '../lib/api';\nexport function Panel() { return fetchRun; }\n",
        "pyproject.toml": '[project]\ndependencies = ["fastapi>=0.115", "httpx>=0.28"]\n',
        "apps/web/package.json": '{"dependencies": {"next": "15.0.0", "react": "19.0.0"}}',
        "crates/core/Cargo.toml": '[dependencies]\ntree-sitter = "0.24"\nrayon = "1.10"\n',
        "go.mod": "module example.com/pf\n\nrequire (\n\tgithub.com/gin-gonic/gin v1.10.0\n)\n",
    }

    bp = profiler.profile_repository(
        repo_url="https://github.com/acme/pathfinder",
        owner="acme",
        repo="pathfinder",
        default_branch="main",
        commit_sha="1111111122222222",
        is_private=False,
        tree_entries=entries,
        file_contents=contents,
    )

    assert bp.total_files == 10
    assert bp.profiled_files == 6
    assert bp.languages["python"] == 4
    assert bp.languages["typescript"] == 2
    assert "fastapi" in bp.dependencies["pyproject.toml"]
    assert "next" in bp.dependencies["apps/web/package.json"]
    assert "rayon" in bp.dependencies["crates/core/Cargo.toml"]
    assert "github.com/gin-gonic/gin" in bp.dependencies["go.mod"]

    cfg_syms = [s.name for s in bp.file_profiles["apps/api/app/core/config.py"].symbols]
    assert "Settings" in cfg_syms and "Settings.load" in cfg_syms
    assert "verify_user" in bp.all_symbol_names()
    assert "RunItem" in bp.all_symbol_names()
    assert "fetchRun" in bp.all_symbol_names()

    # Check both monorepo absolute and relative import graph resolution.
    assert "apps/api/app/core/config.py" in bp.import_graph["apps/api/app/services/auth.py"]
    assert "apps/api/app/services/auth.py" in bp.import_graph["apps/api/app/routes/login.py"]
    assert "apps/web/src/lib/api.ts" in bp.import_graph["apps/web/src/components/Panel.tsx"]

    blast = bp.blast_radius(["apps/api/app/core/config.py"], max_depth=3)
    assert blast.direct_dependents == ["apps/api/app/services/auth.py"]
    assert blast.transitive_dependents == ["apps/api/app/routes/login.py"]

    # Deterministic tree_sha detects a single changed blob SHA (Knowledge Cache delta foundation).
    changed_shas = dict(bp.file_shas)
    changed_shas["apps/api/app/core/config.py"] = "sha_cfg_v2"
    assert compute_tree_sha(bp.file_shas) == bp.tree_sha
    assert compute_tree_sha(changed_shas) != bp.tree_sha
    assert detect_language("crates/core/src/lib.rs") == "rust"


def test_github_priority_scoring_and_ignored_dirs() -> None:
    assert _is_ignored_path("node_modules/react/index.js")
    assert _is_ignored_path("apps/api/.venv/lib/site.py")
    assert not _is_ignored_path("apps/api/app/main.py")

    main_entry = FileEntry(path="app/main.py", size_bytes=500, language="python")
    test_entry = FileEntry(path="tests/test_main.py", size_bytes=500, language="python")
    assert _source_priority_score(main_entry) < _source_priority_score(test_entry)


def test_github_client_public_commit_sha_cache_and_privacy_override(tmp_path: Path) -> None:
    sqlite = SQLiteStore(tmp_path / "gh.db")
    sqlite.init_schema()
    calls: list[str] = []
    seen_auth_headers: list[str | None] = []
    private_flag = {"value": False}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append(path)
        seen_auth_headers.append(request.headers.get("Authorization"))

        if path == "/repos/acme/demo":
            return httpx.Response(200, json={"default_branch": "main", "private": private_flag["value"]})
        if path == "/repos/acme/demo/commits/main":
            return httpx.Response(200, json={"sha": "abcdef1234567890"})
        if path == "/repos/acme/demo/git/trees/abcdef1234567890":
            return httpx.Response(
                200,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": "app/main.py", "type": "blob", "sha": "blob1", "size": 50},
                        {"path": "node_modules/pkg/index.js", "type": "blob", "sha": "blob2", "size": 20},
                        {"path": "requirements.txt", "type": "blob", "sha": "blob3", "size": 20},
                    ],
                },
            )
        if path == "/repos/acme/demo/contents/app/main.py":
            return httpx.Response(200, json={"type": "file", "encoding": "base64", "content": _b64("def run():\n    return 1\n")})
        if path == "/repos/acme/demo/contents/requirements.txt":
            return httpx.Response(200, json={"type": "file", "encoding": "base64", "content": _b64("fastapi>=0.115\n")})
        return httpx.Response(404)

    client = GitHubClient(sqlite=sqlite, transport=httpx.MockTransport(handler))

    # 1. Public repo first call populates commit-SHA cache.
    bp1 = asyncio.run(client.fetch_and_profile("https://github.com/acme/demo", is_private_repo=False))
    assert bp1.cache_hit is False
    assert bp1.is_private is False
    assert "app/main.py" in bp1.file_profiles
    assert "node_modules/pkg/index.js" not in bp1.files
    assert "fastapi" in bp1.dependencies["requirements.txt"]

    calls_before = len(calls)
    # 2. Second call at same commit_sha hits cache without fetching tree or files.
    bp2 = asyncio.run(client.fetch_and_profile("https://github.com/acme/demo", is_private_repo=False))
    assert bp2.cache_hit is True
    assert len(calls) - calls_before == 2  # metadata + commit SHA check only

    # 3. Defense-in-depth: GitHub says private=True even though caller passed is_private_repo=False!
    sqlite2 = SQLiteStore(tmp_path / "gh_priv.db")
    sqlite2.init_schema()
    private_flag["value"] = True
    secret_pat = "ghp_SUPER_SECRET_PAT_VALUE"
    priv_client = GitHubClient(sqlite=sqlite2, transport=httpx.MockTransport(handler))
    bp_priv = asyncio.run(
        priv_client.fetch_and_profile(
            "https://github.com/acme/demo",
            is_private_repo=False,
            github_token=secret_pat,
        )
    )
    assert bp_priv.is_private is True
    assert bp_priv.cache_hit is False
    assert f"Bearer {secret_pat}" in seen_auth_headers
    assert sqlite2.get_public_repo_cache(repo_url="https://github.com/acme/demo", commit_sha="abcdef1234567890") is None


def test_github_client_rate_limit_error_is_typed_and_scrubbed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1899999999"},
            json={"message": "API rate limit exceeded"},
        )

    client = GitHubClient(transport=httpx.MockTransport(handler))
    secret_pat = "ghp_DO_NOT_LEAK"
    with pytest.raises(GitHubClientError) as exc_info:
        asyncio.run(client.fetch_and_profile("https://github.com/acme/demo", github_token=secret_pat))
    assert exc_info.value.rate_limit_remaining == 0
    assert exc_info.value.status_code == 403
    assert secret_pat not in str(exc_info.value)


def test_tinysearch_and_tinyfetch_clients_and_ssrf_guard(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path, tinyfish_api_key="tf_test_key")

    def search_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("X-API-Key") == "tf_test_key"
        assert request.url.params.get("query") == "hybrid rag rrf"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Reciprocal Rank Fusion",
                        "url": "https://arxiv.org/abs/2401.00001",
                        "snippet": "RRF robustly combines BM25 and dense retrieval.",
                        "authors": ["Cormack", "Clarke"],
                    }
                ]
            },
        )

    search_client = TinySearchClient(settings, transport=httpx.MockTransport(search_handler))
    search_resp = asyncio.run(search_client.search("hybrid rag rrf", category="research_paper", max_results=5))
    assert not search_resp.degraded
    assert len(search_resp.results) == 1
    assert search_resp.results[0].title == "Reciprocal Rank Fusion"
    assert search_resp.results[0].authors == ["Cormack", "Clarke"]

    # Missing key degrades cleanly without crashing.
    no_key_client = TinySearchClient(Settings(_env_file=None, data_dir=tmp_path, tinyfish_api_key=""))
    degraded_resp = asyncio.run(no_key_client.search("hybrid rag"))
    assert degraded_resp.degraded is True
    assert degraded_resp.results == []

    received_bodies: list[dict] = []

    def fetch_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        received_bodies.append(body)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "url": "https://example.org/spec",
                        "title": "Example Spec",
                        "markdown": "# Spec\nHybrid BM25 plus Chroma vector retrieval details.",
                    }
                ]
            },
        )

    fetch_client = TinyFetchClient(settings, resolve_dns=False, transport=httpx.MockTransport(fetch_handler))
    fetch_resp = asyncio.run(
        fetch_client.fetch_urls(
            [
                "http://insecure.example.com/page",
                "https://127.0.0.1/admin",
                "https://localhost/secret",
                "https://169.254.169.254/latest/meta-data",
                "https://example.org/spec",
            ]
        )
    )
    assert len(fetch_resp.blocked_urls) == 4
    assert received_bodies == [{"urls": ["https://example.org/spec"], "format": "markdown"}]
    assert len(fetch_resp.documents) == 1
    adapted = fetch_resp.documents[0].to_validated_upload()
    assert adapted.extension == ".txt"
    assert b"Hybrid BM25" in adapted.content


def test_end_to_end_m3_run_profiles_repo_fetches_url_and_searches(tmp_path: Path) -> None:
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

    class _EchoBackend:
        async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
            if request.json_mode:
                return ProviderRawResult(text='{"intent": "software", "sub_queries": ["rate limit"]}')
            assert "app/main.py" in request.prompt
            assert "https://arxiv.org/abs/2501.12345" in request.prompt
            assert "RateLimitGuard" in request.prompt
            return ProviderRawResult(text="Grounded plan citing `app/main.py` and `RateLimitGuard`.")

    def gh_handler(request: httpx.Request) -> httpx.Response:
        p = request.url.path
        if p == "/repos/acme/api":
            return httpx.Response(200, json={"default_branch": "main", "private": False})
        if p == "/repos/acme/api/commits/main":
            return httpx.Response(200, json={"sha": "9999888877776666"})
        if p == "/repos/acme/api/git/trees/9999888877776666":
            return httpx.Response(
                200,
                json={"truncated": False, "tree": [{"path": "app/main.py", "type": "blob", "sha": "s1", "size": 60}]},
            )
        if p == "/repos/acme/api/contents/app/main.py":
            return httpx.Response(200, json={"type": "file", "encoding": "base64", "content": _b64("class RateLimitGuard:\n    pass\n")})
        return httpx.Response(404)

    def tf_search_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Token Bucket Survey",
                        "url": "https://arxiv.org/abs/2501.12345",
                        "snippet": "Token bucket rate limiting design patterns.",
                    }
                ]
            },
        )

    def tf_fetch_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "url": "https://example.org/rate-limit-rfc",
                        "title": "Rate Limit RFC",
                        "markdown": "Token bucket burst window recommendations for HTTP APIs.",
                    }
                ]
            },
        )

    sqlite_for_gh = SQLiteStore(settings.sqlite_path)
    sqlite_for_gh.init_schema()

    app = create_app(
        settings=settings,
        chroma_store=ChromaStore(
            client=chromadb.EphemeralClient(chromadb.config.Settings(anonymized_telemetry=False))
        ),
        llm_router=LLMRouter(settings, backend=_EchoBackend(), retry_base_delay_seconds=0.0),
        github_client=GitHubClient(sqlite=sqlite_for_gh, transport=httpx.MockTransport(gh_handler)),
        tinysearch_client=TinySearchClient(settings, transport=httpx.MockTransport(tf_search_handler)),
        tinyfetch_client=TinyFetchClient(
            settings, resolve_dns=False, transport=httpx.MockTransport(tf_fetch_handler)
        ),
    )

    secret_pat = "ghp_NEVER_PERSIST_ME"
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/runs",
            json={
                "mode": "codebase",
                "query": "Add token bucket rate limiting",
                "repo_url": "https://github.com/acme/api",
                "doc_url": "https://example.org/rate-limit-rfc",
            },
            headers={"X-GitHub-Token": secret_pat},
        )
        assert resp.status_code == 202
        run_id = resp.json()["run_id"]

        with client.stream("GET", f"/api/v1/runs/{run_id}/events") as stream_resp:
            events = [
                line.removeprefix("event: ").strip()
                for line in stream_resp.iter_lines()
                if line.startswith("event: ")
            ]

        assert "repo_profiled" in events
        assert "urls_fetched" in events
        assert "web_searched" in events
        assert "rag_indexed" in events
        assert events[-1] == "run_completed"

        detail = client.get(f"/api/v1/runs/{run_id}").json()
        deliverable = detail["artifact"]["deliverable"]
        assert deliverable["milestone_stage"] == "M4_AGENT_VERIFIER_GAP_PIPELINE"
        assert deliverable["repo_blueprint"]["commit_sha"] == "9999888877776666"
        assert "RateLimitGuard" in deliverable["repo_blueprint"]["file_profiles"]["app/main.py"]["symbols"][0]["name"]
        assert len(deliverable["web_sources"]) == 1
        assert any("Token bucket burst" in ch["content"] for ch in deliverable["evidence"])

        conn = sqlite3.connect(str(settings.sqlite_path))
        dump = "\n".join(conn.iterdump())
        conn.close()
        assert secret_pat not in dump
