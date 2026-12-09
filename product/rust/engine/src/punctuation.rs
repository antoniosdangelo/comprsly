//! Ports of the spacing and comma rules: repeated word, missing space, space
//! before punctuation, doubled comma, comma after an opener, and the two
//! space-moving fixes that need the spell checker.

use super::{grammar, overlaps, rules, tables, Spans, Suggestion, Txt};
use crate::speller::Speller;
use fancy_regex::Regex;
use std::collections::HashSet;
use std::sync::OnceLock;

struct T {
    repeated: Regex,
    repeated_ok: HashSet<String>,
    missing_space: Regex,
    space_before: Regex,
    doubled_comma: Regex,
    intros: Vec<String>,
    one_letter: HashSet<String>,
    radius: usize,
}

fn tb() -> &'static T {
    static X: OnceLock<T> = OnceLock::new();
    X.get_or_init(|| T {
        repeated: tables::pattern("_REPEATED_WORD_RE"),
        repeated_ok: tables::words("_REPEATED_WORD_ALLOWED"),
        missing_space: tables::pattern("_MISSING_SPACE_RE"),
        space_before: tables::pattern("_SPACE_BEFORE_PUNCT_RE"),
        doubled_comma: tables::pattern("_DOUBLED_COMMA_RE"),
        intros: tables::list("_INTRO_TRANSITIONS"),
        one_letter: tables::words("_ONE_LETTER_WORDS"),
        radius: tables::number("_SPLIT_SEARCH_RADIUS"),
    })
}

pub(crate) fn find_repeated_words(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let mut out = vec![];
    for g in t.caps(&tb().repeated) {
        let ((s, e), (ws, we)) = (g[0].unwrap(), g[1].unwrap());
        let word = t.sub(ws, we);
        if tb().repeated_ok.contains(&word.to_lowercase()) || overlaps(s, e, protected) {
            continue;
        }
        out.push(grammar("grammar", "Remove a repeated word", s, e, t.sub(s, e), word));
    }
    out
}

pub(crate) fn find_missing_spaces(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    t.spans(&tb().missing_space)
        .into_iter()
        .filter(|&(s, e)| !overlaps(s, e, protected))
        .map(|(s, e)| grammar("grammar", "Add a missing space", s, e, t.sub(s, e), format!("{} {}", t.c[s], t.c[s + 1])))
        .collect()
}

pub(crate) fn find_space_before_punct(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    t.spans(&tb().space_before)
        .into_iter()
        .filter(|&(s, e)| !overlaps(s, e, protected))
        .map(|(s, e)| grammar("grammar", "Remove the space before punctuation", s, e, t.sub(s, e), String::new()))
        .collect()
}

pub(crate) fn find_doubled_commas(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    t.spans(&tb().doubled_comma)
        .into_iter()
        .filter(|&(s, e)| !overlaps(s, e + 1, protected))
        .map(|(s, e)| grammar("grammar", "Remove the doubled comma", s, e, t.sub(s, e), String::new()))
        .collect()
}

/// `[A-Za-z']+` at `pos`, after at least one space or tab (`sep` = "[ \t]+") or any whitespace.
fn word_after(t: &Txt, pos: usize, tabs_only: bool) -> Option<(String, usize)> {
    let gap = t.c[pos..].iter().take_while(|c| if tabs_only { **c == ' ' || **c == '\t' } else { c.is_whitespace() }).count();
    if gap == 0 {
        return None;
    }
    let s = pos + gap;
    let len = t.c[s..].iter().take_while(|c| c.is_ascii_alphabetic() || **c == '\'').count();
    (len > 0).then(|| (t.sub(s, s + len), s + len))
}

pub(crate) fn find_comma_after_intro(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let n = t.c.len();
    let mut starts = vec![t.c.iter().take_while(|c| c.is_whitespace()).count()];
    for i in 0..n {
        if ".!?".contains(t.c[i]) {
            let ws = t.c[i + 1..].iter().take_while(|c| c.is_whitespace()).count();
            if ws > 0 {
                starts.push(i + 1 + ws);
            }
        }
    }
    let mut out = vec![];
    for s in starts {
        for phrase in &tb().intros {
            let len = phrase.chars().count();
            if s + len > n || !t.c[s..s + len].iter().zip(phrase.chars()).all(|(a, b)| a.to_lowercase().eq(b.to_lowercase())) {
                continue;
            }
            let after = s + len;
            if after >= n || !(t.c[after] == ' ' || t.c[after] == '\t') {
                break;
            }
            if after + 1 >= n || !t.c[after + 1].is_alphabetic() {
                break;
            }
            if overlaps(s, after, protected) {
                break;
            }
            let w1 = word_after(t, after, true);
            let w2 = w1.as_ref().and_then(|(_, e)| word_after(t, *e, false));
            let w1 = w1.map(|(w, _)| w.to_lowercase()).unwrap_or_default();
            let w2 = w2.map(|(w, _)| w.to_lowercase()).unwrap_or_default();
            let head = w1.split('\'').next().unwrap_or("");
            if phrase == "however" && ["you", "we", "i", "they", "he", "she", "it"].contains(&head) {
                break;
            }
            if (phrase == "thus" && w1 == "far") || (phrase == "also" && w1 == "known" && w2 == "as") {
                break;
            }
            let orig = t.sub(s, after);
            out.push(grammar("grammar", "Add a comma after the opening word", s, after, orig.clone(), orig + ","));
            break;
        }
    }
    out
}

fn tokens(t: &Txt) -> Vec<(String, usize, usize)> {
    t.spans(&rules().word).into_iter().map(|(s, e)| (t.sub(s, e), s, e)).collect()
}

pub(crate) fn find_orphan_joins(t: &Txt, protected: &Spans, sp: Option<&dyn Speller>) -> Vec<Suggestion> {
    let Some(sp) = sp else { return vec![] };
    let mut out = vec![];
    let mut consumed: Spans = vec![];
    let toks = tokens(t);
    for w in toks.windows(2) {
        let ((first, s1, e1), (second, s2, e2)) = (&w[0], &w[1]);
        if t.sub(*e1, *s2) != " " {
            continue;
        }
        let flen = first.chars().count();
        if !(1..=2).contains(&flen) {
            continue;
        }
        let (start, end) = (*s1, *e2);
        if overlaps(start, end, protected) || overlaps(start, end, &consumed) {
            continue;
        }
        let joined = format!("{first}{second}");
        if !(3..=24).contains(&joined.chars().count()) {
            continue;
        }
        if if flen == 1 { tb().one_letter.contains(first) } else { sp.is_correct(first) } {
            continue;
        }
        if sp.is_correct(&joined) {
            out.push(grammar("spelling", "Fix spacing", start, end, t.sub(start, end), joined));
            consumed.push((start, end));
        }
    }
    out
}

pub(crate) fn find_misplaced_spaces(t: &Txt, protected: &Spans, sp: Option<&dyn Speller>) -> Vec<Suggestion> {
    let Some(sp) = sp else { return vec![] };
    let plausible = |p: &str| p.chars().count() != 1 || tb().one_letter.contains(p);
    let mut out = vec![];
    let mut consumed: Spans = vec![];
    let toks = tokens(t);
    for w in toks.windows(2) {
        let ((first, s1, e1), (second, s2, e2)) = (&w[0], &w[1]);
        if t.sub(*e1, *s2) != " " {
            continue;
        }
        let (start, end) = (*s1, *e2);
        if overlaps(start, end, protected) || overlaps(start, end, &consumed) {
            continue;
        }
        if rules().spelling.contains_key(&first.to_lowercase()) || sp.is_correct(first) {
            continue;
        }
        let joined: Vec<char> = format!("{first}{second}").chars().collect();
        if joined.len() > 24 {
            continue;
        }
        let here = first.chars().count();
        let mut cands: Vec<usize> = (1..joined.len()).filter(|&i| i != here && i.abs_diff(here) <= tb().radius).collect();
        cands.sort_by_key(|&i| (i.abs_diff(here), if i > here { 0 } else { 1 }));
        for i in cands {
            let (left, right): (String, String) = (joined[..i].iter().collect(), joined[i..].iter().collect());
            if plausible(&left) && plausible(&right) && sp.is_correct(&left) && sp.is_correct(&right) {
                out.push(grammar("spelling", "Fix spacing", start, end, t.sub(start, end), format!("{left} {right}")));
                consumed.push((start, end));
                break;
            }
        }
    }
    out
}
