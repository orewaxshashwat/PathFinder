use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};

#[derive(Debug, Clone, Serialize)]
pub struct RepoDelta {
    pub repo_url: String,
    pub old_commit_sha: String,
    pub new_commit_sha: String,
    pub added_files: Vec<String>,
    pub modified_files: Vec<String>,
    pub removed_files: Vec<String>,
    pub has_changes: bool,
}

/// Compute a deterministic SHA-256 fingerprint over sorted `(path, blob_sha)` pairs.
/// Matches Python `compute_tree_sha()` byte-for-byte.
pub fn compute_tree_sha(file_shas: &BTreeMap<String, String>) -> String {
    let mut hasher = Sha256::new();
    for (path, sha) in file_shas {
        hasher.update(path.as_bytes());
        hasher.update(b"\x00");
        hasher.update(sha.as_bytes());
        hasher.update(b"\n");
    }
    hex::encode(hasher.finalize())
}

/// Zero-allocation slice version sorted in-place for borrowed FFI `&str` pairs.
pub fn compute_tree_sha_pairs(pairs: &mut [(&str, &str)]) -> String {
    pairs.sort_unstable_by(|a, b| a.0.cmp(b.0));
    let mut hasher = Sha256::new();
    for (path, sha) in pairs.iter() {
        hasher.update(path.as_bytes());
        hasher.update(b"\x00");
        hasher.update(sha.as_bytes());
        hasher.update(b"\n");
    }
    hex::encode(hasher.finalize())
}

/// Diff two Git blob-SHA maps deterministically with zero external calls.
pub fn compute_repo_delta(
    repo_url: &str,
    old_commit_sha: &str,
    new_commit_sha: &str,
    old_file_shas: &BTreeMap<String, String>,
    new_file_shas: &BTreeMap<String, String>,
) -> RepoDelta {
    let old_keys: BTreeSet<&String> = old_file_shas.keys().collect();
    let new_keys: BTreeSet<&String> = new_file_shas.keys().collect();

    let added_files: Vec<String> = new_keys
        .difference(&old_keys)
        .map(|s| (*s).clone())
        .collect();
    let removed_files: Vec<String> = old_keys
        .difference(&new_keys)
        .map(|s| (*s).clone())
        .collect();
    let modified_files: Vec<String> = old_keys
        .intersection(&new_keys)
        .filter(|path| old_file_shas.get(**path) != new_file_shas.get(**path))
        .map(|s| (*s).clone())
        .collect();

    let has_changes = !added_files.is_empty()
        || !removed_files.is_empty()
        || !modified_files.is_empty()
        || old_commit_sha != new_commit_sha;

    RepoDelta {
        repo_url: repo_url.to_string(),
        old_commit_sha: old_commit_sha.to_string(),
        new_commit_sha: new_commit_sha.to_string(),
        added_files,
        modified_files,
        removed_files,
        has_changes,
    }
}
