mod delta;
mod matcher;
mod profiler;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyString};
use std::collections::{BTreeMap, HashMap};

use crate::delta::{compute_repo_delta, compute_tree_sha, compute_tree_sha_pairs};
use crate::matcher::{
    match_knowledge_cache, match_prepared_candidates, prepare_candidates, CandidateEntry,
    MatchRepoInput, MatchRequest, MatchResponse, PreparedCandidate,
};
use crate::profiler::{
    compute_blast_radius_petgraph, profile_files_parallel, walk_local_repo_files, SourceFileInput,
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
    "rust-pyo3-v1"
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

/// Zero-JSON native blast-radius BFS over a Python dict directly (no json.dumps overhead).
#[pyfunction]
fn compute_blast_radius_native(
    py: Python<'_>,
    reverse_graph: HashMap<String, Vec<String>>,
    seed_files: Vec<String>,
    max_depth: usize,
) -> (Vec<String>, Vec<String>, Vec<String>, BTreeMap<String, usize>) {
    py.detach(|| {
        let report = compute_blast_radius_petgraph(&reverse_graph, &seed_files, max_depth);
        (
            report.seed_files,
            report.direct_dependents,
            report.transitive_dependents,
            report.depths,
        )
    })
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
    m.add_class::<RustKnowledgeIndex>()?;
    m.add_function(wrap_pyfunction!(backend_info, m)?)?;
    m.add_function(wrap_pyfunction!(compute_tree_sha_json, m)?)?;
    m.add_function(wrap_pyfunction!(compute_tree_sha_native, m)?)?;
    m.add_function(wrap_pyfunction!(compute_repo_delta_json, m)?)?;
    m.add_function(wrap_pyfunction!(match_knowledge_cache_json, m)?)?;
    m.add_function(wrap_pyfunction!(match_knowledge_cache_native, m)?)?;
    m.add_function(wrap_pyfunction!(profile_files_json, m)?)?;
    m.add_function(wrap_pyfunction!(profile_files_native, m)?)?;
    m.add_function(wrap_pyfunction!(compute_blast_radius_json, m)?)?;
    m.add_function(wrap_pyfunction!(compute_blast_radius_native, m)?)?;
    m.add_function(wrap_pyfunction!(walk_repo_files, m)?)?;
    Ok(())
}
