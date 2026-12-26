mod delta;
mod matcher;
mod profiler;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyString};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet, VecDeque};

use crate::delta::{compute_repo_delta, compute_tree_sha, compute_tree_sha_pairs};
use crate::matcher::{
    jaccard_similarity, match_knowledge_cache, match_prepared_candidates, normalize_query,
    prepare_candidates, query_tokens, CandidateEntry, MatchRepoInput, MatchRequest, MatchResponse,
    PreparedCandidate,
};
use crate::profiler::{
    compute_blast_radius_petgraph, profile_and_resolve_parallel, profile_files_parallel,
    walk_local_repo_files, IndexedBlastGraph, SourceFileInput,
};

type NativeSymbol = (String, String, usize, Option<usize>);
type NativeImportSpec = (usize, String);
type NativeFileProfile = (
    String,
    String,
    String,
    usize,
    Vec<NativeSymbol>,
    Vec<String>,
    Vec<NativeImportSpec>,
);
type NativeResolvedFileProfile = (
    String,
    String,
    String,
    usize,
    Vec<NativeSymbol>,
    Vec<String>,
    Vec<String>,
);
type NativeRepoBundle = (
    Vec<NativeResolvedFileProfile>,
    BTreeMap<String, Vec<String>>,
    BTreeMap<String, Vec<String>>,
    String,
);
type NativeRepoDelta = (
    String,
    String,
    String,
    Vec<String>,
    Vec<String>,
    Vec<String>,
    bool,
);
type NativeMatchDecision = (
    String,
    Option<String>,
    f64,
    Option<String>,
    Vec<NativeRepoDelta>,
    String,
);
type NativeCandidateTuple = (
    String,
    String,
    String,
    Vec<String>,
    HashMap<String, String>,
    HashMap<String, BTreeMap<String, String>>,
    Vec<String>,
);
type NativeRepoTuple = (String, String, BTreeMap<String, String>);

fn to_native_decision(resp: MatchResponse) -> NativeMatchDecision {
    let deltas = resp
        .repo_deltas
        .into_iter()
        .map(|d| {
            (
                d.repo_url,
                d.old_commit_sha,
                d.new_commit_sha,
                d.added_files,
                d.modified_files,
                d.removed_files,
                d.has_changes,
            )
        })
        .collect();
    (
        resp.status,
        resp.cache_key,
        resp.similarity_score,
        resp.matched_query,
        deltas,
        resp.reason,
    )
}

#[pyfunction]
fn backend_info() -> &'static str {
    "rust-pyo3-v2"
}

/// Stateful integer-indexed `petgraph` blast-radius graph: build once, query in microseconds.
#[pyclass]
struct RustBlastGraph {
    inner: IndexedBlastGraph,
}

#[pymethods]
impl RustBlastGraph {
    #[new]
    fn new(py: Python<'_>, reverse_graph: HashMap<String, Vec<String>>) -> Self {
        py.detach(|| Self {
            inner: IndexedBlastGraph::from_reverse_map(&reverse_graph),
        })
    }

    fn node_count(&self) -> usize {
        self.inner.node_count()
    }

    fn query(
        &self,
        py: Python<'_>,
        seed_files: Vec<String>,
        max_depth: usize,
    ) -> (
        Vec<String>,
        Vec<String>,
        Vec<String>,
        Vec<(String, usize)>,
    ) {
        py.detach(|| {
            let report = self.inner.compute_blast_radius(&seed_files, max_depth);
            let mut sorted_depths: Vec<(String, usize)> = report.depths.into_iter().collect();
            sorted_depths.sort_by(|a, b| a.1.cmp(&b.1).then_with(|| a.0.cmp(&b.0)));
            (
                report.seed_files,
                report.direct_dependents,
                report.transitive_dependents,
                sorted_depths,
            )
        })
    }
}

/// Zero-JSON stateful Rust cache index: pre-tokenizes candidates once and queries without cloning.
#[pyclass]
struct RustKnowledgeIndex {
    prepared: Vec<PreparedCandidate>,
}

#[pymethods]
impl RustKnowledgeIndex {
    #[new]
    fn new(candidates_json: String) -> PyResult<Self> {
        let candidates: Vec<CandidateEntry> = serde_json::from_str(&candidates_json)
            .map_err(|e| PyValueError::new_err(format!("Invalid candidates JSON: {e}")))?;
        Ok(Self {
            prepared: prepare_candidates(candidates),
        })
    }

    #[staticmethod]
    fn from_native(py: Python<'_>, candidates: Vec<NativeCandidateTuple>) -> Self {
        py.detach(|| {
            let entries: Vec<CandidateEntry> = candidates
                .into_iter()
                .map(
                    |(
                        cache_key,
                        normalized_query,
                        query_text,
                        repo_urls,
                        commit_shas,
                        file_shas,
                        doc_hashes,
                    )| CandidateEntry {
                        cache_key,
                        normalized_query,
                        query_text,
                        repo_urls,
                        commit_shas,
                        file_shas,
                        doc_hashes,
                    },
                )
                .collect();
            Self {
                prepared: prepare_candidates(entries),
            }
        })
    }

    fn len(&self) -> usize {
        self.prepared.len()
    }

    fn query(
        &self,
        py: Python<'_>,
        query: String,
        repos: Vec<NativeRepoTuple>,
        doc_hashes: Vec<String>,
    ) -> PyResult<String> {
        py.detach(|| {
            let repo_inputs: Vec<MatchRepoInput> = repos
                .into_iter()
                .map(|(repo_url, commit_sha, file_shas)| MatchRepoInput {
                    repo_url,
                    commit_sha,
                    file_shas,
                })
                .collect();
            let resp = match_prepared_candidates(&self.prepared, &query, &repo_inputs, &doc_hashes);
            serde_json::to_string(&resp)
                .map_err(|e| PyValueError::new_err(format!("Serialization failed: {e}")))
        })
    }

    fn query_native(
        &self,
        py: Python<'_>,
        query: String,
        repos: Vec<NativeRepoTuple>,
        doc_hashes: Vec<String>,
    ) -> NativeMatchDecision {
        py.detach(|| {
            let repo_inputs: Vec<MatchRepoInput> = repos
                .into_iter()
                .map(|(repo_url, commit_sha, file_shas)| MatchRepoInput {
                    repo_url,
                    commit_sha,
                    file_shas,
                })
                .collect();
            let resp = match_prepared_candidates(&self.prepared, &query, &repo_inputs, &doc_hashes);
            to_native_decision(resp)
        })
    }
}

/// Zero-JSON native stateless matcher accepting tuples directly from Python.
#[pyfunction]
fn match_knowledge_cache_native(
    py: Python<'_>,
    query: String,
    repos: Vec<NativeRepoTuple>,
    doc_hashes: Vec<String>,
    candidates: Vec<NativeCandidateTuple>,
) -> NativeMatchDecision {
    py.detach(|| {
        let repo_inputs: Vec<MatchRepoInput> = repos
            .into_iter()
            .map(|(repo_url, commit_sha, file_shas)| MatchRepoInput {
                repo_url,
                commit_sha,
                file_shas,
            })
            .collect();
        let candidate_entries: Vec<CandidateEntry> = candidates
            .into_iter()
            .map(
                |(
                    cache_key,
                    normalized_query,
                    query_text,
                    repo_urls,
                    commit_shas,
                    file_shas,
                    doc_hashes,
                )| CandidateEntry {
                    cache_key,
                    normalized_query,
                    query_text,
                    repo_urls,
                    commit_shas,
                    file_shas,
                    doc_hashes,
                },
            )
            .collect();
        let req = MatchRequest {
            query,
            repos: repo_inputs,
            doc_hashes,
            candidates: candidate_entries,
        };
        to_native_decision(match_knowledge_cache(&req))
    })
}

/// Lazy zero-waste cold matcher over raw Python candidate dicts:
/// skips copying nested `commit_shas`/`file_shas` unless `repo_urls` actually overlap the query!
#[pyfunction]
fn match_knowledge_cache_dicts(
    query: String,
    repos: Vec<NativeRepoTuple>,
    doc_hashes: Vec<String>,
    candidates: &Bound<'_, PyList>,
) -> PyResult<NativeMatchDecision> {
    if candidates.is_empty() {
        return Ok((
            "MISS".to_string(),
            None,
            0.0,
            None,
            Vec::new(),
            "No verified public cache entries yet.".to_string(),
        ));
    }

    let norm_q = normalize_query(&query);
    let q_toks = query_tokens(&query);
    let current_repo_set: HashSet<&str> = repos.iter().map(|r| r.0.as_str()).collect();
    let current_repo_map: BTreeMap<&str, (&str, &BTreeMap<String, String>)> = repos
        .iter()
        .map(|(url, commit, shas)| (url.as_str(), (commit.as_str(), shas)))
        .collect();
    let current_doc_set: HashSet<&str> = doc_hashes.iter().map(|d| d.as_str()).collect();

    let mut best_refine: Option<(f64, String, String, f64, Vec<NativeRepoDelta>, String)> = None;

    for item in candidates.iter() {
        let d = item.cast::<PyDict>()?;

        // 1. Cheap repo/doc overlap check via borrowed PyString refs (0 nested dict copies!).
        let mut repo_overlap = false;
        let mut cand_repo_len = 0usize;
        let mut cand_repo_all_in = true;
        if let Some(rv) = d.get_item("repo_urls")? {
            if let Ok(rlist) = rv.cast::<PyList>() {
                cand_repo_len = rlist.len();
                for r in rlist.iter() {
                    let s: Bound<'_, PyString> = r.extract()?;
                    let rs = s.to_str()?;
                    if current_repo_set.contains(rs) {
                        repo_overlap = true;
                    } else {
                        cand_repo_all_in = false;
                    }
                }
            }
        }
        let same_repos = cand_repo_len == current_repo_set.len() && cand_repo_all_in;

        let mut doc_overlap = false;
        let mut cand_doc_len = 0usize;
        let mut cand_doc_all_in = true;
        if let Some(dv) = d.get_item("doc_hashes")? {
            if let Ok(dlist) = dv.cast::<PyList>() {
                cand_doc_len = dlist.len();
                for h in dlist.iter() {
                    let s: Bound<'_, PyString> = h.extract()?;
                    let hs = s.to_str()?;
                    if current_doc_set.contains(hs) {
                        doc_overlap = true;
                    } else {
                        cand_doc_all_in = false;
                    }
                }
            }
        }
        let same_docs = cand_doc_len == current_doc_set.len() && cand_doc_all_in;

        // 2. Skip candidates that cannot possibly qualify for exact or refine before reading shas.
        let could_qualify_without_overlap =
            current_repo_set.is_empty() && current_doc_set.is_empty();
        if !repo_overlap && !doc_overlap && !could_qualify_without_overlap {
            continue;
        }

        // 3. Similarity check via borrowed strings.
        let cand_norm_opt: Option<Bound<'_, PyString>> = d
            .get_item("normalized_query")?
            .and_then(|v| v.extract().ok());
        let cand_norm = match &cand_norm_opt {
            Some(s) => s.to_str()?,
            None => "",
        };
        let cand_q_opt: Option<Bound<'_, PyString>> =
            d.get_item("query_text")?.and_then(|v| v.extract().ok());
        let cand_q = match &cand_q_opt {
            Some(s) => s.to_str()?,
            None => "",
        };
        let q_source = if !cand_q.is_empty() { cand_q } else { cand_norm };
        let sim = if !norm_q.is_empty() && norm_q == cand_norm {
            1.0
        } else {
            let cand_toks = query_tokens(q_source);
            jaccard_similarity(&q_toks, &cand_toks)
        };

        let qualifies_refine = (repo_overlap && sim >= 0.30)
            || (doc_overlap && sim >= 0.35)
            || (could_qualify_without_overlap && sim >= 0.45);
        let could_be_exact = same_repos && same_docs && sim >= 0.85;
        if !could_be_exact && !qualifies_refine {
            continue;
        }

        // 4. ONLY NOW extract commit_shas / file_shas for the tiny fraction of overlapping entries!
        let mut deltas = Vec::new();
        let mut any_repo_changed = false;
        let commits_opt = d.get_item("commit_shas")?;
        let shas_opt = d.get_item("file_shas")?;
        for (rurl, (new_commit, new_shas)) in &current_repo_map {
            let old_commit_opt: Option<String> = commits_opt
                .as_ref()
                .and_then(|v| v.cast::<PyDict>().ok())
                .and_then(|cd| cd.get_item(*rurl).ok().flatten())
                .and_then(|v| v.extract().ok());
            let old_shas_opt: Option<BTreeMap<String, String>> = shas_opt
                .as_ref()
                .and_then(|v| v.cast::<PyDict>().ok())
                .and_then(|sd| sd.get_item(*rurl).ok().flatten())
                .and_then(|v| v.extract().ok());

            if old_commit_opt.is_some() || old_shas_opt.is_some() {
                let old_commit = old_commit_opt.as_deref().unwrap_or("");
                let empty_map = BTreeMap::new();
                let old_shas = old_shas_opt.as_ref().unwrap_or(&empty_map);
                let delta = compute_repo_delta(rurl, old_commit, new_commit, old_shas, new_shas);
                if delta.has_changes {
                    any_repo_changed = true;
                }
                deltas.push((
                    delta.repo_url,
                    delta.old_commit_sha,
                    delta.new_commit_sha,
                    delta.added_files,
                    delta.modified_files,
                    delta.removed_files,
                    delta.has_changes,
                ));
            }
        }

        let cache_key: String = d
            .get_item("cache_key")?
            .map(|v| v.extract())
            .transpose()?
            .unwrap_or_default();

        if could_be_exact && !any_repo_changed {
            return Ok((
                "HIT_EXACT".to_string(),
                Some(cache_key),
                (sim * 10000.0).round() / 10000.0,
                Some(cand_q.to_string()),
                deltas,
                "Verified public match with identical sources and commit SHAs.".to_string(),
            ));
        }

        if qualifies_refine {
            let rank_score = sim
                + if repo_overlap { 0.25 } else { 0.0 }
                + if doc_overlap { 0.20 } else { 0.0 };
            let reason = if any_repo_changed {
                "Repository commit changed since cached synthesis; refining with blob-SHA delta."
            } else {
                "Similar verified public research found; refining prior answer with fresh evidence."
            }
            .to_string();
            let replace = best_refine
                .as_ref()
                .map(|b| rank_score > b.0)
                .unwrap_or(true);
            if replace {
                best_refine = Some((rank_score, cache_key, cand_q.to_string(), sim, deltas, reason));
            }
        }
    }

    if let Some((_, cache_key, matched_q, sim, deltas, reason)) = best_refine {
        return Ok((
            "HIT_REFINE".to_string(),
            Some(cache_key),
            (sim * 10000.0).round() / 10000.0,
            Some(matched_q),
            deltas,
            reason,
        ));
    }

    Ok((
        "MISS".to_string(),
        None,
        0.0,
        None,
        Vec::new(),
        "No sufficiently similar verified public entry matched.".to_string(),
    ))
}

/// One-shot parallel repository profiler + monorepo import-graph resolver + SHA-256 tree hash.
#[pyfunction]
fn profile_repository_native(
    py: Python<'_>,
    all_files: Vec<String>,
    files: Vec<(String, String, String, String)>,
    file_shas: BTreeMap<String, String>,
) -> NativeRepoBundle {
    py.detach(|| {
        let inputs: Vec<SourceFileInput> = files
            .into_iter()
            .map(|(path, sha, language, content)| SourceFileInput {
                path,
                sha,
                language,
                content,
            })
            .collect();
        let (resolved, import_graph, reverse_import_graph) =
            profile_and_resolve_parallel(&all_files, inputs);
        let tree_sha = compute_tree_sha(&file_shas);
        let profiles = resolved
            .into_iter()
            .map(|r| {
                let symbols = r
                    .profile
                    .symbols
                    .into_iter()
                    .map(|s| (s.name, s.kind, s.line_start, s.line_end))
                    .collect();
                (
                    r.profile.path,
                    r.profile.sha,
                    r.profile.language,
                    r.profile.line_count,
                    symbols,
                    r.profile.raw_imports,
                    r.internal_imports,
                )
            })
            .collect();
        (profiles, import_graph, reverse_import_graph, tree_sha)
    })
}

/// Lazy zero-copy cold blast-radius BFS over a borrowed Python `PyDict`.
/// Only looks up nodes actually visited by BFS instead of copying the entire graph!
#[pyfunction]
fn compute_blast_radius_native(
    reverse_graph: &Bound<'_, PyDict>,
    seed_files: Vec<String>,
    max_depth: usize,
) -> PyResult<(
    Vec<String>,
    Vec<String>,
    Vec<String>,
    Vec<(String, usize)>,
)> {
    let mut unique_seeds: Vec<String> = seed_files
        .into_iter()
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect();
    unique_seeds.sort();

    let mut depths: HashMap<String, usize> = HashMap::with_capacity(unique_seeds.len() * 4);
    let mut queue: VecDeque<(String, usize)> = VecDeque::with_capacity(unique_seeds.len() * 4);
    for seed in &unique_seeds {
        depths.insert(seed.clone(), 0);
        queue.push_back((seed.clone(), 0));
    }

    let mut direct: Vec<String> = Vec::new();
    let mut transitive: Vec<String> = Vec::new();

    while let Some((current, depth)) = queue.pop_front() {
        if depth >= max_depth {
            continue;
        }
        let Some(val) = reverse_graph.get_item(current.as_str())? else {
            continue;
        };
        let Ok(children) = val.cast::<PyList>() else {
            continue;
        };
        let next_depth = depth + 1;
        for item in children.iter() {
            let s: Bound<'_, PyString> = item.extract()?;
            let name = s.to_str()?;
            if depths.contains_key(name) {
                continue;
            }
            let owned = name.to_string();
            depths.insert(owned.clone(), next_depth);
            if next_depth == 1 {
                direct.push(owned.clone());
            } else {
                transitive.push(owned.clone());
            }
            queue.push_back((owned, next_depth));
        }
    }

    direct.sort();
    transitive.sort();
    let mut sorted_depths: Vec<(String, usize)> = depths.into_iter().collect();
    sorted_depths.sort_by(|a, b| a.1.cmp(&b.1).then_with(|| a.0.cmp(&b.0)));
    Ok((unique_seeds, direct, transitive, sorted_depths))
}

/// Zero-JSON, zero-string-copy SHA-256 tree fingerprint directly over a Python dict.
#[pyfunction]
fn compute_tree_sha_native(file_shas: &Bound<'_, PyDict>) -> PyResult<String> {
    let mut keys_vals: Vec<(Bound<'_, PyString>, Bound<'_, PyString>)> =
        Vec::with_capacity(file_shas.len());
    for (k, v) in file_shas.iter() {
        keys_vals.push((k.extract()?, v.extract()?));
    }
    let mut pairs: Vec<(&str, &str)> = Vec::with_capacity(keys_vals.len());
    for (k, v) in &keys_vals {
        pairs.push((k.to_str()?, v.to_str()?));
    }
    Ok(compute_tree_sha_pairs(&mut pairs))
}

/// Zero-JSON native parallel file profiler receiving `(path, sha, language, content)` tuples
/// and returning native Python tuples with zero `serde_json` or `json.loads` overhead.
#[pyfunction]
fn profile_files_native(
    py: Python<'_>,
    files: Vec<(String, String, String, String)>,
) -> Vec<NativeFileProfile> {
    py.detach(|| {
        let inputs: Vec<SourceFileInput> = files
            .into_iter()
            .map(|(path, sha, language, content)| SourceFileInput {
                path,
                sha,
                language,
                content,
            })
            .collect();
        profile_files_parallel(inputs)
            .into_iter()
            .map(|p| {
                let symbols = p
                    .symbols
                    .into_iter()
                    .map(|s| (s.name, s.kind, s.line_start, s.line_end))
                    .collect();
                let specs = p
                    .py_import_specs
                    .into_iter()
                    .map(|sp| (sp.level, sp.module))
                    .collect();
                (
                    p.path,
                    p.sha,
                    p.language,
                    p.line_count,
                    symbols,
                    p.raw_imports,
                    specs,
                )
            })
            .collect()
    })
}

#[pyfunction]
fn compute_tree_sha_json(py: Python<'_>, file_shas_json: String) -> PyResult<String> {
    py.detach(|| {
        let map: BTreeMap<String, String> = serde_json::from_str(&file_shas_json)
            .map_err(|e| PyValueError::new_err(format!("Invalid file_shas JSON: {e}")))?;
        Ok(compute_tree_sha(&map))
    })
}

#[pyfunction]
fn compute_repo_delta_json(
    py: Python<'_>,
    repo_url: String,
    old_commit_sha: String,
    new_commit_sha: String,
    old_file_shas_json: String,
    new_file_shas_json: String,
) -> PyResult<String> {
    py.detach(|| {
        let old_map: BTreeMap<String, String> = serde_json::from_str(&old_file_shas_json)
            .map_err(|e| PyValueError::new_err(format!("Invalid old_file_shas JSON: {e}")))?;
        let new_map: BTreeMap<String, String> = serde_json::from_str(&new_file_shas_json)
            .map_err(|e| PyValueError::new_err(format!("Invalid new_file_shas JSON: {e}")))?;
        let delta = compute_repo_delta(
            &repo_url,
            &old_commit_sha,
            &new_commit_sha,
            &old_map,
            &new_map,
        );
        serde_json::to_string(&delta)
            .map_err(|e| PyValueError::new_err(format!("Serialization failed: {e}")))
    })
}

#[pyfunction]
fn match_knowledge_cache_json(py: Python<'_>, request_json: String) -> PyResult<String> {
    py.detach(|| {
        let req: MatchRequest = serde_json::from_str(&request_json)
            .map_err(|e| PyValueError::new_err(format!("Invalid MatchRequest JSON: {e}")))?;
        let resp = match_knowledge_cache(&req);
        serde_json::to_string(&resp)
            .map_err(|e| PyValueError::new_err(format!("Serialization failed: {e}")))
    })
}

#[pyfunction]
fn profile_files_json(py: Python<'_>, files_json: String) -> PyResult<String> {
    py.detach(|| {
        let files: Vec<SourceFileInput> = serde_json::from_str(&files_json)
            .map_err(|e| PyValueError::new_err(format!("Invalid SourceFileInput JSON: {e}")))?;
        let profiles = profile_files_parallel(files);
        serde_json::to_string(&profiles)
            .map_err(|e| PyValueError::new_err(format!("Serialization failed: {e}")))
    })
}

#[pyfunction]
fn compute_blast_radius_json(
    py: Python<'_>,
    reverse_graph_json: String,
    seed_files_json: String,
    max_depth: usize,
) -> PyResult<String> {
    py.detach(|| {
        let graph: HashMap<String, Vec<String>> = serde_json::from_str(&reverse_graph_json)
            .map_err(|e| PyValueError::new_err(format!("Invalid reverse graph JSON: {e}")))?;
        let seeds: Vec<String> = serde_json::from_str(&seed_files_json)
            .map_err(|e| PyValueError::new_err(format!("Invalid seeds JSON: {e}")))?;
        let report = compute_blast_radius_petgraph(&graph, &seeds, max_depth);
        serde_json::to_string(&report)
            .map_err(|e| PyValueError::new_err(format!("Serialization failed: {e}")))
    })
}

#[pyfunction]
fn walk_repo_files(py: Python<'_>, root_dir: String) -> Vec<String> {
    py.detach(|| walk_local_repo_files(&root_dir))
}

#[pymodule]
fn pathfinder_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<RustBlastGraph>()?;
    m.add_class::<RustKnowledgeIndex>()?;
    m.add_function(wrap_pyfunction!(backend_info, m)?)?;
    m.add_function(wrap_pyfunction!(compute_tree_sha_json, m)?)?;
    m.add_function(wrap_pyfunction!(compute_tree_sha_native, m)?)?;
    m.add_function(wrap_pyfunction!(compute_repo_delta_json, m)?)?;
    m.add_function(wrap_pyfunction!(match_knowledge_cache_json, m)?)?;
    m.add_function(wrap_pyfunction!(match_knowledge_cache_native, m)?)?;
    m.add_function(wrap_pyfunction!(match_knowledge_cache_dicts, m)?)?;
    m.add_function(wrap_pyfunction!(profile_files_json, m)?)?;
    m.add_function(wrap_pyfunction!(profile_files_native, m)?)?;
    m.add_function(wrap_pyfunction!(profile_repository_native, m)?)?;
    m.add_function(wrap_pyfunction!(compute_blast_radius_json, m)?)?;
    m.add_function(wrap_pyfunction!(compute_blast_radius_native, m)?)?;
    m.add_function(wrap_pyfunction!(walk_repo_files, m)?)?;
    Ok(())
}
