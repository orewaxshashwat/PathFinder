use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use crate::delta::{compute_repo_delta, RepoDelta};

const EXACT_QUERY_THRESHOLD: f64 = 0.85;
const REFINE_QUERY_THRESHOLD: f64 = 0.45;

#[derive(Debug, Clone, Deserialize)]
pub struct MatchRepoInput {
    pub repo_url: String,
    pub commit_sha: String,
    #[serde(default)]
    pub file_shas: BTreeMap<String, String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CandidateEntry {
    pub cache_key: String,
    #[serde(default)]
    pub normalized_query: String,
    #[serde(default)]
    pub query_text: String,
    #[serde(default)]
    pub repo_urls: Vec<String>,
    #[serde(default)]
    pub commit_shas: HashMap<String, String>,
    #[serde(default)]
    pub file_shas: HashMap<String, BTreeMap<String, String>>,
    #[serde(default)]
    pub doc_hashes: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct MatchRequest {
    pub query: String,
    #[serde(default)]
    pub repos: Vec<MatchRepoInput>,
    #[serde(default)]
    pub doc_hashes: Vec<String>,
    #[serde(default)]
    pub candidates: Vec<CandidateEntry>,
}

#[derive(Debug, Clone, Serialize)]
pub struct MatchResponse {
    pub status: String,
    pub cache_key: Option<String>,
    pub similarity_score: f64,
    pub matched_query: Option<String>,
    pub repo_deltas: Vec<RepoDelta>,
    pub reason: String,
}

fn is_stopword(tok: &str) -> bool {
    matches!(
        tok,
        "the" | "and" | "for" | "with" | "this" | "that" | "from" | "about" | "how" | "what" | "can" | "into"
    )
}

pub fn normalize_query(raw: &str) -> String {
    let mut parts: Vec<String> = Vec::new();
    let mut current = String::new();
    for ch in raw.chars() {
        let lower = ch.to_ascii_lowercase();
        if lower.is_ascii_alphanumeric() {
            current.push(lower);
        } else if !current.is_empty() {
            parts.push(std::mem::take(&mut current));
        }
    }
    if !current.is_empty() {
        parts.push(current);
    }
    parts.join(" ")
}

pub fn query_tokens(raw: &str) -> HashSet<String> {
    let mut out = HashSet::new();
    let mut current = String::new();
    for ch in raw.chars() {
        let lower = ch.to_ascii_lowercase();
        if lower.is_ascii_alphanumeric() {
            current.push(lower);
        } else if !current.is_empty() {
            if current.len() >= 2 && !is_stopword(&current) {
                out.insert(std::mem::take(&mut current));
            } else {
                current.clear();
            }
        }
    }
    if !current.is_empty() && current.len() >= 2 && !is_stopword(&current) {
        out.insert(current);
    }
    out
}

pub fn jaccard_similarity(a: &HashSet<String>, b: &HashSet<String>) -> f64 {
    if a.is_empty() && b.is_empty() {
        return 1.0;
    }
    if a.is_empty() || b.is_empty() {
        return 0.0;
    }
    let (small, large) = if a.len() <= b.len() { (a, b) } else { (b, a) };
    let inter = small.iter().filter(|t| large.contains(*t)).count();
    let union = a.len() + b.len() - inter;
    (inter as f64) / (union as f64)
}

struct ScoredCandidate {
    index: usize,
    is_exact: bool,
    rank_score: f64,
    sim: f64,
    deltas: Vec<RepoDelta>,
    reason: String,
}

/// Pre-tokenized, immutable candidate stored inside `RustKnowledgeIndex` so queries
/// avoid re-parsing JSON, cloning candidate maps, or re-tokenizing text.
#[derive(Debug, Clone)]
pub struct PreparedCandidate {
    pub entry: CandidateEntry,
    pub tokens: HashSet<String>,
    pub repo_set: HashSet<String>,
    pub doc_set: HashSet<String>,
}

impl PreparedCandidate {
    pub fn from_entry(entry: CandidateEntry) -> Self {
        let q_source = if !entry.query_text.is_empty() {
            entry.query_text.as_str()
        } else {
            entry.normalized_query.as_str()
        };
        let tokens = query_tokens(q_source);
        let repo_set = entry.repo_urls.iter().cloned().collect();
        let doc_set = entry.doc_hashes.iter().cloned().collect();
        Self {
            entry,
            tokens,
            repo_set,
            doc_set,
        }
    }
}

pub fn prepare_candidates(candidates: Vec<CandidateEntry>) -> Vec<PreparedCandidate> {
    candidates
        .into_par_iter()
        .map(PreparedCandidate::from_entry)
        .collect()
}

fn score_candidate(
    idx: usize,
    norm_q: &str,
    q_toks: &HashSet<String>,
    current_repo_set: &BTreeSet<&str>,
    current_repo_map: &BTreeMap<&str, &MatchRepoInput>,
    current_doc_set: &HashSet<&str>,
    cand: &CandidateEntry,
    cand_toks: &HashSet<String>,
    same_repos: bool,
    same_docs: bool,
    repo_overlap: bool,
    doc_overlap: bool,
) -> Option<ScoredCandidate> {
    let sim = if !norm_q.is_empty() && norm_q == cand.normalized_query {
        1.0
    } else {
        jaccard_similarity(q_toks, cand_toks)
    };

    let mut deltas = Vec::new();
    let mut any_repo_changed = false;
    for (rurl, repo_in) in current_repo_map {
        let has_commit = cand.commit_shas.contains_key(*rurl);
        let has_shas = cand.file_shas.contains_key(*rurl);
        if has_commit || has_shas {
            let old_commit = cand
                .commit_shas
                .get(*rurl)
                .map(|s| s.as_str())
                .unwrap_or("");
            let empty_map = BTreeMap::new();
            let old_shas = cand.file_shas.get(*rurl).unwrap_or(&empty_map);
            let delta = compute_repo_delta(
                rurl,
                old_commit,
                &repo_in.commit_sha,
                old_shas,
                &repo_in.file_shas,
            );
            if delta.has_changes {
                any_repo_changed = true;
            }
            deltas.push(delta);
        }
    }

    if same_repos && same_docs && !any_repo_changed && sim >= EXACT_QUERY_THRESHOLD {
        return Some(ScoredCandidate {
            index: idx,
            is_exact: true,
            rank_score: sim + 10.0,
            sim,
            deltas,
            reason: "Verified public match with identical sources and commit SHAs.".to_string(),
        });
    }

    let qualifies_refine = (repo_overlap && sim >= 0.30)
        || (doc_overlap && sim >= 0.35)
        || (current_repo_set.is_empty()
            && current_doc_set.is_empty()
            && sim >= REFINE_QUERY_THRESHOLD);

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
        return Some(ScoredCandidate {
            index: idx,
            is_exact: false,
            rank_score,
            sim,
            deltas,
            reason,
        });
    }

    None
}

fn finalize_scored<'a>(
    scored: Vec<Option<ScoredCandidate>>,
    get_entry: impl Fn(usize) -> (&'a str, &'a str),
) -> MatchResponse {
    let mut best_exact: Option<ScoredCandidate> = None;
    let mut best_refine: Option<ScoredCandidate> = None;
    for item in scored.into_iter().flatten() {
        if item.is_exact {
            if best_exact
                .as_ref()
                .map(|b| item.index < b.index)
                .unwrap_or(true)
            {
                best_exact = Some(item);
            }
        } else if best_refine
            .as_ref()
            .map(|b| {
                item.rank_score > b.rank_score
                    || ((item.rank_score - b.rank_score).abs() < 1e-12 && item.index < b.index)
            })
            .unwrap_or(true)
        {
            best_refine = Some(item);
        }
    }

    if let Some(hit) = best_exact {
        let (cache_key, query_text) = get_entry(hit.index);
        return MatchResponse {
            status: "HIT_EXACT".to_string(),
            cache_key: Some(cache_key.to_string()),
            similarity_score: (hit.sim * 10000.0).round() / 10000.0,
            matched_query: Some(query_text.to_string()),
            repo_deltas: hit.deltas,
            reason: hit.reason,
        };
    }
    if let Some(hit) = best_refine {
        let (cache_key, query_text) = get_entry(hit.index);
        return MatchResponse {
            status: "HIT_REFINE".to_string(),
            cache_key: Some(cache_key.to_string()),
            similarity_score: (hit.sim * 10000.0).round() / 10000.0,
            matched_query: Some(query_text.to_string()),
            repo_deltas: hit.deltas,
            reason: hit.reason,
        };
    }

    MatchResponse {
        status: "MISS".to_string(),
        cache_key: None,
        similarity_score: 0.0,
        matched_query: None,
        repo_deltas: Vec::new(),
        reason: "No sufficiently similar verified public entry matched.".to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn prepared_index_matches_exact_and_refine_with_delta() {
        let mut old_shas = BTreeMap::new();
        old_shas.insert("app/main.py".to_string(), "v1".to_string());

        let mut new_shas = BTreeMap::new();
        new_shas.insert("app/main.py".to_string(), "v2".to_string());

        let entries = vec![CandidateEntry {
            cache_key: "k1".to_string(),
            normalized_query: "audit rate limiting middleware".to_string(),
            query_text: "Audit rate limiting middleware".to_string(),
            repo_urls: vec!["https://github.com/acme/demo".to_string()],
            commit_shas: HashMap::from([("https://github.com/acme/demo".to_string(), "c1".to_string())]),
            file_shas: HashMap::from([("https://github.com/acme/demo".to_string(), old_shas.clone())]),
            doc_hashes: vec![],
        }];
        let prepared = prepare_candidates(entries.clone());

        let exact_repo = vec![MatchRepoInput {
            repo_url: "https://github.com/acme/demo".to_string(),
            commit_sha: "c1".to_string(),
            file_shas: old_shas,
        }];
        let exact = match_prepared_candidates(&prepared, "Audit rate limiting middleware", &exact_repo, &[]);
        assert_eq!(exact.status, "HIT_EXACT");
        assert_eq!(exact.cache_key.as_deref(), Some("k1"));
        assert!(!exact.repo_deltas[0].has_changes);

        let moved_repo = vec![MatchRepoInput {
            repo_url: "https://github.com/acme/demo".to_string(),
            commit_sha: "c2".to_string(),
            file_shas: new_shas,
        }];
        let refine = match_prepared_candidates(&prepared, "Audit rate limiting middleware", &moved_repo, &[]);
        assert_eq!(refine.status, "HIT_REFINE");
        assert_eq!(refine.repo_deltas[0].modified_files, vec!["app/main.py"]);
    }
}

/// Zero-copy parallel matcher against pre-indexed `PreparedCandidate` slice.
pub fn match_prepared_candidates(
    prepared: &[PreparedCandidate],
    query: &str,
    repos: &[MatchRepoInput],
    doc_hashes: &[String],
) -> MatchResponse {
    if prepared.is_empty() {
        return MatchResponse {
            status: "MISS".to_string(),
            cache_key: None,
            similarity_score: 0.0,
            matched_query: None,
            repo_deltas: Vec::new(),
            reason: "No verified public cache entries yet.".to_string(),
        };
    }

    let norm_q = normalize_query(query);
    let q_toks = query_tokens(query);
    let current_repo_set: BTreeSet<&str> = repos.iter().map(|r| r.repo_url.as_str()).collect();
    let current_repo_map: BTreeMap<&str, &MatchRepoInput> =
        repos.iter().map(|r| (r.repo_url.as_str(), r)).collect();
    let current_doc_set: HashSet<&str> = doc_hashes.iter().map(|d| d.as_str()).collect();

    let scored: Vec<Option<ScoredCandidate>> = prepared
        .par_iter()
        .enumerate()
        .map(|(idx, prep)| {
            let same_repos = prep.repo_set.len() == current_repo_set.len()
                && prep.repo_set.iter().all(|r| current_repo_set.contains(r.as_str()));
            let same_docs = prep.doc_set.len() == current_doc_set.len()
                && prep.doc_set.iter().all(|d| current_doc_set.contains(d.as_str()));
            let repo_overlap = prep
                .repo_set
                .iter()
                .any(|r| current_repo_set.contains(r.as_str()));
            let doc_overlap = prep
                .doc_set
                .iter()
                .any(|d| current_doc_set.contains(d.as_str()));

            score_candidate(
                idx,
                &norm_q,
                &q_toks,
                &current_repo_set,
                &current_repo_map,
                &current_doc_set,
                &prep.entry,
                &prep.tokens,
                same_repos,
                same_docs,
                repo_overlap,
                doc_overlap,
            )
        })
        .collect();

    finalize_scored(scored, |idx| {
        (
            prepared[idx].entry.cache_key.as_str(),
            prepared[idx].entry.query_text.as_str(),
        )
    })
}

/// Parallel `rayon` matcher mirroring Python `PythonKnowledgeMatcher`.
pub fn match_knowledge_cache(req: &MatchRequest) -> MatchResponse {
    if req.candidates.is_empty() {
        return MatchResponse {
            status: "MISS".to_string(),
            cache_key: None,
            similarity_score: 0.0,
            matched_query: None,
            repo_deltas: Vec::new(),
            reason: "No verified public cache entries yet.".to_string(),
        };
    }

    let norm_q = normalize_query(&req.query);
    let q_toks = query_tokens(&req.query);
    let current_repo_set: BTreeSet<&str> = req.repos.iter().map(|r| r.repo_url.as_str()).collect();
    let current_repo_map: BTreeMap<&str, &MatchRepoInput> =
        req.repos.iter().map(|r| (r.repo_url.as_str(), r)).collect();
    let current_doc_set: HashSet<&str> = req.doc_hashes.iter().map(|d| d.as_str()).collect();

    let scored: Vec<Option<ScoredCandidate>> = req
        .candidates
        .par_iter()
        .enumerate()
        .map(|(idx, cand)| {
            let cand_repo_set: BTreeSet<&str> =
                cand.repo_urls.iter().map(|s| s.as_str()).collect();
            let cand_doc_set: HashSet<&str> =
                cand.doc_hashes.iter().map(|s| s.as_str()).collect();

            let q_source = if !cand.query_text.is_empty() {
                cand.query_text.as_str()
            } else {
                cand.normalized_query.as_str()
            };
            let cand_toks = query_tokens(q_source);
            let same_repos = cand_repo_set == current_repo_set;
            let same_docs = cand_doc_set == current_doc_set;
            let repo_overlap = cand_repo_set.iter().any(|r| current_repo_set.contains(r));
            let doc_overlap = cand_doc_set.iter().any(|d| current_doc_set.contains(d));

            score_candidate(
                idx,
                &norm_q,
                &q_toks,
                &current_repo_set,
                &current_repo_map,
                &current_doc_set,
                cand,
                &cand_toks,
                same_repos,
                same_docs,
                repo_overlap,
                doc_overlap,
            )
        })
        .collect();

    finalize_scored(scored, |idx| {
        (
            req.candidates[idx].cache_key.as_str(),
            req.candidates[idx].query_text.as_str(),
        )
    })
}
