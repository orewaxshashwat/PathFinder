use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;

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
/// Uses a single two-pointer walk over sorted `BTreeMap` iterators (no extra set allocations).
pub fn compute_repo_delta(
    repo_url: &str,
    old_commit_sha: &str,
    new_commit_sha: &str,
    old_file_shas: &BTreeMap<String, String>,
    new_file_shas: &BTreeMap<String, String>,
) -> RepoDelta {
    if old_commit_sha == new_commit_sha && old_file_shas == new_file_shas {
        return RepoDelta {
            repo_url: repo_url.to_string(),
            old_commit_sha: old_commit_sha.to_string(),
            new_commit_sha: new_commit_sha.to_string(),
            added_files: Vec::new(),
            modified_files: Vec::new(),
            removed_files: Vec::new(),
            has_changes: false,
        };
    }

    let mut old_iter = old_file_shas.iter().peekable();
    let mut new_iter = new_file_shas.iter().peekable();
    let mut added_files = Vec::new();
    let mut modified_files = Vec::new();
    let mut removed_files = Vec::new();

    loop {
        match (old_iter.peek(), new_iter.peek()) {
            (Some(&(ok, ov)), Some(&(nk, nv))) => match ok.cmp(nk) {
                std::cmp::Ordering::Less => {
                    removed_files.push(ok.clone());
                    old_iter.next();
                }
                std::cmp::Ordering::Greater => {
                    added_files.push(nk.clone());
                    new_iter.next();
                }
                std::cmp::Ordering::Equal => {
                    if ov != nv {
                        modified_files.push(ok.clone());
                    }
                    old_iter.next();
                    new_iter.next();
                }
            },
            (Some(&(ok, _)), None) => {
                removed_files.push(ok.clone());
                old_iter.next();
            }
            (None, Some(&(nk, _))) => {
                added_files.push(nk.clone());
                new_iter.next();
            }
            (None, None) => break,
        }
    }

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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tree_sha_is_deterministic_and_sensitive_to_changes() {
        let mut a = BTreeMap::new();
        a.insert("app/b.py".to_string(), "222".to_string());
        a.insert("app/a.py".to_string(), "111".to_string());

        let sha1 = compute_tree_sha(&a);
        let mut pairs = [("app/b.py", "222"), ("app/a.py", "111")];
        let sha2 = compute_tree_sha_pairs(&mut pairs);
        assert_eq!(sha1, sha2);

        a.insert("app/a.py".to_string(), "999".to_string());
        assert_ne!(sha1, compute_tree_sha(&a));
    }

    #[test]
    fn repo_delta_tracks_added_modified_and_removed() {
        let old = BTreeMap::from([
            ("a.py".to_string(), "1".to_string()),
            ("old.py".to_string(), "2".to_string()),
        ]);
        let new = BTreeMap::from([
            ("a.py".to_string(), "9".to_string()),
            ("new.py".to_string(), "3".to_string()),
        ]);
        let delta = compute_repo_delta("https://github.com/acme/demo", "c1", "c2", &old, &new);
        assert_eq!(delta.added_files, vec!["new.py"]);
        assert_eq!(delta.modified_files, vec!["a.py"]);
        assert_eq!(delta.removed_files, vec!["old.py"]);
        assert!(delta.has_changes);
    }
}
