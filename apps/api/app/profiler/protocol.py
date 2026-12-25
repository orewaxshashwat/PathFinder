"""RepoProfiler Protocol and pure graph/hash helpers shared by Python and future Rust backends."""

from collections import deque
import hashlib
from typing import Mapping, Protocol, Sequence, runtime_checkable

from app.profiler.schemas import BlastRadiusReport, FileEntry, RepoBlueprint


@runtime_checkable
class RepoProfiler(Protocol):
    """Strategy interface implemented by Python AST profiler today and Rust PyO3 in Milestone 5."""

    @property
    def backend_name(self) -> str:
        """Identifier recorded on RepoBlueprint for benchmarking and telemetry."""
        ...

    def profile_repository(
        self,
        *,
        repo_url: str,
        owner: str,
        repo: str,
        default_branch: str,
        commit_sha: str,
        is_private: bool,
        tree_entries: Sequence[FileEntry],
        file_contents: Mapping[str, str],
        tree_truncated: bool = False,
    ) -> RepoBlueprint:
        """Build a deterministic RepoBlueprint from fetched file metadata and source text."""
        ...


def compute_tree_sha(file_shas: Mapping[str, str]) -> str:
    """Compute a deterministic SHA-256 fingerprint over sorted ``(path, blob_sha)`` pairs."""
    hasher = hashlib.sha256()
    for path in sorted(file_shas.keys()):
        hasher.update(path.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(file_shas[path].encode("utf-8"))
        hasher.update(b"\n")
    return hasher.hexdigest()


def compute_blast_radius(
    reverse_import_graph: Mapping[str, Sequence[str]],
    seed_files: Sequence[str],
    *,
    max_depth: int = 3,
) -> BlastRadiusReport:
    """Iterative BFS over the inverted import graph to find directly and transitively affected files."""
    depths: dict[str, int] = {}
    queue: deque[tuple[str, int]] = deque()
    unique_seeds = sorted(set(seed_files))

    for seed in unique_seeds:
        depths[seed] = 0
        queue.append((seed, 0))

    direct: set[str] = set()
    transitive: set[str] = set()

    while queue:
        current, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for dependent in reverse_import_graph.get(current, ()):
            if dependent in depths:
                continue
            next_depth = depth + 1
            depths[dependent] = next_depth
            if next_depth == 1:
                direct.add(dependent)
            else:
                transitive.add(dependent)
            queue.append((dependent, next_depth))

    return BlastRadiusReport(
        seed_files=unique_seeds,
        direct_dependents=sorted(direct),
        transitive_dependents=sorted(transitive),
        depths=dict(sorted(depths.items(), key=lambda kv: (kv[1], kv[0]))),
    )
