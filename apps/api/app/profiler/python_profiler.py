"""Pure-Python RepoProfiler using stdlib ``ast``, ``tomllib``, and lightweight JS/TS scanning.

Implements the ``RepoProfiler`` Protocol cleanly so Milestone 5 can swap in the native
Rust PyO3 crate (``tree-sitter`` + ``petgraph`` + ``rayon``) behind the same contract.
"""

import ast
from collections import defaultdict
import json
from pathlib import PurePosixPath
import re
import tomllib
from typing import Mapping, Sequence

from app.profiler.protocol import compute_tree_sha
from app.profiler.schemas import FileEntry, FileProfile, RepoBlueprint, SymbolInfo

EXTENSION_TO_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".kt": "kotlin",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".sql": "sql",
    ".md": "markdown",
    ".json": "json",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
}

MANIFEST_FILENAMES = {
    "pyproject.toml",
    "requirements.txt",
    "package.json",
    "cargo.toml",
    "go.mod",
}

_JS_IMPORT_RE = re.compile(
    r"""(?:import\s+(?:[\s\S]*?\s+from\s+)?|export\s+(?:[\s\S]*?\s+from\s+)?|require\s*\(\s*)["']([^"']+)["']"""
)
_JS_CLASS_RE = re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:abstract\s+)?class\s+([A-Za-z_$][A-Za-z0-9_$]*)", re.M)
_JS_FUNC_RE = re.compile(
    r"^\s*(?:export\s+(?:default\s+)?)?(async\s+)?function\s+([A-Za-z_$][A-Za-z0-9_$]*)", re.M
)
_JS_CONST_FN_RE = re.compile(
    r"^\s*(?:export\s+)?const\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>",
    re.M,
)
_JS_INTERFACE_RE = re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_$][A-Za-z0-9_$]*)", re.M)
_JS_TYPE_RE = re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=", re.M)
_REQ_NAME_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")


def detect_language(path: str) -> str:
    """Infer normalized language label from a POSIX file path."""
    suffix = PurePosixPath(path).suffix.lower()
    return EXTENSION_TO_LANGUAGE.get(suffix, "other")


def is_manifest_path(path: str) -> bool:
    """Return True if the file is a recognized dependency manifest."""
    name = PurePosixPath(path).name.lower()
    if name in MANIFEST_FILENAMES:
        return True
    return name.startswith("requirements") and name.endswith(".txt")


def _extract_manifest_dependencies(path: str, content: str) -> list[str]:
    name = PurePosixPath(path).name.lower()
    deps: list[str] = []

    if name == "package.json":
        try:
            data = json.loads(content)
            for section in ("dependencies", "devDependencies", "peerDependencies"):
                block = data.get(section)
                if isinstance(block, dict):
                    deps.extend(str(k) for k in block.keys())
        except Exception:
            return []
    elif name == "pyproject.toml":
        try:
            data = tomllib.loads(content)
            proj_deps = (data.get("project") or {}).get("dependencies") or []
            for spec in proj_deps:
                m = _REQ_NAME_RE.match(str(spec).strip())
                if m:
                    deps.append(m.group(1))
            opt_deps = (data.get("project") or {}).get("optional-dependencies") or {}
            if isinstance(opt_deps, dict):
                for group_specs in opt_deps.values():
                    for spec in group_specs or []:
                        m = _REQ_NAME_RE.match(str(spec).strip())
                        if m:
                            deps.append(m.group(1))
            poetry_deps = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
            if isinstance(poetry_deps, dict):
                deps.extend(str(k) for k in poetry_deps.keys() if str(k).lower() != "python")
        except Exception:
            return []
    elif name == "cargo.toml":
        try:
            data = tomllib.loads(content)
            for section in ("dependencies", "dev-dependencies"):
                block = data.get(section)
                if isinstance(block, dict):
                    deps.extend(str(k) for k in block.keys())
        except Exception:
            return []
    elif name.startswith("requirements") and name.endswith(".txt"):
        for raw in content.splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            m = _REQ_NAME_RE.match(line)
            if m:
                deps.append(m.group(1))
    elif name == "go.mod":
        in_require = False
        for raw in content.splitlines():
            line = raw.split("//", 1)[0].strip()
            if line == "require (":
                in_require = True
                continue
            if in_require and line == ")":
                in_require = False
                continue
            if line.startswith("require ") and "(" not in line:
                parts = line.split()
                if len(parts) >= 2:
                    deps.append(parts[1])
            elif in_require and line:
                parts = line.split()
                if parts:
                    deps.append(parts[0])

    # Deduplicate while preserving deterministic sorted order.
    return sorted({d for d in deps if d})


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _profile_python_file(path: str, sha: str, content: str) -> tuple[FileProfile, list[tuple[int, str]]]:
    """Parse a Python source file using stdlib ``ast``. Returns profile + ``(level, module)`` imports."""
    line_count = len(content.splitlines())
    symbols: list[SymbolInfo] = []
    raw_imports: list[str] = []
    import_specs: list[tuple[int, str]] = []

    try:
        tree = ast.parse(content, filename=path)
    except SyntaxError:
        return (
            FileProfile(path=path, sha=sha, language="python", line_count=line_count),
            import_specs,
        )

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="class",
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", None),
                )
            )
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append(
                        SymbolInfo(
                            name=f"{node.name}.{child.name}",
                            kind="method",
                            line_start=child.lineno,
                            line_end=getattr(child, "end_lineno", None),
                        )
                    )
        elif isinstance(node, ast.AsyncFunctionDef):
            symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="async_function",
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", None),
                )
            )
        elif isinstance(node, ast.FunctionDef):
            symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="function",
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", None),
                )
            )

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                raw_imports.append(alias.name)
                import_specs.append((0, alias.name))
        elif isinstance(node, ast.ImportFrom):
            dots = "." * node.level
            mod = node.module or ""
            raw_imports.append(f"{dots}{mod}" if mod else dots)
            import_specs.append((node.level, mod))
            # Also record submodule imports like `from app.core import config`.
            for alias in node.names:
                if alias.name == "*":
                    continue
                candidate = f"{mod}.{alias.name}" if mod else alias.name
                import_specs.append((node.level, candidate))

    return (
        FileProfile(
            path=path,
            sha=sha,
            language="python",
            line_count=line_count,
            symbols=symbols,
            raw_imports=sorted(set(raw_imports)),
        ),
        import_specs,
    )


def _profile_js_ts_file(path: str, sha: str, language: str, content: str) -> FileProfile:
    """Lightweight regex-based symbol and import extractor for JS/TS files."""
    line_count = len(content.splitlines())
    symbols: list[SymbolInfo] = []

    for match in _JS_CLASS_RE.finditer(content):
        symbols.append(SymbolInfo(name=match.group(1), kind="class", line_start=_line_of(content, match.start())))
    for match in _JS_INTERFACE_RE.finditer(content):
        symbols.append(
            SymbolInfo(name=match.group(1), kind="interface", line_start=_line_of(content, match.start()))
        )
    for match in _JS_TYPE_RE.finditer(content):
        symbols.append(SymbolInfo(name=match.group(1), kind="type", line_start=_line_of(content, match.start())))
    for match in _JS_FUNC_RE.finditer(content):
        kind = "async_function" if match.group(1) else "function"
        symbols.append(SymbolInfo(name=match.group(2), kind=kind, line_start=_line_of(content, match.start())))
    for match in _JS_CONST_FN_RE.finditer(content):
        kind = "async_function" if match.group(2) else "function"
        symbols.append(SymbolInfo(name=match.group(1), kind=kind, line_start=_line_of(content, match.start())))

    symbols.sort(key=lambda s: (s.line_start, s.name))
    raw_imports = sorted({m.group(1).strip() for m in _JS_IMPORT_RE.finditer(content) if m.group(1).strip()})

    return FileProfile(
        path=path,
        sha=sha,
        language=language,
        line_count=line_count,
        symbols=symbols,
        raw_imports=raw_imports,
    )


def _normalize_posix(base_dir: PurePosixPath, rel_target: str) -> str:
    combined = (base_dir / rel_target).as_posix() if str(base_dir) != "." else rel_target
    parts: list[str] = []
    for part in combined.split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/".join(parts)


def _resolve_python_import(
    source_path: str,
    level: int,
    module: str,
    all_files_set: set[str],
    module_suffix_index: dict[str, list[str]],
) -> str | None:
    if level > 0:
        parent = PurePosixPath(source_path).parent
        for _ in range(level - 1):
            parent = parent.parent
        rel_parts = module.replace(".", "/") if module else ""
        candidates = []
        if rel_parts:
            candidates.extend(
                [
                    _normalize_posix(parent, f"{rel_parts}.py"),
                    _normalize_posix(parent, f"{rel_parts}/__init__.py"),
                ]
            )
        else:
            candidates.append(_normalize_posix(parent, "__init__.py"))
        for cand in candidates:
            if cand in all_files_set and cand != source_path:
                return cand
        return None

    if not module:
        return None
    rel_path = module.replace(".", "/")
    for suffix in (f"{rel_path}.py", f"{rel_path}/__init__.py"):
        if suffix in all_files_set and suffix != source_path:
            return suffix
        matches = module_suffix_index.get(suffix)
        if matches:
            # Prefer a match sharing the longest directory prefix with source_path (monorepo-friendly).
            src_parts = source_path.split("/")
            best = max(
                (m for m in matches if m != source_path),
                key=lambda cand: sum(
                    1 for a, b in zip(src_parts, cand.split("/")) if a == b
                ),
                default=None,
            )
            if best:
                return best
    return None


def _resolve_js_import(source_path: str, specifier: str, all_files_set: set[str]) -> str | None:
    if not specifier.startswith("."):
        if specifier.startswith("@/"):
            rel = specifier[2:]
            for base in ("src", "app", "."):
                prefix = f"{base}/{rel}" if base != "." else rel
                for ext in (".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js"):
                    cand = _normalize_posix(PurePosixPath("."), f"{prefix}{ext}")
                    if cand in all_files_set and cand != source_path:
                        return cand
        return None

    parent = PurePosixPath(source_path).parent
    raw = _normalize_posix(parent, specifier)
    if raw in all_files_set and raw != source_path:
        return raw
    for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", "/index.ts", "/index.tsx", "/index.js"):
        cand = f"{raw}{ext}"
        if cand in all_files_set and cand != source_path:
            return cand
    return None


class PythonStaticProfiler:
    """Deterministic Python + JS/TS repository profiler (no LLM tokens, no native deps)."""

    @property
    def backend_name(self) -> str:
        return "python-ast-v1"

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
        # Suffix index allows resolving `from app.core import config` inside monorepos like `apps/api/app/core/config.py`.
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

        raw_profiles: dict[str, FileProfile] = {}
        py_import_specs: dict[str, list[tuple[int, str]]] = {}

        for path in sorted(file_contents.keys()):
            if path not in all_files_set:
                continue
            content = file_contents[path]
            sha = file_shas.get(path, "")
            lang = detect_language(path)
            if lang == "python":
                profile, specs = _profile_python_file(path, sha, content)
                raw_profiles[path] = profile
                py_import_specs[path] = specs
            elif lang in {"typescript", "javascript"}:
                raw_profiles[path] = _profile_js_ts_file(path, sha, lang, content)

        import_graph: dict[str, list[str]] = {}
        reverse_sets: dict[str, set[str]] = defaultdict(set)
        final_profiles: dict[str, FileProfile] = {}

        for path, profile in sorted(raw_profiles.items()):
            internal_targets: set[str] = set()
            if profile.language == "python":
                for level, mod in py_import_specs.get(path, ()):
                    resolved = _resolve_python_import(path, level, mod, all_files_set, module_suffix_index)
                    if resolved:
                        internal_targets.add(resolved)
            elif profile.language in {"typescript", "javascript"}:
                for spec in profile.raw_imports:
                    resolved = _resolve_js_import(path, spec, all_files_set)
                    if resolved:
                        internal_targets.add(resolved)

            sorted_targets = sorted(internal_targets)
            if sorted_targets:
                import_graph[path] = sorted_targets
                for target in sorted_targets:
                    reverse_sets[target].add(path)

            final_profiles[path] = profile.model_copy(update={"internal_imports": sorted_targets})

        reverse_import_graph = {target: sorted(deps) for target, deps in sorted(reverse_sets.items())}
        tree_sha = compute_tree_sha(file_shas)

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
