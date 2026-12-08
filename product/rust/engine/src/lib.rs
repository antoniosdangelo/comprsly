//! Comprsly engine, Rust port. Not in production: the Python app is what ships.
//! Offsets are character positions, the same unit the Python engine uses.

mod wiki;

use regex::Regex;
use std::collections::HashMap;
use std::sync::OnceLock;

#[derive(Debug, Clone, PartialEq)]
pub struct Suggestion {
    pub start: usize,
    pub end: usize,
    pub original: String,
    pub replacement: String,
    pub tier: u8,
    pub label: String,
}

struct Tables {
    misspellings: HashMap<String, &'static str>,
    phrases: Vec<(u8, Regex, &'static str, &'static str)>,
    word: Regex,
}

fn tables() -> &'static Tables {
    static T: OnceLock<Tables> = OnceLock::new();
    T.get_or_init(|| Tables {
        misspellings: wiki::misspellings().into_iter().collect(),
        phrases: wiki::phrases()
            .into_iter()
            .map(|p| {
                let words: Vec<String> = p.typed.split_whitespace().map(regex::escape).collect();
                let re = Regex::new(&format!(r"(?i)\b{}\b", words.join(r"\s+"))).unwrap();
                (p.tier, re, p.right, p.label)
            })
            .collect(),
        word: Regex::new(r"[A-Za-z']{1,20}").unwrap(),
    })
}

/// Uppercase the first letter of `right` when the original started upper.
fn apply_case(first_upper: bool, right: &str) -> String {
    let mut c = right.chars();
    match (first_upper, c.next()) {
        (true, Some(f)) => f.to_uppercase().chain(c).collect(),
        _ => right.to_string(),
    }
}

fn overlaps(start: usize, end: usize, spans: &[(usize, usize)]) -> bool {
    spans.iter().any(|&(s, e)| start < e && end > s)
}

/// Wiki phrases first, then wiki misspellings that do not sit inside a phrase.
pub fn analyze(text: &str) -> Vec<Suggestion> {
    let t = tables();
    // byte offset -> character offset
    let chars: HashMap<usize, usize> =
        text.char_indices().enumerate().map(|(i, (b, _))| (b, i)).chain([(text.len(), text.chars().count())]).collect();
    let mut out = Vec::new();
    let mut claimed: Vec<(usize, usize)> = Vec::new();

    for (tier, re, right, label) in &t.phrases {
        for m in re.find_iter(text) {
            let (s, e) = (chars[&m.start()], chars[&m.end()]);
            let first_upper = m.as_str().chars().next().is_some_and(|c| c.is_uppercase());
            let fixed = apply_case(first_upper, right);
            if m.as_str() == fixed || overlaps(s, e, &claimed) {
                continue;
            }
            claimed.push((s, e));
            out.push(Suggestion {
                start: s,
                end: e,
                original: m.as_str().to_string(),
                replacement: fixed,
                tier: *tier,
                label: label.to_string(),
            });
        }
    }
    for m in t.word.find_iter(text) {
        let Some(right) = t.misspellings.get(&m.as_str().to_lowercase()) else { continue };
        let (s, e) = (chars[&m.start()], chars[&m.end()]);
        if overlaps(s, e, &claimed) {
            continue;
        }
        let first_upper = m.as_str().chars().next().is_some_and(|c| c.is_uppercase());
        out.push(Suggestion {
            start: s,
            end: e,
            original: m.as_str().to_string(),
            replacement: apply_case(first_upper, right),
            tier: 1,
            label: "Fix spelling".into(),
        });
    }
    out.sort_by_key(|s| s.start);
    out
}

/// The text with every Tier 1 and Tier 2 fix applied, the way the app's Apply does.
pub fn apply_default(text: &str) -> String {
    let mut chars: Vec<char> = text.chars().collect();
    for s in analyze(text).iter().rev().filter(|s| s.tier <= 2) {
        chars.splice(s.start..s.end, s.replacement.chars());
    }
    chars.into_iter().collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_wiki_misspelling_is_fixed_with_its_case_kept() {
        for (wrong, right) in wiki::misspellings() {
            assert_eq!(apply_default(&wrong), *right, "{wrong}");
            let cap = apply_case(true, &wrong);
            assert_eq!(apply_default(&cap), apply_case(true, right), "{cap}");
        }
    }

    #[test]
    fn wiki_phrases_fix_and_review_only_ones_wait() {
        assert_eq!(apply_default("they was late"), "they were late");
        assert_eq!(apply_default("They was late"), "They were late");
                // Tier 3 is offered, never applied by default.
        assert_eq!(apply_default("their going home"), "their going home");
        assert!(analyze("their going home").iter().any(|s| s.tier == 3));
    }

    #[test]
    fn a_phrase_already_right_is_left_alone() {
        assert!(analyze("they were late").is_empty());
    }

    #[test]
    fn offsets_are_characters_not_bytes() {
        let s = analyze("café adress");
        assert_eq!((s[0].start, s[0].end), (5, 11));
    }

    /// The practice corpus needs the whole engine. Rows that are already right must
    /// stay untouched today; the rest are counted so the gap shows as it closes.
    #[test]
    fn practice_rows_progress() {
        let (mut pass, mut total) = (0, 0);
        for r in wiki::rows(wiki::PRACTICE).filter(|r| r.len() == 2) {
            total += 1;
            let got = apply_default(r[0]);
            if got == r[1] {
                pass += 1;
            } else {
                assert_ne!(r[0], r[1], "a correct sentence was changed: {}", r[0]);
            }
        }
        println!("practice rows passing: {pass} of {total}");
    }
}
