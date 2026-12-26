use ignore::WalkBuilder;
use petgraph::graph::NodeIndex;
use petgraph::visit::EdgeRef;
use petgraph::Graph;
use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet, VecDeque};
use std::path::Path;

#[derive(Debug, Clone, Serialize)]
pub struct SymbolInfo {
    pub name: String,
    pub kind: String,
    pub line_start: usize,
    pub line_end: Option<usize>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct SourceFileInput {
    pub path: String,
    #[serde(default)]
    pub sha: String,
    pub language: String,
    pub content: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct PyImportSpec {
    pub level: usize,
    pub module: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct FileProfileOut {
    pub path: String,
    pub sha: String,
    pub language: String,
    pub line_count: usize,
    pub symbols: Vec<SymbolInfo>,
    pub raw_imports: Vec<String>,
    pub py_import_specs: Vec<PyImportSpec>,
}

#[derive(Debug, Clone, Serialize)]
pub struct BlastRadiusOut {
    pub seed_files: Vec<String>,
    pub direct_dependents: Vec<String>,
    pub transitive_dependents: Vec<String>,
    pub depths: BTreeMap<String, usize>,
}

fn take_ident(s: &str) -> Option<String> {
    let mut out = String::new();
    for (idx, ch) in s.chars().enumerate() {
        let valid = if idx == 0 {
            ch.is_ascii_alphabetic() || ch == '_' || ch == '$'
        } else {
            ch.is_ascii_alphanumeric() || ch == '_' || ch == '$'
        };
        if valid {
            out.push(ch);
        } else {
            break;
        }
    }
    if out.is_empty() {
        None
    } else {
        Some(out)
    }
}

fn extract_quoted_specifier(line: &str) -> Option<String> {
    for quote in ['"', '\''] {
        if let Some(start) = line.find(quote) {
            let rest = &line[start + 1..];
            if let Some(end) = rest.find(quote) {
                let candidate = rest[..end].trim();
                if !candidate.is_empty() {
                    return Some(candidate.to_string());
                }
            }
        }
    }
    None
}

fn update_triple_quote_state(line: &str, state: &mut Option<&'static str>) -> bool {
    let bytes = line.as_bytes();
    let mut i = 0;
    let started_inside = state.is_some();

    while i < bytes.len() {
        if let Some(delim) = *state {
            let db = delim.as_bytes();
            if i + 3 <= bytes.len() && &bytes[i..i + 3] == db {
                *state = None;
                i += 3;
                continue;
            }
            if bytes[i] == b'\\' {
                i += 2;
                continue;
            }
            i += 1;
        } else {
            if bytes[i] == b'#' {
                break;
            }
            if i + 3 <= bytes.len() && (&bytes[i..i + 3] == b"\"\"\"" || &bytes[i..i + 3] == b"'''") {
                let delim = if bytes[i] == b'"' { "\"\"\"" } else { "'''" };
                *state = Some(delim);
                i += 3;
                continue;
            }
            i += 1;
        }
    }

    started_inside
}

fn extract_python(content: &str) -> (Vec<SymbolInfo>, Vec<String>, Vec<PyImportSpec>) {
    let mut symbols = Vec::new();
    let mut imports = BTreeSet::new();
    let mut specs = Vec::new();
    let mut current_class: Option<(String, usize, Option<usize>)> = None;
    let mut pending_from_import: Option<(usize, String, String)> = None;
    let mut in_triple_quote: Option<&'static str> = None;

    for (idx, raw_line) in content.lines().enumerate() {
        let line_no = idx + 1;
        if update_triple_quote_state(raw_line, &mut in_triple_quote) {
            continue;
        }
        let trimmed = raw_line.trim_start();

        if let Some((level, module, mut buf)) = pending_from_import.take() {
            let code_part = trimmed.split('#').next().unwrap_or("");
            buf.push(' ');
            buf.push_str(code_part);
            if code_part.contains(')') {
                let cleaned = buf.trim_matches(|c| c == '(' || c == ')' || c == ' ');
                for item in cleaned.split(',') {
                    let name = item.trim().split_whitespace().next().unwrap_or("");
                    if !name.is_empty() && name != "*" {
                        let cand = if module.is_empty() {
                            name.to_string()
                        } else {
                            format!("{module}.{name}")
                        };
                        specs.push(PyImportSpec { level, module: cand });
                    }
                }
            } else {
                pending_from_import = Some((level, module, buf));
            }
            continue;
        }

        if trimmed.is_empty() || trimmed.starts_with('#') {
            continue;
        }
        let indent = raw_line.len() - trimmed.len();
        if let Some((_, class_indent, _)) = &current_class {
            if indent <= *class_indent {
                current_class = None;
            }
        }

        if let Some(rest) = trimmed.strip_prefix("class ") {
            if indent == 0 {
                if let Some(name) = take_ident(rest.trim_start()) {
                    symbols.push(SymbolInfo {
                        name: name.clone(),
                        kind: "class".to_string(),
                        line_start: line_no,
                        line_end: None,
                    });
                    current_class = Some((name, indent, None));
                }
            }
        } else if let Some(rest) = trimmed.strip_prefix("async def ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                if let Some((cls, class_indent, method_indent)) = &mut current_class {
                    let target_indent = match method_indent {
                        Some(mi) => *mi,
                        None => {
                            if indent > *class_indent {
                                *method_indent = Some(indent);
                                indent
                            } else {
                                usize::MAX
                            }
                        }
                    };
                    if indent == target_indent {
                        symbols.push(SymbolInfo {
                            name: format!("{cls}.{name}"),
                            kind: "method".to_string(),
                            line_start: line_no,
                            line_end: None,
                        });
                    }
                } else if indent == 0 {
                    symbols.push(SymbolInfo {
                        name,
                        kind: "async_function".to_string(),
                        line_start: line_no,
                        line_end: None,
                    });
                }
            }
        } else if let Some(rest) = trimmed.strip_prefix("def ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                if let Some((cls, class_indent, method_indent)) = &mut current_class {
                    let target_indent = match method_indent {
                        Some(mi) => *mi,
                        None => {
                            if indent > *class_indent {
                                *method_indent = Some(indent);
                                indent
                            } else {
                                usize::MAX
                            }
                        }
                    };
                    if indent == target_indent {
                        symbols.push(SymbolInfo {
                            name: format!("{cls}.{name}"),
                            kind: "method".to_string(),
                            line_start: line_no,
                            line_end: None,
                        });
                    }
                } else if indent == 0 {
                    symbols.push(SymbolInfo {
                        name,
                        kind: "function".to_string(),
                        line_start: line_no,
                        line_end: None,
                    });
                }
            }
        } else if let Some(rest) = trimmed.strip_prefix("import ") {
            let no_comment = rest.split('#').next().unwrap_or("");
            for part in no_comment.split(',') {
                let target = part.trim().split_whitespace().next().unwrap_or("");
                if !target.is_empty() {
                    imports.insert(target.to_string());
                    specs.push(PyImportSpec {
                        level: 0,
                        module: target.to_string(),
                    });
                }
            }
        } else if let Some(rest) = trimmed.strip_prefix("from ") {
            let no_comment = rest.split('#').next().unwrap_or("");
            let mut ws = no_comment.trim().split_whitespace();
            let raw_target = ws.next().unwrap_or("");
            if !raw_target.is_empty() {
                imports.insert(raw_target.to_string());
                let level = raw_target.chars().take_while(|c| *c == '.').count();
                let module = raw_target[level..].to_string();
                specs.push(PyImportSpec {
                    level,
                    module: module.clone(),
                });
                if ws.next() == Some("import") {
                    let imported_names = ws.collect::<Vec<_>>().join(" ");
                    if imported_names.contains('(') && !imported_names.contains(')') {
                        pending_from_import = Some((level, module, imported_names));
                    } else {
                        let cleaned = imported_names.trim_matches(|c| c == '(' || c == ')');
                        for item in cleaned.split(',') {
                            let name = item.trim().split_whitespace().next().unwrap_or("");
                            if !name.is_empty() && name != "*" {
                                let cand = if module.is_empty() {
                                    name.to_string()
                                } else {
                                    format!("{module}.{name}")
                                };
                                specs.push(PyImportSpec { level, module: cand });
                            }
                        }
                    }
                }
            }
        }
    }

    (symbols, imports.into_iter().collect(), specs)
}

fn extract_js_ts(content: &str) -> (Vec<SymbolInfo>, Vec<String>) {
    let mut symbols = Vec::new();
    let mut imports = BTreeSet::new();
    let mut in_block_comment = false;

    for (idx, raw_line) in content.lines().enumerate() {
        let line_no = idx + 1;
        let mut trimmed = raw_line.trim_start();
        if in_block_comment {
            if let Some(end) = trimmed.find("*/") {
                in_block_comment = false;
                trimmed = trimmed[end + 2..].trim_start();
            } else {
                continue;
            }
        }
        if trimmed.starts_with("/*") {
            if let Some(end) = trimmed[2..].find("*/") {
                trimmed = trimmed[2 + end + 2..].trim_start();
            } else {
                in_block_comment = true;
                continue;
            }
        }
        if trimmed.is_empty() || trimmed.starts_with("//") {
            continue;
        }

        if (trimmed.starts_with("import ") || trimmed.starts_with("export "))
            && trimmed.contains("from ")
            || trimmed.contains("require(")
        {
            if let Some(spec) = extract_quoted_specifier(trimmed) {
                imports.insert(spec);
            }
        }

        let no_export = trimmed
            .strip_prefix("export default ")
            .or_else(|| trimmed.strip_prefix("export "))
            .unwrap_or(trimmed);
        let no_abstract = no_export.strip_prefix("abstract ").unwrap_or(no_export);

        if let Some(rest) = no_abstract.strip_prefix("class ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "class".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_export.strip_prefix("interface ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "interface".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_export.strip_prefix("type ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                if rest.contains('=') {
                    symbols.push(SymbolInfo {
                        name,
                        kind: "type".to_string(),
                        line_start: line_no,
                        line_end: None,
                    });
                }
            }
        } else if let Some(rest) = no_export.strip_prefix("async function ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "async_function".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_export.strip_prefix("function ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "function".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_export.strip_prefix("const ") {
            if rest.contains("=>") {
                if let Some(name) = take_ident(rest.trim_start()) {
                    let kind = if rest.contains("async ") {
                        "async_function"
                    } else {
                        "function"
                    };
                    symbols.push(SymbolInfo {
                        name,
                        kind: kind.to_string(),
                        line_start: line_no,
                        line_end: None,
                    });
                }
            }
        }
    }

    (symbols, imports.into_iter().collect())
}

fn extract_rust(content: &str) -> (Vec<SymbolInfo>, Vec<String>) {
    let mut symbols = Vec::new();
    let mut imports = BTreeSet::new();

    for (idx, raw_line) in content.lines().enumerate() {
        let line_no = idx + 1;
        let trimmed = raw_line.trim_start();
        let no_pub = trimmed
            .strip_prefix("pub(crate) ")
            .or_else(|| trimmed.strip_prefix("pub "))
            .unwrap_or(trimmed);

        if let Some(rest) = no_pub.strip_prefix("struct ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "class".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_pub.strip_prefix("enum ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "type".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_pub.strip_prefix("trait ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "interface".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_pub.strip_prefix("async fn ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "async_function".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_pub.strip_prefix("fn ") {
            if let Some(name) = take_ident(rest.trim_start()) {
                symbols.push(SymbolInfo {
                    name,
                    kind: "function".to_string(),
                    line_start: line_no,
                    line_end: None,
                });
            }
        } else if let Some(rest) = no_pub.strip_prefix("use ") {
            let target = rest.trim().trim_end_matches(';');
            if !target.is_empty() {
                imports.insert(target.to_string());
            }
        }
    }

    (symbols, imports.into_iter().collect())
}

/// Parallel `rayon` batch symbol & import extractor across Python, JS/TS, and Rust files.
pub fn profile_files_parallel(files: Vec<SourceFileInput>) -> Vec<FileProfileOut> {
    let mut results: Vec<FileProfileOut> = files
        .into_par_iter()
        .map(|file| {
            let line_count = file.content.lines().count();
            let (symbols, raw_imports, py_import_specs) = match file.language.as_str() {
                "python" => extract_python(&file.content),
                "typescript" | "javascript" => {
                    let (s, i) = extract_js_ts(&file.content);
                    (s, i, Vec::new())
                }
                "rust" => {
                    let (s, i) = extract_rust(&file.content);
                    (s, i, Vec::new())
                }
                _ => (Vec::new(), Vec::new(), Vec::new()),
            };
            FileProfileOut {
                path: file.path,
                sha: file.sha,
                language: file.language,
                line_count,
                symbols,
                raw_imports,
                py_import_specs,
            }
        })
        .collect();
    results.sort_by(|a, b| a.path.cmp(&b.path));
    results
}

/// Stateful integer-indexed `petgraph` graph for sub-microsecond repeated BFS blast-radius queries.
#[derive(Debug, Clone)]
pub struct IndexedBlastGraph {
    graph: Graph<String, ()>,
    node_ids: HashMap<String, NodeIndex>,
}

impl IndexedBlastGraph {
    pub fn from_reverse_map(reverse_import_graph: &HashMap<String, Vec<String>>) -> Self {
        let mut graph = Graph::<String, ()>::with_capacity(
            reverse_import_graph.len(),
            reverse_import_graph.values().map(|v| v.len()).sum(),
        );
        let mut node_ids: HashMap<String, NodeIndex> =
            HashMap::with_capacity(reverse_import_graph.len());

        let get_or_insert =
            |graph: &mut Graph<String, ()>, node_ids: &mut HashMap<String, NodeIndex>, key: &str| {
                if let Some(&idx) = node_ids.get(key) {
                    idx
                } else {
                    let idx = graph.add_node(key.to_string());
                    node_ids.insert(key.to_string(), idx);
                    idx
                }
            };

        for (target, dependents) in reverse_import_graph {
            let src = get_or_insert(&mut graph, &mut node_ids, target);
            for dep in dependents {
                let dst = get_or_insert(&mut graph, &mut node_ids, dep);
                graph.add_edge(src, dst, ());
            }
        }

        Self { graph, node_ids }
    }

    pub fn node_count(&self) -> usize {
        self.graph.node_count()
    }

    pub fn compute_blast_radius(&self, seed_files: &[String], max_depth: usize) -> BlastRadiusOut {
        let mut unique_seeds: Vec<String> = seed_files
            .iter()
            .cloned()
            .collect::<BTreeSet<_>>()
            .into_iter()
            .collect();
        unique_seeds.sort();

        let total = self.graph.node_count();
        let mut visited_depth: Vec<Option<usize>> = vec![None; total];
        let mut queue: VecDeque<(NodeIndex, usize)> = VecDeque::new();
        let mut depths: BTreeMap<String, usize> = BTreeMap::new();

        for seed in &unique_seeds {
            depths.insert(seed.clone(), 0);
            if let Some(&idx) = self.node_ids.get(seed) {
                visited_depth[idx.index()] = Some(0);
                queue.push_back((idx, 0));
            }
        }

        let mut direct: BTreeSet<String> = BTreeSet::new();
        let mut transitive: BTreeSet<String> = BTreeSet::new();

        while let Some((current, depth)) = queue.pop_front() {
            if depth >= max_depth {
                continue;
            }
            for edge in self.graph.edges(current) {
                let neighbor = edge.target();
                let n_slot = &mut visited_depth[neighbor.index()];
                if n_slot.is_some() {
                    continue;
                }
                let next_depth = depth + 1;
                *n_slot = Some(next_depth);
                let name = &self.graph[neighbor];
                depths.insert(name.clone(), next_depth);
                if next_depth == 1 {
                    direct.insert(name.clone());
                } else {
                    transitive.insert(name.clone());
                }
                queue.push_back((neighbor, next_depth));
            }
        }

        BlastRadiusOut {
            seed_files: unique_seeds,
            direct_dependents: direct.into_iter().collect(),
            transitive_dependents: transitive.into_iter().collect(),
            depths,
        }
    }
}

/// Native `petgraph` BFS blast-radius analysis over a reverse import adjacency map.
pub fn compute_blast_radius_petgraph(
    reverse_import_graph: &HashMap<String, Vec<String>>,
    seed_files: &[String],
    max_depth: usize,
) -> BlastRadiusOut {
    let indexed = IndexedBlastGraph::from_reverse_map(reverse_import_graph);
    indexed.compute_blast_radius(seed_files, max_depth)
}

fn posix_parent(path: &str) -> &str {
    match path.rfind('/') {
        Some(idx) => &path[..idx],
        None => "",
    }
}

fn normalize_posix(base_dir: &str, rel_target: &str) -> String {
    let mut parts: Vec<&str> = Vec::new();
    for seg in base_dir.split('/').chain(rel_target.split('/')) {
        if seg.is_empty() || seg == "." {
            continue;
        }
        if seg == ".." {
            parts.pop();
        } else {
            parts.push(seg);
        }
    }
    parts.join("/")
}

fn resolve_python_import(
    source_path: &str,
    level: usize,
    module: &str,
    all_files_set: &HashSet<String>,
    module_suffix_index: &HashMap<String, Vec<String>>,
) -> Option<String> {
    if level > 0 {
        let mut parent = posix_parent(source_path);
        for _ in 1..level {
            parent = posix_parent(parent);
        }
        let rel_parts = module.replace('.', "/");
        let candidates: Vec<String> = if !rel_parts.is_empty() {
            vec![
                normalize_posix(parent, &format!("{rel_parts}.py")),
                normalize_posix(parent, &format!("{rel_parts}/__init__.py")),
            ]
        } else {
            vec![normalize_posix(parent, "__init__.py")]
        };
        for cand in candidates {
            if all_files_set.contains(&cand) && cand != source_path {
                return Some(cand);
            }
        }
        return None;
    }

    if module.is_empty() {
        return None;
    }
    let rel_path = module.replace('.', "/");
    let src_parts: Vec<&str> = source_path.split('/').collect();
    for suffix in [format!("{rel_path}.py"), format!("{rel_path}/__init__.py")] {
        if all_files_set.contains(&suffix) && suffix != source_path {
            return Some(suffix);
        }
        if let Some(matches) = module_suffix_index.get(&suffix) {
            let mut best: Option<(&String, usize)> = None;
            for m in matches {
                if m == source_path {
                    continue;
                }
                let score = src_parts
                    .iter()
                    .zip(m.split('/'))
                    .take_while(|(a, b)| **a == *b)
                    .count();
                let replace = match best {
                    None => true,
                    Some((_, best_score)) => score > best_score,
                };
                if replace {
                    best = Some((m, score));
                }
            }
            if let Some((best_path, _)) = best {
                return Some(best_path.clone());
            }
        }
    }
    None
}

fn resolve_js_import(
    source_path: &str,
    specifier: &str,
    all_files_set: &HashSet<String>,
) -> Option<String> {
    if !specifier.starts_with('.') {
        if let Some(rel) = specifier.strip_prefix("@/") {
            for base in ["src", "app", ""] {
                let prefix = if base.is_empty() {
                    rel.to_string()
                } else {
                    format!("{base}/{rel}")
                };
                for ext in [
                    ".ts",
                    ".tsx",
                    ".js",
                    ".jsx",
                    "/index.ts",
                    "/index.tsx",
                    "/index.js",
                ] {
                    let cand = normalize_posix("", &format!("{prefix}{ext}"));
                    if all_files_set.contains(&cand) && cand != source_path {
                        return Some(cand);
                    }
                }
            }
        }
        return None;
    }

    let parent = posix_parent(source_path);
    let raw = normalize_posix(parent, specifier);
    if all_files_set.contains(&raw) && raw != source_path {
        return Some(raw);
    }
    for ext in [
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        "/index.ts",
        "/index.tsx",
        "/index.js",
    ] {
        let cand = format!("{raw}{ext}");
        if all_files_set.contains(&cand) && cand != source_path {
            return Some(cand);
        }
    }
    None
}

pub struct ResolvedProfileOut {
    pub profile: FileProfileOut,
    pub internal_imports: Vec<String>,
}

/// Full parallel extraction + deterministic monorepo import-graph resolution in Rust.
pub fn profile_and_resolve_parallel(
    all_files: &[String],
    files: Vec<SourceFileInput>,
) -> (
    Vec<ResolvedProfileOut>,
    BTreeMap<String, Vec<String>>,
    BTreeMap<String, Vec<String>>,
) {
    let all_files_set: HashSet<String> = all_files.iter().cloned().collect();
    let mut module_suffix_index: HashMap<String, Vec<String>> = HashMap::new();
    for path in all_files {
        if !path.ends_with(".py") {
            continue;
        }
        let parts: Vec<&str> = path.split('/').collect();
        for idx in 0..parts.len() {
            module_suffix_index
                .entry(parts[idx..].join("/"))
                .or_default()
                .push(path.clone());
        }
    }

    let mut resolved: Vec<ResolvedProfileOut> = files
        .into_par_iter()
        .map(|file| {
            let line_count = file.content.lines().count();
            let (symbols, raw_imports, py_import_specs) = match file.language.as_str() {
                "python" => extract_python(&file.content),
                "typescript" | "javascript" => {
                    let (s, i) = extract_js_ts(&file.content);
                    (s, i, Vec::new())
                }
                "rust" => {
                    let (s, i) = extract_rust(&file.content);
                    (s, i, Vec::new())
                }
                _ => (Vec::new(), Vec::new(), Vec::new()),
            };

            let mut internal_set: BTreeSet<String> = BTreeSet::new();
            match file.language.as_str() {
                "python" => {
                    for sp in &py_import_specs {
                        if let Some(target) = resolve_python_import(
                            &file.path,
                            sp.level,
                            &sp.module,
                            &all_files_set,
                            &module_suffix_index,
                        ) {
                            internal_set.insert(target);
                        }
                    }
                }
                "typescript" | "javascript" => {
                    for spec in &raw_imports {
                        if let Some(target) =
                            resolve_js_import(&file.path, spec, &all_files_set)
                        {
                            internal_set.insert(target);
                        }
                    }
                }
                _ => {}
            }

            let internal_imports: Vec<String> = internal_set.into_iter().collect();
            let profile = FileProfileOut {
                path: file.path,
                sha: file.sha,
                language: file.language,
                line_count,
                symbols,
                raw_imports,
                py_import_specs,
            };
            ResolvedProfileOut {
                profile,
                internal_imports,
            }
        })
        .collect();

    resolved.sort_by(|a, b| a.profile.path.cmp(&b.profile.path));

    let mut import_graph: BTreeMap<String, Vec<String>> = BTreeMap::new();
    let mut reverse_sets: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    for item in &resolved {
        if !item.internal_imports.is_empty() {
            import_graph.insert(item.profile.path.clone(), item.internal_imports.clone());
            for target in &item.internal_imports {
                reverse_sets
                    .entry(target.clone())
                    .or_default()
                    .insert(item.profile.path.clone());
            }
        }
    }
    let reverse_import_graph = reverse_sets
        .into_iter()
        .map(|(k, v)| (k, v.into_iter().collect()))
        .collect();

    (resolved, import_graph, reverse_import_graph)
}

/// Fast `.gitignore`-aware local repository file walker powered by the `ignore` crate.
pub fn walk_local_repo_files(root_dir: &str) -> Vec<String> {
    let root = Path::new(root_dir);
    let mut out = Vec::new();
    for entry in WalkBuilder::new(root).hidden(false).build().flatten() {
        if entry.file_type().map(|ft| ft.is_file()).unwrap_or(false) {
            if let Ok(rel) = entry.path().strip_prefix(root) {
                let posix = rel.to_string_lossy().replace('\\', "/");
                if !posix.starts_with(".git/") {
                    out.push(posix);
                }
            }
        }
    }
    out.sort();
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn python_scanner_ignores_docstrings_and_handles_multiline_imports() {
        let code = r#"
"""Docstring example:
def phantom_func():
    import nonexistent
"""
from app.core import (
    config,
    db, # inline comment
)

class Service:
    def run(self):
        def inner_helper():
            pass
        return inner_helper()
"#;
        let (symbols, _raw, specs) = extract_python(code);
        let names: Vec<&str> = symbols.iter().map(|s| s.name.as_str()).collect();
        assert_eq!(names, vec!["Service", "Service.run"]);
        assert!(specs.iter().any(|s| s.module == "app.core.config"));
        assert!(specs.iter().any(|s| s.module == "app.core.db"));
        assert!(!specs.iter().any(|s| s.module == "nonexistent"));
    }

    #[test]
    fn js_scanner_ignores_block_comments() {
        let code = "/*\nexport function GhostFn() {}\nimport 'fake';\n*/\nexport const RealFn = async () => 1;\n";
        let (symbols, imports) = extract_js_ts(code);
        assert_eq!(symbols.len(), 1);
        assert_eq!(symbols[0].name, "RealFn");
        assert!(imports.is_empty());
    }

    #[test]
    fn full_monorepo_resolution_and_indexed_blast_graph() {
        let all_files = vec![
            "apps/api/app/core/config.py".to_string(),
            "apps/api/app/services/auth.py".to_string(),
            "apps/api/app/routes/login.py".to_string(),
        ];
        let inputs = vec![
            SourceFileInput {
                path: "apps/api/app/core/config.py".to_string(),
                sha: "1".to_string(),
                language: "python".to_string(),
                content: "class Settings:\n    pass\n".to_string(),
            },
            SourceFileInput {
                path: "apps/api/app/services/auth.py".to_string(),
                sha: "2".to_string(),
                language: "python".to_string(),
                content: "from app.core.config import Settings\n".to_string(),
            },
            SourceFileInput {
                path: "apps/api/app/routes/login.py".to_string(),
                sha: "3".to_string(),
                language: "python".to_string(),
                content: "from ..services.auth import verify\n".to_string(),
            },
        ];
        let (_profiles, import_graph, reverse_graph) =
            profile_and_resolve_parallel(&all_files, inputs);
        assert_eq!(
            import_graph.get("apps/api/app/services/auth.py"),
            Some(&vec!["apps/api/app/core/config.py".to_string()])
        );
        assert_eq!(
            import_graph.get("apps/api/app/routes/login.py"),
            Some(&vec!["apps/api/app/services/auth.py".to_string()])
        );

        let rev_hm: HashMap<String, Vec<String>> = reverse_graph.into_iter().collect();
        let bg = IndexedBlastGraph::from_reverse_map(&rev_hm);
        let br = bg.compute_blast_radius(&["apps/api/app/core/config.py".to_string()], 3);
        assert_eq!(br.direct_dependents, vec!["apps/api/app/services/auth.py"]);
        assert_eq!(
            br.transitive_dependents,
            vec!["apps/api/app/routes/login.py"]
        );
    }
}
