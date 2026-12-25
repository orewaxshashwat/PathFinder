"""Async GitHub REST API client with RAM-only PAT auth, commit-SHA caching, and privacy guards."""

import asyncio
import base64
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import quote

import httpx

from app.core.context import get_request_secrets
from app.core.security import validate_github_repo_url
from app.profiler.protocol import RepoProfiler
from app.profiler.python_profiler import PythonStaticProfiler, detect_language, is_manifest_path
from app.profiler.schemas import FileEntry, RepoBlueprint
from app.storage.sqlite import SQLiteStore

GITHUB_API_BASE = "https://api.github.com"

_IGNORED_DIR_PARTS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "dist",
    "build",
    ".next",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "target",
    "vendor",
    "coverage",
    ".turbo",
    "out",
}

_SOURCE_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
_PRIORITY_FILENAMES = {
    "main.py",
    "app.py",
    "server.py",
    "cli.py",
    "index.ts",
    "index.tsx",
    "index.js",
    "route.ts",
    "page.tsx",
    "layout.tsx",
}
_CORE_DIR_TOKENS = {
    "app",
    "src",
    "api",
    "core",
    "routes",
    "routers",
    "services",
    "agents",
    "providers",
    "retrieval",
    "storage",
    "lib",
    "components",
    "hooks",
}
_TEST_DIR_TOKENS = {"test", "tests", "__tests__", "spec", "fixtures", "migrations", "examples", "docs"}


class GitHubClientError(RuntimeError):
    """Typed GitHub API error carrying sanitized metadata (never tokens)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        rate_limit_remaining: int | None = None,
        rate_limit_reset: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.rate_limit_remaining = rate_limit_remaining
        self.rate_limit_reset = rate_limit_reset


def _is_ignored_path(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return any(part in _IGNORED_DIR_PARTS for part in parts)


def _source_priority_score(entry: FileEntry) -> tuple[int, int, str]:
    """Lower tuple sorts earlier: prioritize entrypoints and core modules over tests."""
    posix = PurePosixPath(entry.path)
    name = posix.name.lower()
    lower_parts = {p.lower() for p in posix.parts[:-1]}

    score = 50
    if name in _PRIORITY_FILENAMES:
        score -= 30
    if lower_parts & _CORE_DIR_TOKENS:
        score -= 15
    if lower_parts & _TEST_DIR_TOKENS or name.startswith("test_") or ".test." in name or ".spec." in name:
        score += 40
    if name == "__init__.py":
        score += 10
    if name.endswith(".d.ts") or name.endswith(".min.js"):
        score += 100
    # Slightly prefer shallower core files and reasonably sized modules.
    score += min(len(posix.parts), 8) * 2
    return (score, entry.size_bytes, entry.path)


class GitHubClient:
    """Fetches repository metadata, git trees, and prioritized files via GitHub REST API."""

    def __init__(
        self,
        *,
        sqlite: SQLiteStore | None = None,
        profiler: RepoProfiler | None = None,
        timeout_seconds: float = 20.0,
        max_source_files: int = 40,
        max_manifests: int = 10,
        max_file_bytes: int = 120_000,
        concurrency: int = 8,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.sqlite = sqlite
        self.profiler: RepoProfiler = profiler or PythonStaticProfiler()
        self.timeout_seconds = timeout_seconds
        self.max_source_files = max_source_files
        self.max_manifests = max_manifests
        self.max_file_bytes = max_file_bytes
        self.concurrency = concurrency
        self.transport = transport

    @staticmethod
    def _build_headers(token: str | None) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "PathFinder-2.0",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    @staticmethod
    def _raise_for_github_error(resp: httpx.Response, context: str) -> None:
        remaining_raw = resp.headers.get("X-RateLimit-Remaining")
        remaining = int(remaining_raw) if remaining_raw and remaining_raw.isdigit() else None
        reset_at = resp.headers.get("X-RateLimit-Reset")

        if resp.status_code in {403, 429} and remaining == 0:
            raise GitHubClientError(
                "GitHub API rate limit exceeded. Provide a personal token via X-GitHub-Token or retry later.",
                status_code=resp.status_code,
                rate_limit_remaining=0,
                rate_limit_reset=reset_at,
            )
        if resp.status_code == 401:
            raise GitHubClientError(
                "GitHub authentication failed. Check your X-GitHub-Token header.",
                status_code=401,
                rate_limit_remaining=remaining,
                rate_limit_reset=reset_at,
            )
        if resp.status_code == 404:
            raise GitHubClientError(
                f"GitHub resource not found while {context}. Private repositories require X-GitHub-Token.",
                status_code=404,
                rate_limit_remaining=remaining,
                rate_limit_reset=reset_at,
            )
        if resp.status_code >= 400:
            raise GitHubClientError(
                f"GitHub API returned HTTP {resp.status_code} while {context}.",
                status_code=resp.status_code,
                rate_limit_remaining=remaining,
                rate_limit_reset=reset_at,
            )

    async def _fetch_file_content(
        self,
        client: httpx.AsyncClient,
        *,
        owner: str,
        repo: str,
        path: str,
        ref: str,
    ) -> str | None:
        encoded_path = quote(path, safe="/")
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{encoded_path}"
        resp = await client.get(url, params={"ref": ref})
        if resp.status_code == 404:
            return None
        self._raise_for_github_error(resp, f"reading {path}")
        payload: dict[str, Any] = resp.json()
        if payload.get("type") != "file":
            return None
        raw_content = payload.get("content")
        encoding = payload.get("encoding")
        if not isinstance(raw_content, str) or encoding != "base64":
            return None
        try:
            decoded = base64.b64decode(raw_content, validate=False)
        except Exception:
            return None
        if b"\x00" in decoded[:2048]:
            return None
        return decoded.decode("utf-8", errors="replace")

    async def fetch_and_profile(
        self,
        repo_url: str,
        *,
        is_private_repo: bool = False,
        github_token: str | None = None,
    ) -> RepoBlueprint:
        """Fetch a GitHub repo and return its deterministic ``RepoBlueprint``.

        Uses ``public_repo_cache`` strictly for public repositories keyed by ``(repo_url, commit_sha)``.
        If GitHub itself reports ``private: true``, caching is forcibly bypassed even if the caller
        passed ``is_private_repo=False``.
        """
        normalized_url, owner, repo = validate_github_repo_url(repo_url)
        effective_token = github_token if github_token is not None else get_request_secrets().github_token
        headers = self._build_headers(effective_token)

        async with httpx.AsyncClient(
            headers=headers,
            timeout=self.timeout_seconds,
            follow_redirects=True,
            transport=self.transport,
        ) as client:
            try:
                meta_resp = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}")
                self._raise_for_github_error(meta_resp, "reading repository metadata")
                meta = meta_resp.json()

                default_branch = str(meta.get("default_branch") or "main")
                effective_private = bool(is_private_repo or meta.get("private", False))

                commit_resp = await client.get(
                    f"{GITHUB_API_BASE}/repos/{owner}/{repo}/commits/{quote(default_branch, safe='')}"
                )
                self._raise_for_github_error(commit_resp, "resolving default branch commit SHA")
                commit_sha = str(commit_resp.json().get("sha") or default_branch)

                # Cache lookup strictly restricted to verified-public repositories.
                if not effective_private and self.sqlite is not None:
                    cached = await asyncio.to_thread(
                        self.sqlite.get_public_repo_cache,
                        repo_url=normalized_url,
                        commit_sha=commit_sha,
                    )
                    if cached is not None:
                        return RepoBlueprint.model_validate(cached).model_copy(update={"cache_hit": True})

                tree_resp = await client.get(
                    f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/{commit_sha}",
                    params={"recursive": "1"},
                )
                self._raise_for_github_error(tree_resp, "reading recursive git tree")
                tree_payload = tree_resp.json()
                tree_truncated = bool(tree_payload.get("truncated", False))

                entries: list[FileEntry] = []
                for item in tree_payload.get("tree") or []:
                    if item.get("type") != "blob":
                        continue
                    path = str(item.get("path") or "")
                    if not path or _is_ignored_path(path):
                        continue
                    entries.append(
                        FileEntry(
                            path=path,
                            sha=str(item.get("sha") or ""),
                            size_bytes=int(item.get("size") or 0),
                            language=detect_language(path),
                        )
                    )

                manifest_entries = [
                    e for e in entries if is_manifest_path(e.path) and e.size_bytes <= self.max_file_bytes
                ][: self.max_manifests]

                source_candidates = [
                    e
                    for e in entries
                    if PurePosixPath(e.path).suffix.lower() in _SOURCE_EXTENSIONS
                    and 0 < e.size_bytes <= self.max_file_bytes
                ]
                source_candidates.sort(key=_source_priority_score)
                selected_sources = source_candidates[: self.max_source_files]

                targets = list({e.path: e for e in (*manifest_entries, *selected_sources)}.values())
                semaphore = asyncio.Semaphore(self.concurrency)

                async def _bounded_fetch(entry: FileEntry) -> tuple[str, str | None]:
                    async with semaphore:
                        text = await self._fetch_file_content(
                            client,
                            owner=owner,
                            repo=repo,
                            path=entry.path,
                            ref=commit_sha,
                        )
                        return entry.path, text

                fetched_pairs = await asyncio.gather(*(_bounded_fetch(e) for e in targets))
                file_contents = {p: txt for p, txt in fetched_pairs if txt is not None}

                blueprint = await asyncio.to_thread(
                    self.profiler.profile_repository,
                    repo_url=normalized_url,
                    owner=owner,
                    repo=repo,
                    default_branch=default_branch,
                    commit_sha=commit_sha,
                    is_private=effective_private,
                    tree_entries=entries,
                    file_contents=file_contents,
                    tree_truncated=tree_truncated,
                )

                if not effective_private and self.sqlite is not None:
                    await asyncio.to_thread(
                        self.sqlite.cache_public_repo,
                        repo_url=normalized_url,
                        commit_sha=commit_sha,
                        blueprint=blueprint.model_dump(mode="json"),
                        is_private=False,
                    )

                return blueprint
            except GitHubClientError:
                raise
            except httpx.TimeoutException as exc:
                raise GitHubClientError(
                    f"GitHub API request timed out after {self.timeout_seconds}s."
                ) from exc
            except httpx.HTTPError as exc:
                raise GitHubClientError(f"GitHub network error ({type(exc).__name__}).") from exc
