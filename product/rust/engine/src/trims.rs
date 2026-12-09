//! Ports of the style trims: _find_filler_suggestions, _find_spoken_filler_suggestions,
//! _find_verbose_suggestions, _find_redundant_sentence_suggestions, and the
//! capital they leave owed (_capitalize_after_deletion).

use super::{grammar, overlaps, preceded_by_abbreviation, tables, upper_first, Spans, Suggestion, Txt};
use fancy_regex::Regex;
use std::collections::HashSet;
use std::sync::OnceLock;

struct T {
    fillers: Vec<Regex>,
    spoken: Regex,
    verbose: Vec<(Regex, String)>,
    sentence: Regex,
}

fn tb() -> &'static T {
    static X: OnceLock<T> = OnceLock::new();
    X.get_or_init(|| T {
        fillers: tables::list("FILLER_PHRASES")
            .iter()
            .map(|p| Regex::new(&format!(r"(?i)\b{}\b", fancy_regex::escape(p))).unwrap())
            .collect(),
        spoken: tables::pattern("_SPOKEN_FILLER_RE"),
        verbose: tables::replacements("VERBOSE_REPLACEMENTS"),
        sentence: tables::pattern("_SENTENCE_RE"),
    })
}

/// Python estimate_tokens: about 4 characters per token, rounded up.
fn tokens(s: &str) -> usize {
    s.trim().chars().count().div_ceil(4)
}

/// Python _make_suggestion: a trim only counts when it saves a token.
fn trim(kind: &'static str, label: &str, t: &Txt, s: usize, e: usize, right: &str) -> Option<Suggestion> {
    let original = t.sub(s, e);
    (tokens(&original) > tokens(right)).then(|| grammar(kind, label, s, e, original, right.to_string()))
}

pub(crate) fn at_sentence_start(t: &Txt, pos: usize) -> bool {
    let mut i = pos;
    while i > 0 && t.c[i - 1].is_whitespace() {
        i -= 1;
    }
    if i == 0 {
        return true;
    }
    let c = t.c[i - 1];
    ".!?".contains(c) && !(c == '.' && preceded_by_abbreviation(t, i - 1))
}

fn capitalize_after_deletion(t: &Txt, start: usize, end: usize, protected: &Spans) -> Option<Suggestion> {
    if !at_sentence_start(t, start) {
        return None;
    }
    let mut pos = end;
    while pos < t.c.len() && t.c[pos].is_whitespace() {
        pos += 1;
    }
    if pos >= t.c.len() || !t.c[pos].is_ascii_lowercase() || overlaps(pos, pos + 1, protected) {
        return None;
    }
    let ch = t.c[pos];
    Some(grammar("grammar", "Capitalize the start of a sentence", pos, pos + 1, ch.to_string(), ch.to_uppercase().to_string()))
}

/// Take the punctuation a deleted phrase leaves stranded.
fn widen_over_punctuation(t: &Txt, start: usize, end: usize) -> (usize, usize) {
    let mut b = start;
    while b > 0 && t.c[b - 1].is_whitespace() {
        b -= 1;
    }
    let after = &t.c[end..];
    if b > 0 && t.c[b - 1] == ',' {
        let next = after.iter().find(|c| !c.is_whitespace());
        if next.is_none_or(|c| ".!?".contains(*c)) {
            return (b - 1, end);
        }
    } else if b == 0 || ".!?".contains(t.c[b - 1]) {
        let sp = after.iter().take_while(|c| **c == ' ' || **c == '\t').count();
        let marks = after[sp..].iter().take_while(|c| ".!?,;:".contains(**c)).count();
        if marks > 0 {
            return (b, end + sp + marks);
        }
    }
    (start, end)
}

pub(crate) fn find_fillers(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let mut out = vec![];
    for re in &tb().fillers {
        for (s, e) in t.spans(re) {
            if overlaps(s, e, protected) {
                continue;
            }
            let (s, e) = widen_over_punctuation(t, s, e);
            if let Some(x) = trim("filler", "Drop the pleasantries", t, s, e, "") {
                out.push(x);
                out.extend(capitalize_after_deletion(t, s, e, protected));
            }
        }
    }
    out
}

fn is_negative_uh_uh(t: &Txt, start: usize, end: usize, word: &str) -> bool {
    if word.to_lowercase() != "uh" {
        return false;
    }
    let dash = |c: &char| c.is_whitespace() || *c == '-';
    let gap = t.c[..start].iter().rev().take_while(|c| dash(c)).count();
    let b = start - gap;
    if gap > 0 && b >= 2 && t.sub(b - 2, b).eq_ignore_ascii_case("uh") {
        return true;
    }
    let gap = t.c[end..].iter().take_while(|c| dash(c)).count();
    let a = end + gap;
    gap > 0 && a + 2 <= t.c.len() && t.sub(a, a + 2).eq_ignore_ascii_case("uh") && !t.c.get(a + 2).is_some_and(|c| c.is_alphanumeric() || *c == '_')
}

pub(crate) fn find_spoken_fillers(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let mut out = vec![];
    let mut claimed: Spans = vec![];
    let n = t.c.len();
    for (start, end) in t.spans(&tb().spoken) {
        if overlaps(start, end, protected) || overlaps(start, end, &claimed) {
            continue;
        }
        if is_negative_uh_uh(t, start, end, &t.sub(start, end)) {
            continue;
        }
        // trail: \s*,\s* after; lead: a comma with only spaces up to the filler.
        let ws_after = t.c[end..].iter().take_while(|c| c.is_whitespace()).count();
        let trail = (end + ws_after < n && t.c[end + ws_after] == ',').then(|| {
            let comma = end + ws_after + 1;
            (comma, comma + t.c[comma..].iter().take_while(|c| c.is_whitespace()).count())
        });
        let ws_before = t.c[..start].iter().rev().take_while(|c| c.is_whitespace()).count();
        let lead = (start > ws_before && t.c[start - ws_before - 1] == ',').then(|| start - ws_before - 1);
        let (ds, de) = match (lead, trail) {
            (Some(l), Some((comma, _))) => (l, comma),
            (None, Some((_, all))) => (start, all),
            (Some(l), None) => (l, end),
            (None, None) => {
                if end < n && t.c[end] == ' ' {
                    (start, end + 1)
                } else if start > 0 && t.c[start - 1] == ' ' {
                    (start - 1, end)
                } else {
                    (start, end)
                }
            }
        };
        if overlaps(ds, de, protected) || overlaps(ds, de, &claimed) {
            continue;
        }
        if let Some(x) = trim("filler", "Drop the verbal filler", t, ds, de, "") {
            out.push(x);
            claimed.push((ds, de));
            out.extend(capitalize_after_deletion(t, ds, de, protected));
        }
    }
    out
}

pub(crate) fn find_verbose(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let mut out = vec![];
    for (re, right) in &tb().verbose {
        for (s, e) in t.spans(re) {
            if overlaps(s, e, protected) {
                continue;
            }
            let fixed = if !right.is_empty() && at_sentence_start(t, s) { upper_first(right) } else { right.clone() };
            if let Some(x) = trim("verbose", "Simplify a wordy phrase", t, s, e, &fixed) {
                out.push(x);
                if fixed.is_empty() {
                    out.extend(capitalize_after_deletion(t, s, e, protected));
                }
            }
        }
    }
    out
}

pub(crate) fn find_redundant_sentences(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let matches: Vec<(usize, usize)> =
        t.spans(&tb().sentence).into_iter().filter(|&(s, e)| !t.sub(s, e).trim().is_empty()).collect();
    if matches.len() < 2 {
        return vec![];
    }
    let mut seen: Vec<(String, HashSet<String>)> = vec![];
    let mut out = vec![];
    for (ms, me) in matches {
        let raw = t.sub(ms, me);
        let stripped = raw.trim();
        if stripped.chars().count() < 8 {
            continue;
        }
        let start = ms + raw.chars().count() - raw.trim_start().chars().count();
        let end = start + stripped.chars().count();
        if overlaps(start, end, protected) {
            continue;
        }
        let norm: String = stripped
            .to_lowercase()
            .chars()
            .filter(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == ' ')
            .collect::<String>()
            .trim()
            .to_string();
        let words: HashSet<String> = norm.split_whitespace().map(str::to_string).collect();
        if words.is_empty() {
            continue;
        }
        let dupe = seen.iter().any(|(pn, pw)| {
            *pn == norm || words.intersection(pw).count() as f64 / words.len().max(pw.len()) as f64 >= 0.8
        });
        if dupe {
            out.extend(trim("redundant", "Remove a repeated instruction", t, start, end, ""));
        } else {
            seen.push((norm, words));
        }
    }
    out
}
