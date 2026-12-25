"""SSRF-guarded TinyFish clients for live academic/web search (TinySearch) and batch Markdown fetch (TinyFetch)."""

import hashlib
from typing import Any, Sequence

from fastapi import HTTPException
import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.core.security import ValidatedUpload, validate_external_url


class TinySearchResult(BaseModel):
    """Normalized academic paper or web search result returned by TinySearch."""

    model_config = ConfigDict(frozen=True)

    title: str
    url: str
    snippet: str = ""
    source: str = "web"
    published_date: str | None = None
    authors: list[str] = Field(default_factory=list)


class TinySearchResponse(BaseModel):
    """Result envelope with graceful degradation telemetry."""

    model_config = ConfigDict(frozen=True)

    query: str
    category: str
    results: list[TinySearchResult] = Field(default_factory=list)
    degraded: bool = False
    error: str | None = None


class TinyFetchDocument(BaseModel):
    """Markdown document returned by TinyFetch for a single SSRF-validated URL."""

    model_config = ConfigDict(frozen=True)

    url: str
    title: str
    markdown: str
    sha256: str
    char_count: int
    ok: bool = True
    error: str | None = None

    def to_validated_upload(self, *, max_chars: int = 200_000) -> ValidatedUpload:
        """Adapt fetched Markdown into ``ValidatedUpload`` so HybridRAG indexes it identically to uploads."""
        text = self.markdown[:max_chars]
        content = text.encode("utf-8", errors="replace")
        safe_slug = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in self.title)[:48].strip("_")
        filename = f"web_{safe_slug or self.sha256[:10]}.txt"
        digest = hashlib.sha256(content).hexdigest()
        return ValidatedUpload(
            filename=filename,
            extension=".txt",
            size_bytes=len(content),
            sha256=digest,
            content=content,
        )


class TinyFetchResponse(BaseModel):
    """Batch fetch envelope tracking accepted documents and blocked/failed URLs."""

    model_config = ConfigDict(frozen=True)

    documents: list[TinyFetchDocument] = Field(default_factory=list)
    blocked_urls: list[str] = Field(default_factory=list)
    degraded: bool = False
    error: str | None = None


def _safe_https_urls(urls: Sequence[str], *, resolve_dns: bool) -> tuple[list[str], list[str]]:
    allowed: list[str] = []
    blocked: list[str] = []
    seen: set[str] = set()
    for raw in urls:
        candidate = (raw or "").strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        try:
            clean = validate_external_url(candidate, allow_http=False, resolve_dns=resolve_dns)
            allowed.append(clean)
        except HTTPException:
            blocked.append(candidate)
    return allowed, blocked


def _extract_search_items(payload: Any, *, default_source: str) -> list[TinySearchResult]:
    if isinstance(payload, dict):
        raw_items = payload.get("results") or payload.get("data") or payload.get("items") or []
    elif isinstance(payload, list):
        raw_items = payload
    else:
        raw_items = []

    parsed: list[TinySearchResult] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or item.get("link") or "").strip()
        if not url:
            continue
        title = str(item.get("title") or url).strip()
        snippet = str(
            item.get("snippet")
            or item.get("description")
            or item.get("summary")
            or item.get("text")
            or ""
        ).strip()
        raw_authors = item.get("authors")
        authors = [str(a) for a in raw_authors] if isinstance(raw_authors, list) else []
        published = item.get("published_date") or item.get("published") or item.get("date")
        parsed.append(
            TinySearchResult(
                title=title,
                url=url,
                snippet=snippet[:1200],
                source=str(item.get("source") or item.get("category") or default_source),
                published_date=str(published) if published else None,
                authors=authors,
            )
        )
    return parsed


def _extract_fetch_items(payload: Any, requested_urls: Sequence[str]) -> list[TinyFetchDocument]:
    if isinstance(payload, dict):
        if isinstance(payload.get("results"), list):
            raw_items = payload["results"]
        elif isinstance(payload.get("data"), list):
            raw_items = payload["data"]
        elif isinstance(payload.get("pages"), list):
            raw_items = payload["pages"]
        else:
            raw_items = [payload]
    elif isinstance(payload, list):
        raw_items = payload
    else:
        raw_items = []

    docs: list[TinyFetchDocument] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue
        fallback_url = requested_urls[idx] if idx < len(requested_urls) else ""
        url = str(item.get("url") or fallback_url).strip()
        if not url:
            continue
        raw_md = (
            item.get("markdown")
            or item.get("text")
            or item.get("content")
            or item.get("body")
            or ""
        )
        markdown = str(raw_md).strip()
        title = str(item.get("title") or url).strip()
        err = item.get("error")
        ok = bool(markdown) and not err
        digest = hashlib.sha256(markdown.encode("utf-8", errors="replace")).hexdigest()
        docs.append(
            TinyFetchDocument(
                url=url,
                title=title,
                markdown=markdown,
                sha256=digest,
                char_count=len(markdown),
                ok=ok,
                error=str(err) if err else (None if ok else "Empty page content returned."),
            )
        )
    return docs


class TinySearchClient:
    """Async client for ``GET https://api.search.tinyfish.ai`` with graceful degradation."""

    def __init__(
        self,
        settings: Settings,
        *,
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = settings.tinyfish_api_key.strip()
        self.search_url = settings.tinyfish_search_url.strip() or "https://api.search.tinyfish.ai"
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    async def search(
        self,
        query: str,
        *,
        category: str = "research_paper",
        max_results: int = 8,
    ) -> TinySearchResponse:
        clean_query = query.strip()
        if not clean_query:
            return TinySearchResponse(query="", category=category, results=[])
        if not self.api_key:
            return TinySearchResponse(
                query=clean_query,
                category=category,
                degraded=True,
                error="TINYFISH_API_KEY is not configured.",
            )

        headers = {
            "X-API-Key": self.api_key,
            "Accept": "application/json",
            "User-Agent": "PathFinder-2.0",
        }
        params: dict[str, Any] = {
            "query": clean_query,
            "num_results": max(1, min(max_results, 20)),
        }
        if category:
            params["category"] = category

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                resp = await client.get(self.search_url, headers=headers, params=params)
                if resp.status_code >= 400:
                    return TinySearchResponse(
                        query=clean_query,
                        category=category,
                        degraded=True,
                        error=f"TinySearch returned HTTP {resp.status_code}.",
                    )
                results = _extract_search_items(resp.json(), default_source=category)[:max_results]
                return TinySearchResponse(
                    query=clean_query,
                    category=category,
                    results=results,
                )
        except httpx.TimeoutException:
            return TinySearchResponse(
                query=clean_query,
                category=category,
                degraded=True,
                error=f"TinySearch timed out after {self.timeout_seconds}s.",
            )
        except Exception as exc:
            return TinySearchResponse(
                query=clean_query,
                category=category,
                degraded=True,
                error=f"TinySearch error ({type(exc).__name__}).",
            )


class TinyFetchClient:
    """Async SSRF-guarded client for ``POST https://api.fetch.tinyfish.ai``."""

    def __init__(
        self,
        settings: Settings,
        *,
        timeout_seconds: float = 25.0,
        resolve_dns: bool = True,
        max_urls: int = 5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = settings.tinyfish_api_key.strip()
        self.fetch_url = settings.tinyfish_fetch_url.strip() or "https://api.fetch.tinyfish.ai"
        self.timeout_seconds = timeout_seconds
        self.resolve_dns = resolve_dns
        self.max_urls = max_urls
        self.transport = transport

    async def fetch_urls(self, urls: Sequence[str]) -> TinyFetchResponse:
        allowed_urls, blocked_urls = _safe_https_urls(urls, resolve_dns=self.resolve_dns)
        allowed_urls = allowed_urls[: self.max_urls]

        if not allowed_urls:
            return TinyFetchResponse(
                documents=[],
                blocked_urls=blocked_urls,
                degraded=bool(blocked_urls and not urls),
                error="All target URLs were blocked by SSRF policy." if blocked_urls else None,
            )

        if not self.api_key:
            return TinyFetchResponse(
                documents=[],
                blocked_urls=blocked_urls,
                degraded=True,
                error="TINYFISH_API_KEY is not configured.",
            )

        headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "PathFinder-2.0",
        }
        body = {
            "urls": allowed_urls,
            "format": "markdown",
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                resp = await client.post(self.fetch_url, headers=headers, json=body)
                if resp.status_code >= 400:
                    return TinyFetchResponse(
                        documents=[],
                        blocked_urls=blocked_urls,
                        degraded=True,
                        error=f"TinyFetch returned HTTP {resp.status_code}.",
                    )
                docs = _extract_fetch_items(resp.json(), allowed_urls)
                return TinyFetchResponse(documents=docs, blocked_urls=blocked_urls)
        except httpx.TimeoutException:
            return TinyFetchResponse(
                documents=[],
                blocked_urls=blocked_urls,
                degraded=True,
                error=f"TinyFetch timed out after {self.timeout_seconds}s.",
            )
        except Exception as exc:
            return TinyFetchResponse(
                documents=[],
                blocked_urls=blocked_urls,
                degraded=True,
                error=f"TinyFetch error ({type(exc).__name__}).",
            )
