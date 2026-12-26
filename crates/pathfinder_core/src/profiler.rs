use ignore::WalkBuilder;
use petgraph::graphmap::DiGraphMap;
use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet, HashMap, VecDeque};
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

fn extract_python(content: &str) -> (Vec<SymbolInfo>, Vec<String>, Vec<PyImportSpec>) {
    let mut symbols = Vec::new();
    let mut imports = BTreeSet::new();
    let mut specs = Vec::new();
    let mut current_class: Option<(String, usize, Option<usize>)> = None;
    let mut pending_from_import: Option<(usize, String, String)> = None;

    for (idx, raw_line) in content.lines().enumerate() {
        let line_no = idx + 1;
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

    for (idx, raw_line) in content.lines().enumerate() {
        let line_no = idx + 1;
        let trimmed = raw_line.trim_start();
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

/// Native `petgraph` BFS blast-radius analysis over a reverse import adjacency map.
pub fn compute_blast_radius_petgraph(
    reverse_import_graph: &HashMap<String, Vec<String>>,
    seed_files: &[String],
    max_depth: usize,
) -> BlastRadiusOut {
    let mut graph: DiGraphMap<&str, ()> = DiGraphMap::new();
    for (target, dependents) in reverse_import_graph {
        graph.add_node(target.as_str());
        for dep in dependents {
            graph.add_edge(target.as_str(), dep.as_str(), ());
        }
    }

    let mut unique_seeds: Vec<String> = seed_files
        .iter()
        .cloned()
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect();
    unique_seeds.sort();

    let mut depths: BTreeMap<String, usize> = BTreeMap::new();
    let mut queue: VecDeque<(&str, usize)> = VecDeque::new();
    for seed in &unique_seeds {
        depths.insert(seed.clone(), 0);
        queue.push_back((seed.as_str(), 0));
    }

    let mut direct: BTreeSet<String> = BTreeSet::new();
    let mut transitive: BTreeSet<String> = BTreeSet::new();

    while let Some((current, depth)) = queue.pop_front() {
        if depth >= max_depth {
            continue;
        }
        if !graph.contains_node(current) {
            continue;
        }
        for neighbor in graph.neighbors(current) {
            if depths.contains_key(neighbor) {
                continue;
            }
            let next_depth = depth + 1;
            depths.insert(neighbor.to_string(), next_depth);
            if next_depth == 1 {
                direct.insert(neighbor.to_string());
            } else {
                transitive.insert(neighbor.to_string());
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
