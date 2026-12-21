"""SQLite + FTS5 persistence layer configured for concurrent reads via WAL mode."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore:
    """Thread-safe SQLite store managing runs, SSE trace events, artifacts, FTS5 chunks, and public cache."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Open a configured SQLite connection with WAL mode and foreign keys enabled."""
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create relational tables and FTS5 virtual table if missing."""
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    query TEXT NOT NULL,
                    repo_url TEXT,
                    doc_url TEXT,
                    is_private_repo INTEGER NOT NULL DEFAULT 0,
                    response_language TEXT NOT NULL DEFAULT 'English',
                    provider_used TEXT,
                    grounding_score REAL,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trace_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    seq INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    node_name TEXT,
                    message TEXT NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, seq)
                );

                CREATE INDEX IF NOT EXISTS idx_trace_events_run_seq
                    ON trace_events (run_id, seq);

                CREATE TABLE IF NOT EXISTS artifacts (
                    run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
                    deliverable_json TEXT NOT NULL,
                    markdown_report TEXT NOT NULL,
                    pdf_path TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sources (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    source_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    uri_or_filename TEXT NOT NULL,
                    sha256 TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    run_id UNINDEXED,
                    source_id UNINDEXED,
                    title,
                    content,
                    tokenize='porter unicode61'
                );

                CREATE TABLE IF NOT EXISTS public_repo_cache (
                    cache_key TEXT PRIMARY KEY,
                    repo_url TEXT NOT NULL,
                    commit_sha TEXT NOT NULL,
                    blueprint_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def health_check(self) -> bool:
        """Execute a lightweight query to verify SQLite responsiveness."""
        with self.connect() as conn:
            row = conn.execute("SELECT 1 AS ok;").fetchone()
            return bool(row and row["ok"] == 1)

    def create_run(
        self,
        *,
        run_id: str,
        mode: str,
        query: str,
        repo_url: str | None = None,
        doc_url: str | None = None,
        is_private_repo: bool = False,
        response_language: str = "English",
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    id, mode, status, query, repo_url, doc_url,
                    is_private_repo, response_language, created_at, updated_at
                ) VALUES (?, ?, 'queued', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    mode,
                    query,
                    repo_url,
                    doc_url,
                    1 if is_private_repo else 0,
                    response_language,
                    now,
                    now,
                ),
            )
        return self.get_run(run_id)  # type: ignore[return-value]

    def update_run_status(
        self,
        run_id: str,
        *,
        status: str,
        provider_used: str | None = None,
        grounding_score: float | None = None,
        error_message: str | None = None,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE runs
                SET status = ?,
                    provider_used = COALESCE(?, provider_used),
                    grounding_score = COALESCE(?, grounding_score),
                    error_message = COALESCE(?, error_message),
                    updated_at = ?
                WHERE id = ?
                """,
                (status, provider_used, grounding_score, error_message, now, run_id),
            )

    def append_event(
        self,
        *,
        run_id: str,
        event_type: str,
        message: str,
        node_name: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        payload_json = json.dumps(payload or {}, ensure_ascii=False)
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS max_seq FROM trace_events WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            next_seq = int(row["max_seq"]) + 1 if row else 1
            conn.execute(
                """
                INSERT INTO trace_events (run_id, seq, event_type, node_name, message, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, next_seq, event_type, node_name, message, payload_json, now),
            )
        return {
            "run_id": run_id,
            "seq": next_seq,
            "event_type": event_type,
            "node_name": node_name,
            "message": message,
            "payload": payload or {},
            "created_at": now,
        }

    def list_events(self, run_id: str, *, after_seq: int = 0) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, seq, event_type, node_name, message, payload_json, created_at
                FROM trace_events
                WHERE run_id = ? AND seq > ?
                ORDER BY seq ASC
                """,
                (run_id, after_seq),
            ).fetchall()
        return [
            {
                "run_id": r["run_id"],
                "seq": r["seq"],
                "event_type": r["event_type"],
                "node_name": r["node_name"],
                "message": r["message"],
                "payload": json.loads(r["payload_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def add_source(
        self,
        *,
        source_id: str,
        run_id: str,
        source_type: str,
        title: str,
        uri_or_filename: str,
        sha256: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO sources (id, run_id, source_type, title, uri_or_filename, sha256, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    run_id,
                    source_type,
                    title,
                    uri_or_filename,
                    sha256,
                    json.dumps(metadata or {}, ensure_ascii=False),
                    now,
                ),
            )

    def list_sources(self, run_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, source_type, title, uri_or_filename, sha256, metadata_json, created_at
                FROM sources
                WHERE run_id = ?
                ORDER BY created_at ASC
                """,
                (run_id,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "source_type": r["source_type"],
                "title": r["title"],
                "uri_or_filename": r["uri_or_filename"],
                "sha256": r["sha256"],
                "metadata": json.loads(r["metadata_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def save_artifact(
        self,
        *,
        run_id: str,
        deliverable: dict[str, Any],
        markdown_report: str,
        pdf_path: str | None = None,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO artifacts (run_id, deliverable_json, markdown_report, pdf_path, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, json.dumps(deliverable, ensure_ascii=False), markdown_report, pdf_path, now),
            )

    def get_artifact(self, run_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT deliverable_json, markdown_report, pdf_path, created_at FROM artifacts WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "deliverable": json.loads(row["deliverable_json"]),
            "markdown_report": row["markdown_report"],
            "pdf_path": row["pdf_path"],
            "created_at": row["created_at"],
        }

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "mode": row["mode"],
            "status": row["status"],
            "query": row["query"],
            "repo_url": row["repo_url"],
            "doc_url": row["doc_url"],
            "is_private_repo": bool(row["is_private_repo"]),
            "response_language": row["response_language"],
            "provider_used": row["provider_used"],
            "grounding_score": row["grounding_score"],
            "error_message": row["error_message"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_runs(self, *, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, mode, status, query, repo_url, doc_url, is_private_repo,
                       response_language, provider_used, grounding_score, created_at, updated_at
                FROM runs
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "mode": r["mode"],
                "status": r["status"],
                "query": r["query"],
                "repo_url": r["repo_url"],
                "doc_url": r["doc_url"],
                "is_private_repo": bool(r["is_private_repo"]),
                "response_language": r["response_language"],
                "provider_used": r["provider_used"],
                "grounding_score": r["grounding_score"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def cache_public_repo(
        self,
        *,
        repo_url: str,
        commit_sha: str,
        blueprint: dict[str, Any],
        is_private: bool = False,
    ) -> None:
        """Persist repository blueprint ONLY when the repository is public."""
        if is_private:
            raise ValueError("Private repository artifacts must never be stored in the shared public cache.")
        cache_key = f"{repo_url}@{commit_sha}"
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO public_repo_cache (cache_key, repo_url, commit_sha, blueprint_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cache_key, repo_url, commit_sha, json.dumps(blueprint, ensure_ascii=False), utc_now_iso()),
            )

    def get_public_repo_cache(self, *, repo_url: str, commit_sha: str) -> dict[str, Any] | None:
        cache_key = f"{repo_url}@{commit_sha}"
        with self.connect() as conn:
            row = conn.execute(
                "SELECT blueprint_json FROM public_repo_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        return json.loads(row["blueprint_json"]) if row else None
