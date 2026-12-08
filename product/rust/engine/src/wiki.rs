//! The wiki files. They are the same files the Python app bundles, read at build
//! time so there is one list to grow, not two.

pub struct Phrase {
    pub tier: u8,
    pub typed: &'static str,
    pub right: &'static str,
    pub label: &'static str,
}

const MISSPELLINGS: &str = include_str!("../../../backend/wiki/misspellings.tsv");
const PHRASES: &str = include_str!("../../../backend/wiki/phrases.tsv");
#[cfg(test)]
pub const PRACTICE: &str = include_str!("../../../backend/wiki/practice.tsv");

/// Rows of a TSV file: blank lines and `#` lines skipped, columns split on TAB.
pub fn rows(src: &'static str) -> impl Iterator<Item = Vec<&'static str>> {
    src.lines()
        .map(|l| l.trim_end_matches('\r'))
        .filter(|l| !l.trim().is_empty() && !l.starts_with('#'))
        .map(|l| l.split('\t').collect())
}

pub fn misspellings() -> Vec<(String, &'static str)> {
    rows(MISSPELLINGS)
        .filter(|r| r.len() == 2)
        .map(|r| (r[0].to_lowercase(), r[1]))
        .collect()
}

pub fn phrases() -> Vec<Phrase> {
    rows(PHRASES)
        .filter(|r| r.len() == 4)
        .filter_map(|r| {
            Some(Phrase { tier: r[0].parse().ok()?, typed: r[1], right: r[2], label: r[3] })
        })
        .collect()
}
