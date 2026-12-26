"""Rust PyO3 adapter implementing the ``KnowledgeMatcher`` Protocol via ``pathfinder_core``."""

from typing import Any, Mapping, Sequence

from app.native import load_rust_core
from app.profiler.schemas import RepoBlueprint
from app.schemas.deliverables import KnowledgeCacheDecision, RepoDelta
from app.storage.knowledge_cache import (
    KnowledgeMatcher,
    KnowledgeMatchResult,
    PythonKnowledgeMatcher,
)


def _to_candidate_tuples(candidates: Sequence[Mapping[str, Any]]) -> list[tuple[Any, ...]]:
    return [
        (
            str(c.get("cache_key") or ""),
            str(c.get("normalized_query") or ""),
            str(c.get("query_text") or ""),
            list(c.get("repo_urls") or ()),
            dict(c.get("commit_shas") or {}),
            dict(c.get("file_shas") or {}),
            list(c.get("doc_hashes") or ()),
        )
        for c in candidates
    ]


def _decision_from_native(raw: tuple[Any, ...]) -> KnowledgeCacheDecision:
    status, cache_key, sim, matched_query, raw_deltas, reason = raw
    deltas = [
        RepoDelta(
            repo_url=rurl,
            old_commit_sha=old_c,
            new_commit_sha=new_c,
            added_files=added,
            modified_files=modified,
            removed_files=removed,
            has_changes=has_changes,
        )
        for rurl, old_c, new_c, added, modified, removed, has_changes in raw_deltas
    ]
    return KnowledgeCacheDecision(
        status=status,
        cache_key=cache_key,
        similarity_score=sim,
        matched_query=matched_query,
        repo_deltas=deltas,
        reason=reason,
    )


class RustKnowledgeMatcher:
    """Parallel rayon-powered Knowledge Cache matcher + SHA-256 delta differ."""

    def __init__(self) -> None:
        core = load_rust_core()
        if core is None:
            raise RuntimeError("pathfinder_core Rust extension is not installed.")
        self._core = core

    @property
    def backend_name(self) -> str:
        return str(self._core.backend_info())

    def build_index(self, candidates: Sequence[Mapping[str, Any]]) -> Any:
        """Compile a persistent native RustKnowledgeIndex (pre-tokenized, zero per-query JSON)."""
        return self._core.RustKnowledgeIndex.from_native(_to_candidate_tuples(candidates))

    def match_with_index(
        self,
        *,
        index: Any,
        query: str,
        repo_blueprints: Sequence[RepoBlueprint],
        doc_hashes: Sequence[str],
        candidates_by_key: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> KnowledgeMatchResult:
        if index.len() == 0:
            return KnowledgeMatchResult(
                decision=KnowledgeCacheDecision(status="MISS", reason="No verified public cache entries yet.")
            )
        repos = [(bp.repo_url, bp.commit_sha, bp.file_shas) for bp in repo_blueprints]
        decision = _decision_from_native(index.query_native(query, repos, list(doc_hashes)))
        matched_entry = (
            dict(candidates_by_key[decision.cache_key])
            if candidates_by_key and decision.cache_key in candidates_by_key
            else None
        )
        return KnowledgeMatchResult(decision=decision, entry=matched_entry)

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

        repos = [(bp.repo_url, bp.commit_sha, bp.file_shas) for bp in repo_blueprints]
        cand_list = candidates if isinstance(candidates, list) else list(candidates)
        raw = self._core.match_knowledge_cache_dicts(
            query,
            repos,
            list(doc_hashes),
            cand_list,
        )
        decision = _decision_from_native(raw)
        matched_entry: dict[str, Any] | None = None
        if decision.cache_key is not None:
            for c in cand_list:
                if str(c.get("cache_key") or "") == decision.cache_key:
                    matched_entry = dict(c)
                    break
        return KnowledgeMatchResult(decision=decision, entry=matched_entry)


def get_default_knowledge_matcher() -> KnowledgeMatcher:
    """Return the native Rust matcher when installed, else pure-Python fallback."""
    if load_rust_core() is not None:
        return RustKnowledgeMatcher()
    return PythonKnowledgeMatcher()
