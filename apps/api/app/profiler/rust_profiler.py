"""Rust PyO3 adapter implementing the ``RepoProfiler`` Protocol via ``pathfinder_core``."""

from collections import defaultdict
from typing import Mapping, Sequence

from app.native import load_rust_core
from app.profiler.protocol import RepoProfiler
from app.profiler.python_profiler import (
    PythonStaticProfiler,
    _extract_manifest_dependencies,
    _resolve_js_import,
    _resolve_python_import,
    detect_language,
    is_manifest_path,
)
from app.profiler.schemas import BlastRadiusReport, FileEntry, FileProfile, RepoBlueprint, SymbolInfo


class RustHybridProfiler:
    """Uses native Rust (rayon + petgraph + sha2) with zero-JSON PyO3 native types."""

    def __init__(self) -> None:
        core = load_rust_core()
        if core is None:
            raise RuntimeError("pathfinder_core Rust extension is not installed.")
        self._core = core

    @property
    def backend_name(self) -> str:
        return str(self._core.backend_info())

    def compute_tree_sha(self, file_shas: Mapping[str, str]) -> str:
        payload = file_shas if isinstance(file_shas, dict) else dict(file_shas)
        return str(self._core.compute_tree_sha_native(payload))

    def compute_blast_radius(
        self,
        reverse_import_graph: Mapping[str, Sequence[str]],
        seed_files: Sequence[str],
        *,
        max_depth: int = 3,
    ) -> BlastRadiusReport:
        graph_dict = (
            reverse_import_graph
            if isinstance(reverse_import_graph, dict)
            else {k: list(v) for k, v in reverse_import_graph.items()}
        )
        seeds_out, direct, transitive, depths = self._core.compute_blast_radius_native(
            graph_dict,
            list(seed_files),
            int(max_depth),
        )
        ordered_depths = dict(sorted(depths.items(), key=lambda kv: (kv[1], kv[0])))
        return BlastRadiusReport(
            seed_files=seeds_out,
            direct_dependents=direct,
            transitive_dependents=transitive,
            depths=ordered_depths,
        )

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
        languages: dict[str, int] = defaultdict(int)
        file_shas: dict[str, str] = {}
        files: list[str] = []
        manifests: list[str] = []

        for entry in sorted(tree_entries, key=lambda e: e.path):
            lang = entry.language if entry.language and entry.language != "other" else detect_language(entry.path)
            if lang != "other":
                languages[lang] += 1
            files.append(entry.path)
            file_shas[entry.path] = entry.sha
            if is_manifest_path(entry.path):
                manifests.append(entry.path)

        all_files_set = set(files)
        module_suffix_index: dict[str, list[str]] = defaultdict(list)
        for path in files:
            if not path.endswith(".py"):
                continue
            parts = path.split("/")
            for idx in range(len(parts)):
                module_suffix_index["/".join(parts[idx:])].append(path)

        dependencies: dict[str, list[str]] = {}
        for mpath in manifests:
            content = file_contents.get(mpath)
            if content is not None:
                parsed = _extract_manifest_dependencies(mpath, content)
                if parsed:
                    dependencies[mpath] = parsed

        supported = {"python", "typescript", "javascript", "rust"}
        batch_input: list[tuple[str, str, str, str]] = []
        for path in sorted(file_contents.keys()):
            if path not in all_files_set:
                continue
            lang = detect_language(path)
            if lang in supported:
                batch_input.append((path, file_shas.get(path, ""), lang, file_contents[path]))

        native_profiles = self._core.profile_files_native(batch_input)

        import_graph: dict[str, list[str]] = {}
        reverse_sets: dict[str, set[str]] = defaultdict(set)
        final_profiles: dict[str, FileProfile] = {}

        for path, sha, lang, line_count, raw_symbols, raw_imports, py_specs in native_profiles:
            internal_targets: set[str] = set()
            if lang == "python":
                for level, mod in py_specs:
                    resolved = _resolve_python_import(path, level, mod, all_files_set, module_suffix_index)
                    if resolved:
                        internal_targets.add(resolved)
            elif lang in {"typescript", "javascript"}:
                for spec in raw_imports:
                    resolved = _resolve_js_import(path, spec, all_files_set)
                    if resolved:
                        internal_targets.add(resolved)

            sorted_targets = sorted(internal_targets)
            if sorted_targets:
                import_graph[path] = sorted_targets
                for target in sorted_targets:
                    reverse_sets[target].add(path)

            final_profiles[path] = FileProfile(
                path=path,
                sha=sha,
                language=lang,
                line_count=line_count,
                symbols=[
                    SymbolInfo(name=name, kind=kind, line_start=line_start, line_end=line_end)
                    for name, kind, line_start, line_end in raw_symbols
                ],
                raw_imports=raw_imports,
                internal_imports=sorted_targets,
            )

        reverse_import_graph = {target: sorted(deps) for target, deps in sorted(reverse_sets.items())}
        tree_sha = self.compute_tree_sha(file_shas)

        return RepoBlueprint(
            repo_url=repo_url,
            owner=owner,
            repo=repo,
            default_branch=default_branch,
            commit_sha=commit_sha,
            tree_sha=tree_sha,
            is_private=is_private,
            tree_truncated=tree_truncated,
            profiler_backend=self.backend_name,
            cache_hit=False,
            total_files=len(files),
            profiled_files=len(final_profiles),
            languages=dict(sorted(languages.items(), key=lambda kv: (-kv[1], kv[0]))),
            manifests=sorted(manifests),
            dependencies=dict(sorted(dependencies.items())),
            files=files,
            file_shas=file_shas,
            file_profiles=final_profiles,
            import_graph=import_graph,
            reverse_import_graph=reverse_import_graph,
        )


def get_default_profiler() -> RepoProfiler:
    """Return the native Rust profiler when installed, else pure-Python fallback."""
    if load_rust_core() is not None:
        return RustHybridProfiler()
    return PythonStaticProfiler()
