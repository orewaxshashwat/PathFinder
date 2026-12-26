"""Milestone 1 API, security, storage, and SSE verification tests."""

import hashlib
import json
from pathlib import Path
import sqlite3
import time

import chromadb
from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.config import Settings
from app.main import create_app
from app.profiler.github_client import GitHubClient
from app.providers.llm_router import LLMRouter
from app.providers.schemas import LLMRequest, ProviderCandidate, ProviderRawResult
from app.retrieval.tinyfish import TinyFetchClient, TinySearchClient
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore


class _DeterministicTestBackend:
    async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
        if request.json_mode:
            return ProviderRawResult(
                text='{"intent": "software", "sub_queries": ["hybrid retrieval"]}',
                input_tokens=12,
                output_tokens=10,
            )
        return ProviderRawResult(
            text="Deterministic test synthesis grounded on request context.",
            input_tokens=20,
            output_tokens=15,
        )


def _make_test_client(tmp_path: Path, **setting_overrides) -> tuple[TestClient, Settings]:
    data_dir = tmp_path / "data"
    settings = Settings(
        _env_file=None,
        app_env="test",
        data_dir=data_dir,
        sqlite_path=data_dir / "test.db",
        checkpoint_sqlite_path=data_dir / "checkpoints.db",
        chroma_dir=data_dir / "chroma",
        max_upload_bytes=1024 * 1024,  # 1 MB for fast boundary tests
        enable_ollama_fallback=False,
        **setting_overrides,
    )
    chroma_store = ChromaStore(
        client=chromadb.EphemeralClient(chromadb.config.Settings(anonymized_telemetry=False))
    )
    llm_router = LLMRouter(settings, backend=_DeterministicTestBackend(), retry_base_delay_seconds=0.0)
    offline_transport = httpx.MockTransport(lambda request: httpx.Response(404, json={"message": "offline test stub"}))
    github_client = GitHubClient(transport=offline_transport)
    tinysearch_client = TinySearchClient(settings, transport=offline_transport)
    tinyfetch_client = TinyFetchClient(settings, resolve_dns=False, transport=offline_transport)
    app = create_app(
        settings=settings,
        chroma_store=chroma_store,
        llm_router=llm_router,
        github_client=github_client,
        tinysearch_client=tinysearch_client,
        tinyfetch_client=tinyfetch_client,
    )
    return TestClient(app), settings


def test_health_endpoint_reports_ok_and_never_leaks_secrets(tmp_path: Path) -> None:
    secret_key = "super-secret-google-key-do-not-leak"
    client, _ = _make_test_client(tmp_path, google_api_key=secret_key)
    with client:
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["checks"] == {"sqlite": True, "chroma": True}
        assert body["providers"]["gemini"] is True
        assert secret_key not in resp.text


@pytest.mark.parametrize(
    "bad_repo_url",
    [
        "http://github.com/octocat/Hello-World",
        "https://127.0.0.1/octocat/Hello-World",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.1/octocat/Hello-World",
        "https://localhost/octocat/Hello-World",
        "https://user:pass@github.com/octocat/Hello-World",
        "https://gitlab.com/octocat/Hello-World",
        "https://github.com/only-owner",
    ],
)
def test_ssrf_and_github_repo_url_rejects_unsafe_inputs(tmp_path: Path, bad_repo_url: str) -> None:
    client, _ = _make_test_client(tmp_path)
    with client:
        resp = client.post(
            "/api/v1/runs",
            json={"mode": "codebase", "query": "Analyze repo architecture", "repo_url": bad_repo_url},
        )
        assert resp.status_code == 400


@pytest.mark.parametrize(
    "bad_doc_url",
    [
        "http://arxiv.org/abs/2303.18223",
        "file:///etc/passwd",
        "https://127.0.0.1/secret",
        "https://192.168.1.5/admin",
        "https://metadata.internal/token",
    ],
)
def test_ssrf_rejects_unsafe_doc_urls(tmp_path: Path, bad_doc_url: str) -> None:
    client, _ = _make_test_client(tmp_path)
    with client:
        resp = client.post(
            "/api/v1/runs",
            json={"mode": "literature", "query": "Summarize paper findings", "doc_url": bad_doc_url},
        )
        assert resp.status_code == 400


def test_upload_validation_blocks_bad_extensions_signatures_and_size(tmp_path: Path) -> None:
    client, settings = _make_test_client(tmp_path)
    with client:
        bad_ext = client.post(
            "/api/v1/runs/upload",
            data={"query": "Analyze payload", "mode": "literature"},
            files={"files": ("malware.exe", b"MZ...", "application/octet-stream")},
        )
        assert bad_ext.status_code == 415

        bad_pdf_sig = client.post(
            "/api/v1/runs/upload",
            data={"query": "Analyze fake PDF", "mode": "literature"},
            files={"files": ("fake.pdf", b"NOT_A_PDF_FILE", "application/pdf")},
        )
        assert bad_pdf_sig.status_code == 415

        oversized = client.post(
            "/api/v1/runs/upload",
            data={"query": "Analyze oversized file", "mode": "literature"},
            files={"files": ("big.txt", b"a" * (settings.max_upload_bytes + 10), "text/plain")},
        )
        assert oversized.status_code == 413


def test_private_repo_cache_isolation_and_public_caching(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "cache.db")
    store.init_schema()

    with pytest.raises(ValueError, match="Private repository"):
        store.cache_public_repo(
            repo_url="https://github.com/acme/secret-repo",
            commit_sha="abc123",
            blueprint={"files": ["secrets.py"]},
            is_private=True,
        )

    store.cache_public_repo(
        repo_url="https://github.com/octocat/Hello-World",
        commit_sha="deadbeef",
        blueprint={"files": ["README.md"]},
        is_private=False,
    )
    cached = store.get_public_repo_cache(
        repo_url="https://github.com/octocat/Hello-World",
        commit_sha="deadbeef",
    )
    assert cached == {"files": ["README.md"]}


def test_chroma_collections_are_isolated_per_sha256() -> None:
    store = ChromaStore()
    hash_a = hashlib.sha256(b"document-alpha").hexdigest()
    hash_b = hashlib.sha256(b"document-beta").hexdigest()

    col_a = store.get_or_create_doc_collection(hash_a)
    col_b = store.get_or_create_doc_collection(hash_b)
    # Pass explicit vectors so the isolation test does not depend on downloading ONNX models.
    col_a.add(ids=["1"], embeddings=[[1.0, 0.0, 0.0]], documents=["Alpha proprietary chunk"])
    col_b.add(ids=["1"], embeddings=[[0.0, 1.0, 0.0]], documents=["Beta public chunk"])

    assert col_a.name != col_b.name
    assert col_a.get()["documents"] == ["Alpha proprietary chunk"]
    assert col_b.get()["documents"] == ["Beta public chunk"]


def test_json_run_lifecycle_sse_and_ram_only_secrets(tmp_path: Path) -> None:
    client, settings = _make_test_client(tmp_path)
    byok_secret = "byok-secret-token-999"
    gh_secret = "ghp_private_secret_888"

    with client:
        create_resp = client.post(
            "/api/v1/runs",
            json={
                "mode": "codebase",
                "query": "Design hybrid retrieval integration",
                "repo_url": "https://github.com/octocat/Hello-World.git",
                "is_private_repo": True,
                "response_language": "English",
            },
            headers={
                "X-LLM-Api-Key": byok_secret,
                "X-LLM-Provider": "gemini",
                "X-GitHub-Token": gh_secret,
            },
        )
        assert create_resp.status_code == 202
        created = create_resp.json()
        run_id = created["run_id"]
        assert created["events_url"] == f"/api/v1/runs/{run_id}/events"

        # Stream SSE events until terminal completion.
        sse_events: list[tuple[str, dict]] = []
        with client.stream("GET", created["events_url"]) as stream_resp:
            assert stream_resp.status_code == 200
            current_event = ""
            for line in stream_resp.iter_lines():
                if line.startswith("event: "):
                    current_event = line.removeprefix("event: ").strip()
                elif line.startswith("data: "):
                    payload = json.loads(line.removeprefix("data: "))
                    sse_events.append((current_event, payload))

        event_types = [ev for ev, _ in sse_events]
        assert event_types[0] == "run_queued"
        assert event_types[-1] == "run_completed"
        seqs = [p["seq"] for _, p in sse_events]
        assert seqs == sorted(seqs)

        # Replay via Last-Event-ID skips earlier events.
        replay_resp = client.get(
            created["events_url"],
            headers={"Last-Event-ID": str(seqs[-2])},
        )
        assert replay_resp.status_code == 200
        assert f"id: {seqs[-1]}" in replay_resp.text
        assert f"id: {seqs[0]}" not in replay_resp.text

        # Detail endpoint returns normalized repo URL and artifact.
        detail_resp = client.get(created["run_url"])
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["status"] == "completed"
        assert detail["repo_url"] == "https://github.com/octocat/Hello-World"
        assert detail["is_private_repo"] is True
        assert detail["artifact"]["deliverable"]["milestone_stage"] == "M4_AGENT_VERIFIER_GAP_PIPELINE"

        # Verify zero secret persistence anywhere in SQLite.
        conn = sqlite3.connect(str(settings.sqlite_path))
        dump_text = "\n".join(conn.iterdump())
        conn.close()
        assert byok_secret not in dump_text
        assert gh_secret not in dump_text


def test_multipart_upload_sanitizes_filename_and_isolates_chroma(tmp_path: Path) -> None:
    client, _ = _make_test_client(tmp_path, google_api_key="test-google-key")
    sample_bytes = b"PathFinder research note content for RAG indexing."
    expected_hash = hashlib.sha256(sample_bytes).hexdigest()

    with client:
        resp = client.post(
            "/api/v1/runs/upload",
            data={
                "query": "Extract core findings from uploaded notes",
                "mode": "literature",
                "doc_url": "https://arxiv.org/abs/2303.18223",
            },
            files={"files": ("../../traversal/notes.txt", sample_bytes, "text/plain")},
        )
        assert resp.status_code == 202
        run_id = resp.json()["run_id"]

        # Poll briefly until background task finishes.
        detail = None
        for _ in range(30):
            detail = client.get(f"/api/v1/runs/{run_id}").json()
            if detail["status"] == "completed":
                break
            time.sleep(0.05)

        assert detail is not None
        assert detail["status"] == "completed"
        upload_sources = [s for s in detail["sources"] if s["source_type"] == "upload"]
        assert len(upload_sources) == 1
        assert upload_sources[0]["uri_or_filename"] == "notes.txt"
        assert upload_sources[0]["sha256"] == expected_hash
        assert upload_sources[0]["metadata"]["chroma_collection"] == f"doc_{expected_hash[:16]}"


def test_cors_preflight_allows_nextjs_origin_and_custom_headers(tmp_path: Path) -> None:
    client, _ = _make_test_client(tmp_path)
    with client:
        resp = client.options(
            "/api/v1/runs",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type, X-LLM-Api-Key, X-GitHub-Token",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
