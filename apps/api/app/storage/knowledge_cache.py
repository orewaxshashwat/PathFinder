"""Verified-Only Public Knowledge Cache behind a swappable ``KnowledgeMatcher`` Protocol.

Milestone 5 swaps the pure-Python ``PythonKnowledgeMatcher`` with a native Rust PyO3
extension for parallel fuzzy scoring and high-speed blob-SHA tree delta diffing.
"""

from dataclasses import dataclass
import hashlib
import re
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

from app.profiler.schemas import RepoBlueprint
from app.schemas.deliverables import KnowledgeCacheDecision, RepoDelta
from app.storage.sqlite import SQLiteStore
from app.verifiers.grounding import CACHE_SCORE_THRESHOLD

_QUERY_TOK_RE = re.compile(r"[a-z0-9]+")
_QUERY_STOPWORDS = {"the", "and", "for", "with", "this", "that", "from", "about", "how", "what", "can", "into"}


def normalize_query(query: str) -> str:
    """Canonical lowercase alphanumeric token string used for deterministic cache keying."""
    return " ".join(_QUERY_TOK_RE.findall(query.lower()))


def query_tokens(query: str) -> set[str]:
    return {t for t in _QUERY_TOK_RE.findall(query.lower()) if len(t) >= 2 and t not in _QUERY_STOPWORDS}


def jaccard_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a and not tokens_b:
        return 1.0
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def build_cache_key(
    *,
    mode: str,
    normalized_query: str,
    repo_urls: Sequence[str],
    doc_hashes: Sequence[str],
) -> str:
    hasher = hashlib.sha256()
    hasher.update(f"{mode}|{normalized_query}|".encode("utf-8"))
    hasher.update(",".join(sorted(set(repo_urls))).encode("utf-8"))
    hasher.update(b"|")
    hasher.update(",".join(sorted(set(doc_hashes))).encode("utf-8"))
    return hasher.hexdigest()[:32]


def compute_repo_delta(
    *,
    repo_url: str,
    old_commit_sha: str,
    new_commit_sha: str,
    old_file_shas: Mapping[str, str],
    new_file_shas: Mapping[str, str],
) -> RepoDelta:
    """Compute exact added/modified/removed files using Git blob SHAs (0 extra API calls)."""
    old_keys = set(old_file_shas.keys())
    new_keys = set(new_file_shas.keys())

    added = sorted(new_keys - old_keys)
    removed = sorted(old_keys - new_keys)
    modified = sorted(p for p in (old_keys & new_keys) if old_file_shas[p] != new_file_shas[p])
    has_changes = bool(added or removed or modified or old_commit_sha != new_commit_sha)

    return RepoDelta(
        repo_url=repo_url,
        old_commit_sha=old_commit_sha,
        new_commit_sha=new_commit_sha,
        added_files=added,
        modified_files=modified,
        removed_files=removed,
        has_changes=has_changes,
    )


@dataclass(slots=True)
class KnowledgeMatchResult:
    """Decision paired with the matched cached entry payload (when HIT_EXACT or HIT_REFINE)."""

    decision: KnowledgeCacheDecision
    entry: dict[str, Any] | None = None


@runtime_checkable
class KnowledgeMatcher(Protocol):
    """Strategy interface implemented in Python today and Rust PyO3 in Milestone 5."""

    @property
    def backend_name(self) -> str: ...

    def match(
        self,
        *,
        mode: str,
        query: str,
        repo_blueprints: Sequence[RepoBlueprint],
        doc_hashes: Sequence[str],
        candidates: Sequence[Mapping[str, Any]],
    ) -> KnowledgeMatchResult: ...


class PythonKnowledgeMatcher:
    """Deterministic Jaccard + repo/doc overlap matcher with blob-SHA delta diffing."""

    EXACT_QUERY_THRESHOLD = 0.85
    REFINE_QUERY_THRESHOLD = 0.45

    @property
    def backend_name(self) -> str:
        return "python-jaccard-v1"

    def match(
        self,
        *,
        mode: str,
        query: str,
        repo_blueprints: Sequence[RepoBlueprint],
        doc_hashes: Sequence[str],
        candidates: Sequence[Mapping[str, Any]],
    ) -> KnowledgeMatchResult:
        if not candidates:
            return KnowledgeMatchResult(
                decision=KnowledgeCacheDecision(status="MISS", reason="No verified public cache entries yet.")
            )

        norm_q = normalize_query(query)
        q_toks = query_tokens(query)
        current_repo_urls = sorted({bp.repo_url for bp in repo_blueprints})
        current_commit_shas = {bp.repo_url: bp.commit_sha for bp in repo_blueprints}
        current_file_shas = {bp.repo_url: bp.file_shas for bp in repo_blueprints}
        current_doc_set = set(doc_hashes)

        best_refine: tuple[float, dict[str, Any], list[RepoDelta], str] | None = None

        for raw in candidates:
            entry = dict(raw)
            cand_repos = set(entry.get("repo_urls") or [])
            cand_commits = dict(entry.get("commit_shas") or {})
            cand_file_shas = dict(entry.get("file_shas") or {})
            cand_docs = set(entry.get("doc_hashes") or [])
            cand_norm_q = str(entry.get("normalized_query") or "")
            cand_q_toks = query_tokens(str(entry.get("query_text") or cand_norm_q))

            sim = 1.0 if (norm_q and norm_q == cand_norm_q) else jaccard_similarity(q_toks, cand_q_toks)
            same_repos = cand_repos == set(current_repo_urls)
            same_docs = cand_docs == current_doc_set
            repo_overlap = bool(cand_repos & set(current_repo_urls))
            doc_overlap = bool(cand_docs & current_doc_set)

            deltas: list[RepoDelta] = []
            for rurl in current_repo_urls:
                if rurl in cand_commits or rurl in cand_file_shas:
                    delta = compute_repo_delta(
                        repo_url=rurl,
                        old_commit_sha=str(cand_commits.get(rurl) or ""),
                        new_commit_sha=current_commit_shas[rurl],
                        old_file_shas=cand_file_shas.get(rurl) or {},
                        new_file_shas=current_file_shas[rurl],
                    )
                    deltas.append(delta)

            any_repo_changed = any(d.has_changes for d in deltas)

            # Tier 1: Exact hit — same sources, unchanged commit SHAs, and near-identical query.
            if (
                same_repos
                and same_docs
                and not any_repo_changed
                and sim >= self.EXACT_QUERY_THRESHOLD
            ):
                return KnowledgeMatchResult(
                    decision=KnowledgeCacheDecision(
                        status="HIT_EXACT",
                        cache_key=str(entry["cache_key"]),
                        similarity_score=round(sim, 4),
                        matched_query=str(entry.get("query_text") or ""),
                        repo_deltas=deltas,
                        reason="Verified public match with identical sources and commit SHAs.",
                    ),
                    entry=entry,
                )

            # Tier 2: Refine hit — overlapping repo/docs (e.g. newer commit!) or strong query overlap.
            qualifies_refine = (
                (repo_overlap and sim >= 0.30)
                or (doc_overlap and sim >= 0.35)
                or (not current_repo_urls and not current_doc_set and sim >= self.REFINE_QUERY_THRESHOLD)
            )
            if qualifies_refine:
                rank_score = sim + (0.25 if repo_overlap else 0.0) + (0.20 if doc_overlap else 0.0)
                reason = (
                    "Repository commit changed since cached synthesis; refining with blob-SHA delta."
                    if any_repo_changed
                    else "Similar verified public research found; refining prior answer with fresh evidence."
                )
                if best_refine is None or rank_score > best_refine[0]:
                    best_refine = (rank_score, entry, deltas, reason)

        if best_refine is not None:
            _, entry, deltas, reason = best_refine
            sim = jaccard_similarity(q_toks, query_tokens(str(entry.get("query_text") or "")))
            return KnowledgeMatchResult(
                decision=KnowledgeCacheDecision(
                    status="HIT_REFINE",
                    cache_key=str(entry["cache_key"]),
                    similarity_score=round(sim, 4),
                    matched_query=str(entry.get("query_text") or ""),
                    repo_deltas=deltas,
                    reason=reason,
                ),
                entry=entry,
            )

        return KnowledgeMatchResult(
            decision=KnowledgeCacheDecision(
                status="MISS",
                reason="No sufficiently similar verified public entry matched.",
            )
        )


class KnowledgeCacheService:
    """High-level privacy- and quality-gated facade over SQLite + KnowledgeMatcher."""

    def __init__(
        self,
        sqlite: SQLiteStore,
        *,
        matcher: KnowledgeMatcher | None = None,
        min_grounding_score: float = CACHE_SCORE_THRESHOLD,
        max_candidates: int = 1000,
    ) -> None:
        self.sqlite = sqlite
        self.matcher: KnowledgeMatcher = matcher or PythonKnowledgeMatcher()
        self.min_grounding_score = min_grounding_score
        self.max_candidates = max_candidates
        self._index_cache: dict[str, tuple[tuple[int, str], Any]] = {}

    def invalidate_index(self, mode: str | None = None) -> None:
        if mode is None:
            self._index_cache.clear()
        else:
            self._index_cache.pop(mode, None)

    def lookup(
        self,
        *,
        mode: str,
        query: str,
        repo_blueprints: Sequence[RepoBlueprint],
        doc_hashes: Sequence[str],
        is_private: bool,
        force_refresh: bool = False,
    ) -> KnowledgeMatchResult:
        """Look up a verified public match. Never reads shared cache for private runs."""
        any_private = bool(is_private or any(bp.is_private for bp in repo_blueprints))
        if any_private:
            return KnowledgeMatchResult(
                decision=KnowledgeCacheDecision(
                    status="BYPASSED_PRIVATE",
                    reason="Private repository detected; shared Knowledge Cache strictly bypassed.",
                )
            )
        if force_refresh:
            return KnowledgeMatchResult(
                decision=KnowledgeCacheDecision(
                    status="BYPASSED_FORCE_REFRESH",
                    reason="Caller requested force_refresh=true.",
                )
            )

        # Fast path: persistent versioned RustKnowledgeIndex + metadata-only SQLite scan.
        build_index = getattr(self.matcher, "build_index", None)
        match_with_index = getattr(self.matcher, "match_with_index", None)
        if callable(build_index) and callable(match_with_index):
            sig = self.sqlite.public_knowledge_signature(mode=mode)
            if sig[0] == 0:
                return KnowledgeMatchResult(
                    decision=KnowledgeCacheDecision(
                        status="MISS",
                        reason="No verified public cache entries yet.",
                    )
                )
            cached = self._index_cache.get(mode)
            if cached is None or cached[0] != sig:
                meta_rows = self.sqlite.list_public_knowledge_index_rows(
                    mode=mode, limit=self.max_candidates
                )
                index = build_index(meta_rows)
                self._index_cache[mode] = (sig, index)
            else:
                index = cached[1]
            res = match_with_index(
                index=index,
                query=query,
                repo_blueprints=repo_blueprints,
                doc_hashes=doc_hashes,
            )
            if res.decision.cache_key is not None:
                entry = self.sqlite.get_public_knowledge_entry(res.decision.cache_key)
                return KnowledgeMatchResult(decision=res.decision, entry=entry)
            return res

        candidates = self.sqlite.list_public_knowledge_entries(mode=mode, limit=self.max_candidates)
        return self.matcher.match(
            mode=mode,
            query=query,
            repo_blueprints=repo_blueprints,
            doc_hashes=doc_hashes,
            candidates=candidates,
        )

    def maybe_store(
        self,
        *,
        mode: str,
        query: str,
        repo_blueprints: Sequence[RepoBlueprint],
        doc_hashes: Sequence[str],
        is_private: bool,
        degraded: bool,
        grounding_score: float,
        deliverable: dict[str, Any],
        markdown_report: str,
    ) -> str | None:
        """Persist a verified public synthesis if and only if all privacy and quality gates pass."""
        any_private = bool(is_private or any(bp.is_private for bp in repo_blueprints))
        if any_private or degraded or grounding_score < self.min_grounding_score:
            return None

        repo_urls = sorted({bp.repo_url for bp in repo_blueprints})
        commit_shas = {bp.repo_url: bp.commit_sha for bp in repo_blueprints}
        file_shas = {bp.repo_url: bp.file_shas for bp in repo_blueprints}
        norm_q = normalize_query(query)
        cache_key = build_cache_key(
            mode=mode,
            normalized_query=norm_q,
            repo_urls=repo_urls,
            doc_hashes=doc_hashes,
        )
        self.sqlite.upsert_public_knowledge_entry(
            cache_key=cache_key,
            mode=mode,
            normalized_query=norm_q,
            query_text=query,
            repo_urls=repo_urls,
            commit_shas=commit_shas,
            file_shas=file_shas,
            doc_hashes=list(doc_hashes),
            grounding_score=grounding_score,
            deliverable=deliverable,
            markdown_report=markdown_report,
            is_private=False,
        )
        self.invalidate_index(mode)
        return cache_key
