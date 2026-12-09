//! Comprsly engine, Rust port. Not in production: the Python app is what ships.
//! Each rule is a port of the Python rule of the same name in
//! product/backend/suggestion_engine.py, and the golden test checks the two agree.
//! Offsets are character positions, the same unit the Python engine uses.

mod confusables;
mod punctuation;
pub mod speller;
mod tables;
mod trims;
mod wiki;

use speller::Speller;

use fancy_regex::Regex;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

#[derive(Debug, Clone, PartialEq)]
pub struct Suggestion {
    pub kind: &'static str,
    pub label: String,
    pub start: usize,
    pub end: usize,
    pub original: String,
    pub replacement: String,
    pub tier: u8,
}

type Spans = Vec<(usize, usize)>;

/// The text as characters, with a byte to character map for regex matches.
struct Txt<'a> {
    s: &'a str,
    c: Vec<char>,
    b2c: Vec<usize>,
}

impl<'a> Txt<'a> {
    fn new(s: &'a str) -> Self {
        let mut b2c = vec![0; s.len() + 1];
        for (i, (b, _)) in s.char_indices().enumerate() {
            b2c[b] = i;
        }
        let n = s.chars().count();
        b2c[s.len()] = n;
        Txt { s, c: s.chars().collect(), b2c }
    }
    fn sub(&self, a: usize, b: usize) -> String {
        self.c[a..b].iter().collect()
    }
    /// Every match as (start, end, groups), in characters.
    fn caps(&self, re: &Regex) -> Vec<Vec<Option<(usize, usize)>>> {
        re.captures_iter(self.s)
            .filter_map(Result::ok)
            .map(|c| c.iter().map(|g| g.map(|m| (self.b2c[m.start()], self.b2c[m.end()]))).collect())
            .collect()
    }
    fn spans(&self, re: &Regex) -> Spans {
        re.find_iter(self.s).filter_map(Result::ok).map(|m| (self.b2c[m.start()], self.b2c[m.end()])).collect()
    }
}

fn overlaps(start: usize, end: usize, spans: &[(usize, usize)]) -> bool {
    spans.iter().any(|&(s, e)| start < e && end > s)
}

fn upper_first(s: &str) -> String {
    let mut c = s.chars();
    match c.next() {
        Some(f) => f.to_uppercase().chain(c).collect(),
        None => String::new(),
    }
}

fn apply_case(first_upper: bool, right: &str) -> String {
    if first_upper { upper_first(right) } else { right.to_string() }
}

fn starts_upper(s: &str) -> bool {
    s.chars().next().is_some_and(char::is_uppercase)
}

fn grammar(kind: &'static str, label: &str, start: usize, end: usize, original: String, replacement: String) -> Suggestion {
    Suggestion { kind, label: label.to_string(), start, end, original, replacement, tier: 0 }
}

struct Rules {
    protection: Vec<Regex>,
    unsafe_punct: Vec<Regex>,
    contraction_re: Regex,
    contractions: HashMap<String, String>,
    lower_i: Regex,
    sentence_start: Regex,
    abbreviations: HashSet<String>,
    word: Regex,
    letters: Regex,
    spelling: HashMap<String, String>,
    known_correct: HashSet<String>,
    common: HashSet<String>,
    foreign: HashSet<String>,
    i_merge: HashSet<String>,
    qwerty: HashMap<String, String>,
    unicode_words: Regex,
    phrases: Vec<(u8, Regex, &'static str, &'static str)>,
    wh: HashSet<String>,
    aux: HashSet<String>,
    subject: HashSet<String>,
    exclaim: HashSet<String>,
    wh_contractions: HashSet<String>,
    filler_openers: HashSet<String>,
    coord: HashSet<String>,
    splice_reach: usize,
}

fn rules() -> &'static Rules {
    static R: OnceLock<Rules> = OnceLock::new();
    R.get_or_init(|| {
        // Hand-checked table first; the wiki only adds words it does not have.
        let mut spelling: HashMap<String, String> = wiki::rows(include_str!("../data/spelling_hand.tsv"))
            .filter(|r| r.len() == 2)
            .map(|r| (r[0].to_string(), r[1].to_string()))
            .collect();
        for (k, v) in wiki::misspellings() {
            spelling.entry(k).or_insert_with(|| v.to_string());
        }
        Rules {
            protection: tables::patterns("_PROTECTION_PATTERNS"),
            unsafe_punct: tables::patterns("_TERMINAL_PUNCT_UNSAFE_PATTERNS"),
            contraction_re: tables::pattern("_CONTRACTION_RE"),
            contractions: tables::map("_CONTRACTIONS"),
            lower_i: tables::pattern("_LOWER_I_RE"),
            sentence_start: tables::pattern("_SENTENCE_START_RE"),
            abbreviations: tables::words("_ABBREVIATIONS"),
            word: tables::pattern("_WORD_TOKEN_RE"),
            letters: Regex::new(r"[A-Za-z']+").unwrap(),
            spelling,
            known_correct: tables::words("_KNOWN_CORRECT_WORDS"),
            common: tables::words("_COMMON_WORDS"),
            foreign: tables::words("_FOREIGN_FUNCTION_WORDS"),
            i_merge: tables::words("_I_MERGE_PRECEDERS"),
            qwerty: tables::map("_QWERTY_NEIGHBORS"),
            unicode_words: Regex::new(r"[^\W\d_]{1,20}").unwrap(),
            phrases: wiki::phrases()
                .into_iter()
                .map(|p| {
                    let words: Vec<String> = p.typed.split_whitespace().map(|w| fancy_regex::escape(w).into_owned()).collect();
                    let re = Regex::new(&format!(r"(?i)\b{}\b", words.join(r"\s+"))).unwrap();
                    (p.tier, re, p.right, p.label)
                })
                .collect(),
            wh: tables::words("_WH_WORDS"),
            aux: tables::words("_AUX_WORDS"),
            subject: tables::words("_SUBJECT_WORDS"),
            exclaim: tables::words("_EXCLAM_OPENERS"),
            wh_contractions: tables::words("_WH_CONTRACTIONS"),
            filler_openers: tables::words("_FILLER_OPENERS"),
            coord: tables::words("_COORD_OPENERS"),
            splice_reach: tables::number("_SPLICE_OPENER_REACH"),
        }
    })
}

fn protected_spans(t: &Txt) -> Spans {
    let mut v: Spans = rules().protection.iter().flat_map(|re| t.spans(re)).collect();
    v.sort();
    v
}

fn find_contractions(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let r = rules();
    let mut out = vec![];
    for g in t.caps(&r.contraction_re) {
        let (s, e) = g[0].unwrap();
        if overlaps(s, e, protected) {
            continue;
        }
        let (ws, we) = g[1].unwrap();
        let word = t.sub(ws, we);
        let mut fixed = r.contractions[&word.to_lowercase()].clone();
        if starts_upper(&word) {
            fixed = upper_first(&fixed);
        }
        out.push(grammar("grammar", "Add the missing apostrophe", s, e, t.sub(s, e), fixed));
    }
    out
}

fn find_lowercase_i(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    t.spans(&rules().lower_i)
        .into_iter()
        .filter(|&(s, e)| !overlaps(s, e, protected))
        .map(|(s, e)| grammar("grammar", "Capitalize I", s, e, t.sub(s, e), "I".into()))
        .collect()
}

fn preceded_by_abbreviation(t: &Txt, period: usize) -> bool {
    let mut i = period as isize - 1;
    while i >= 0 && (t.c[i as usize].is_alphabetic() || t.c[i as usize] == '.') {
        i -= 1;
    }
    let word: String = t.sub((i + 1) as usize, period).to_lowercase();
    if word.is_empty() {
        return false;
    }
    if word.chars().count() == 1 && word.chars().all(char::is_alphabetic) {
        return true;
    }
    rules().abbreviations.contains(&word)
}

fn find_capitalization(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let mut out = vec![];
    for g in t.caps(&rules().sentence_start) {
        let (ms, _) = g[0].unwrap();
        let (letter, _) = g[1].unwrap();
        let boundary = if ms < letter { Some(t.c[ms]) } else { None };
        if boundary == Some('.') && preceded_by_abbreviation(t, ms) {
            continue;
        }
        if boundary.is_some() && overlaps(ms, ms + 1, protected) {
            continue;
        }
        if overlaps(letter, letter + 1, protected) {
            continue;
        }
        let ch = t.c[letter];
        out.push(grammar("grammar", "Capitalize the start of a sentence", letter, letter + 1, ch.to_string(), ch.to_uppercase().collect()));
    }
    out
}

fn clause_words(clause: &str) -> Vec<String> {
    let r = rules();
    let lower = clause.to_lowercase();
    let words: Vec<String> = r.letters.find_iter(&lower).filter_map(Result::ok).map(|m| m.as_str().trim_matches('\'').to_string()).collect();
    let skip = words.iter().take_while(|w| r.filler_openers.contains(*w)).count();
    words[skip..].to_vec()
}

fn classify_clause(words: &[String]) -> char {
    let r = rules();
    let Some(w0) = words.first().map(String::as_str) else { return '.' };
    let w1 = words.get(1).map(String::as_str).unwrap_or("");
    if r.exclaim.contains(w0) {
        return '!';
    }
    if w0 == "what" && (w1 == "a" || w1 == "an") {
        return '!';
    }
    if r.wh_contractions.contains(w0) {
        return '?';
    }
    if r.wh.contains(w0) {
        if w0 == "how" && w1 == "to" {
            return '.';
        }
        return if r.aux.contains(w1) { '?' } else { '.' };
    }
    if r.aux.contains(w0) && r.subject.contains(w1) {
        if (w0 == "do" || w0 == "have") && ["this", "that", "these", "those", "it"].contains(&w1) {
            return '.';
        }
        return '?';
    }
    '.'
}

fn infer_terminal_mark(sentence: &str) -> char {
    let r = rules();
    // re.split(r";|,(?!\d)"): a comma followed by a digit does not split.
    let chars: Vec<char> = sentence.chars().collect();
    let mut clauses = vec![];
    let mut cur = String::new();
    for (i, &ch) in chars.iter().enumerate() {
        let split = ch == ';' || (ch == ',' && !chars.get(i + 1).is_some_and(|c| c.is_ascii_digit()));
        if split {
            clauses.push(std::mem::take(&mut cur));
        } else {
            cur.push(ch);
        }
    }
    clauses.push(cur);
    let clauses: Vec<String> = clauses.into_iter().filter(|c| !c.trim().is_empty()).collect();
    if clauses.len() >= 2 {
        let total = r.letters.find_iter(sentence).count();
        if clauses.len() >= 3 || total > r.splice_reach {
            for clause in clauses.iter().rev() {
                let words = clause_words(clause);
                if words.is_empty() || r.coord.contains(&words[0]) {
                    continue;
                }
                return classify_clause(&words);
            }
            return '.';
        }
    }
    classify_clause(&clause_words(sentence))
}

fn find_terminal_punctuation(t: &Txt) -> Vec<Suggestion> {
    let stripped = t.s.trim_end();
    let st = Txt::new(stripped);
    let Some(&last) = st.c.last() else { return vec![] };
    if ".!?:;,\"')]}".contains(last) || !last.is_alphabetic() {
        return vec![];
    }
    if stripped.split_whitespace().count() < 3 {
        return vec![];
    }
    let pos = st.c.len() - 1;
    let unsafe_spans: Spans = rules().unsafe_punct.iter().flat_map(|re| st.spans(re)).collect();
    if overlaps(pos, pos + 1, &unsafe_spans) {
        return vec![];
    }
    let from = st.c.iter().rposition(|c| ".!?\n".contains(*c)).map_or(0, |i| i + 1);
    let mark = infer_terminal_mark(&st.sub(from, st.c.len()));
    let label = match mark {
        '?' => "End the question with a question mark",
        '!' => "End with an exclamation point",
        _ => "End the sentence with a period",
    };
    vec![grammar("grammar", label, pos, pos + 1, last.to_string(), format!("{last}{mark}"))]
}

fn find_wiki_phrases(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let mut out = vec![];
    for (tier, re, right, label) in &rules().phrases {
        for (s, e) in t.spans(re) {
            if overlaps(s, e, protected) {
                continue;
            }
            let typed = t.sub(s, e);
            let fixed = apply_case(starts_upper(&typed), right);
            if typed == fixed {
                continue;
            }
            let mut g = grammar("grammar", label, s, e, typed, fixed);
            g.tier = *tier;
            out.push(g);
        }
    }
    out
}

fn typo_distance(typed: &str, cand: &str) -> usize {
    let q = &rules().qwerty;
    let a: Vec<char> = typed.to_lowercase().chars().collect();
    let b: Vec<char> = cand.to_lowercase().chars().collect();
    let adjacent = |x: char, y: char| q.get(&x.to_string()).is_some_and(|n| n.contains(y));
    let mut prev2: Option<Vec<usize>> = None;
    let mut prev: Vec<usize> = (0..=b.len()).collect();
    for i in 1..=a.len() {
        let mut cur = vec![0; b.len() + 1];
        cur[0] = i;
        for j in 1..=b.len() {
            let cost = if a[i - 1] == b[j - 1] { 0 } else if adjacent(a[i - 1], b[j - 1]) { 1 } else { 2 };
            cur[j] = (prev[j] + 1).min(cur[j - 1] + 1).min(prev[j - 1] + cost);
            if let Some(p2) = &prev2 {
                if i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1] {
                    cur[j] = cur[j].min(p2[j - 2] + 1);
                }
            }
        }
        prev2 = Some(std::mem::replace(&mut prev, cur));
    }
    prev[b.len()]
}

fn best_typo_candidate(typed: &str, cands: &[String]) -> Option<String> {
    let r = rules();
    let usable: Vec<&String> = cands.iter().filter(|c| c.as_str() != typed).collect();
    let usable = if usable.is_empty() { cands.iter().collect() } else { usable };
    let t = typed.to_lowercase();
    usable
        .into_iter()
        .enumerate()
        .min_by_key(|(i, c)| {
            let c = c.to_lowercase();
            let first_changed = if !t.is_empty() && !c.is_empty() && t.chars().next() == c.chars().next() { 0 } else { 2 };
            (typo_distance(&t, &c) + first_changed, usize::from(!r.common.contains(&c)), *i)
        })
        .map(|(_, c)| c.clone())
}

fn dropped_space_before_i(word: &str) -> Option<String> {
    let chars: Vec<char> = word.chars().collect();
    if chars.len() < 3 || chars.last()?.to_lowercase().next() != Some('i') {
        return None;
    }
    let prefix: String = chars[..chars.len() - 1].iter().collect();
    if !rules().i_merge.contains(&prefix.to_lowercase()) {
        return None;
    }
    Some(apply_case(starts_upper(word), &prefix) + " I")
}

fn find_spelling(t: &Txt, protected: &Spans, speller: Option<&dyn Speller>) -> Vec<Suggestion> {
    let r = rules();
    let flagged = speller.map(|sp| sp.check(t.s)).unwrap_or_default();
    // Not English: nearly every word is flagged, so offer nothing.
    let words: Vec<String> = r.unicode_words.find_iter(t.s).filter_map(Result::ok).map(|m| m.as_str().to_lowercase()).collect();
    if words.len() >= 4 && flagged.len() >= 3 {
        let ratio = flagged.len() as f64 / words.len() as f64;
        let foreign: HashSet<&String> = words.iter().filter(|w| r.foreign.contains(*w)).collect();
        if ratio >= 0.75 || (ratio >= 0.40 && foreign.len() >= 2) {
            return vec![];
        }
    }
    let mut out = vec![];
    let mut claimed: Spans = vec![];
    for (s, e) in t.spans(&r.word) {
        let word = t.sub(s, e);
        let Some(right) = r.spelling.get(&word.to_lowercase()) else { continue };
        if overlaps(s, e, protected) {
            continue;
        }
        out.push(grammar("spelling", "Fix spelling", s, e, word.clone(), apply_case(starts_upper(&word), right)));
        claimed.push((s, e));
    }
    for (s, e, word, sugg) in flagged {
        if overlaps(s, e, protected) || overlaps(s, e, &claimed) || r.known_correct.contains(&word.to_lowercase()) {
            continue;
        }
        let Some(best) = dropped_space_before_i(&word).or_else(|| best_typo_candidate(&word, &sugg)) else { continue };
        if best.is_empty() {
            continue;
        }
        out.push(grammar("spelling", "Fix spelling", s, e, word, best));
    }
    out
}

/// Stamp a tier on suggestions that do not carry their own.
fn tag(mut v: Vec<Suggestion>, tier: u8) -> Vec<Suggestion> {
    for s in &mut v {
        if s.tier == 0 {
            s.tier = tier;
        }
    }
    v
}

fn spans_of(v: &[Suggestion]) -> Spans {
    v.iter().map(|s| (s.start, s.end)).collect()
}

/// Every suggestion for `text`, using the OS spell checker when there is one.
pub fn analyze(text: &str) -> Vec<Suggestion> {
    analyze_with(text, speller::os())
}

/// Every suggestion for `text`, in the same order and with the same tiers as Python.
pub fn analyze_with(text: &str, speller: Option<&dyn Speller>) -> Vec<Suggestion> {
    if text.is_empty() {
        return vec![];
    }
    let t = Txt::new(text);
    let mut protected = protected_spans(&t);
    let mut out = vec![];
    out.extend(tag(trims::find_fillers(&t, &protected), 3));
    out.extend(tag(trims::find_spoken_fillers(&t, &protected), 3));
    out.extend(tag(trims::find_verbose(&t, &protected), 3));
    out.extend(tag(trims::find_redundant_sentences(&t, &protected), 3));
    out.extend(tag(punctuation::find_repeated_words(&t, &protected), 1));
    out.extend(tag(punctuation::find_missing_spaces(&t, &protected), 1));
    out.extend(tag(punctuation::find_space_before_punct(&t, &protected), 1));
    out.extend(tag(punctuation::find_doubled_commas(&t, &protected), 1));
    out.extend(tag(confusables::find_a_an(&t, &protected), 2));
    out.extend(tag(find_lowercase_i(&t, &protected), 1));
    out.extend(tag(find_capitalization(&t, &protected), 1));
    out.extend(tag(punctuation::find_comma_after_intro(&t, &protected), 1));
    out.extend(tag(find_terminal_punctuation(&t), 1));
    // Confusables claim their spans first, so "he dont" is not also given a plain apostrophe.
    let confusables = tag(confusables::find_confusables(&t, &protected), 3);
    protected.extend(spans_of(&confusables));
    out.extend(confusables);
    let wiki = tag(find_wiki_phrases(&t, &protected), 3);
    protected.extend(spans_of(&wiki));
    out.extend(wiki);
    let contractions = tag(find_contractions(&t, &protected), 2);
    // Space fixes claim their spans before per-word spelling, so "tak eto" is not "take ego".
    let mut claimed = protected.clone();
    claimed.extend(spans_of(&contractions));
    out.extend(contractions);
    let orphan = tag(punctuation::find_orphan_joins(&t, &claimed, speller), 1);
    claimed.extend(spans_of(&orphan));
    out.extend(orphan);
    let spacing = tag(punctuation::find_misplaced_spaces(&t, &claimed, speller), 1);
    claimed.extend(spans_of(&spacing));
    out.extend(spacing);
    let spelling_protected = claimed;
    out.extend(tag(find_spelling(&t, &spelling_protected, speller), 1));

    // A spelling fix on the last word swallows the end mark: fold the mark into it.
    let end_pos = text.trim_end().chars().count();
    let term = out.iter().position(|s| {
        let r: Vec<char> = s.replacement.chars().collect();
        s.kind == "grammar"
            && s.end == end_pos
            && s.end - s.start == 1
            && r.len() == 2
            && r[0].to_string() == s.original
            && ".!?".contains(r[1])
    });
    if let Some(ti) = term {
        let (ts, te) = (out[ti].start, out[ti].end);
        if let Some(hi) = out.iter().position(|s| s.kind == "spelling" && s.start <= ts && s.end >= te) {
            let mark = out[ti].replacement.chars().nth(1).unwrap();
            out[hi].replacement.push(mark);
            out.remove(ti);
        }
    }

    // The same edit offered twice: keep one, at the lowest tier on offer.
    let mut seen: HashMap<(usize, usize, String), usize> = HashMap::new();
    let mut deduped: Vec<Suggestion> = vec![];
    for s in out {
        let key = (s.start, s.end, s.replacement.clone());
        if let Some(&i) = seen.get(&key) {
            if s.tier < deduped[i].tier {
                deduped[i] = s;
            }
            continue;
        }
        seen.insert(key, deduped.len());
        deduped.push(s);
    }
    deduped.sort_by_key(|s| s.start);
    deduped
}

fn is_pure_capitalization(s: &Suggestion) -> bool {
    s.original.chars().count() == 1 && s.original != s.replacement && s.original.to_uppercase() == s.replacement
}

fn collapse_spaces(s: &str) -> String {
    let mut out = String::new();
    let mut run = String::new();
    for ch in s.chars() {
        if ch == ' ' || ch == '\t' {
            run.push(ch);
        } else {
            if run.chars().count() >= 2 { out.push(' ') } else { out.push_str(&run) }
            run.clear();
            out.push(ch);
        }
    }
    if run.chars().count() >= 2 { out.push(' ') } else { out.push_str(&run) }
    out
}

fn norm(s: &str) -> String {
    let mut out = String::new();
    let mut in_run = false;
    for ch in s.chars() {
        if ch == ' ' || ch == '\t' {
            if !in_run {
                out.push(' ');
            }
            in_run = true;
        } else {
            in_run = false;
            out.push(ch);
        }
    }
    out
}

/// Apply chosen suggestions in one pass. Port of Python apply_suggestions.
pub fn apply_suggestions(text: &str, suggestions: &[Suggestion]) -> String {
    let src: Vec<char> = text.chars().collect();
    let slice = |a: usize, b: usize| -> String { src.get(a..b).map(|x| x.iter().collect()).unwrap_or_default() };
    let mut ordered: Vec<&Suggestion> = suggestions.iter().filter(|s| s.original == slice(s.start, s.end)).collect();
    ordered.sort_by_key(|s| (s.start, std::cmp::Reverse(s.end - s.start)));
    let mut kept: Vec<Suggestion> = vec![];
    let mut last_end: isize = -1;
    for s in ordered {
        if (s.start as isize) < last_end {
            if is_pure_capitalization(s) {
                if let Some(k) = kept.iter_mut().find(|k| k.start == s.start) {
                    let mut r: Vec<char> = k.replacement.chars().collect();
                    if let Some(i) = r.iter().position(|c| c.is_alphabetic()) {
                        let up: Vec<char> = r[i].to_uppercase().collect();
                        r.splice(i..=i, up);
                        k.replacement = r.into_iter().collect();
                    }
                }
            }
            continue;
        }
        kept.push(s.clone());
        last_end = s.end as isize;
    }

    let mut out = src.clone();
    for i in (0..kept.len()).rev() {
        let s = &kept[i];
        out.splice(s.start..s.end, s.replacement.chars());
        let floor = if i > 0 { kept[i - 1].end } else { 0 };
        let mut lo = s.start;
        while lo > floor && (out[lo - 1] == ' ' || out[lo - 1] == '\t') {
            lo -= 1;
        }
        let mut hi = s.start + s.replacement.chars().count();
        while hi < out.len() && (out[hi] == ' ' || out[hi] == '\t') {
            hi += 1;
        }
        let seam: String = collapse_spaces(&out[lo..hi].iter().collect::<String>());
        out.splice(lo..hi, seam.chars());
    }
    let mut strict = src.clone();
    for s in kept.iter().rev() {
        strict.splice(s.start..s.end, s.replacement.chars());
    }
    let out: String = out.into_iter().collect();
    let strict: String = strict.into_iter().collect();
    if norm(&out) != norm(&strict) {
        return text.to_string();
    }
    let lead = &text[..text.len() - text.trim_start().len()];
    let trail = &text[text.trim_end().len()..];
    format!("{lead}{}{trail}", out.trim())
}

/// The text with every Tier 1 and Tier 2 fix applied, the way the app's Apply does.
pub fn apply_default(text: &str) -> String {
    apply_default_with(text, speller::os())
}

pub fn apply_default_with(text: &str, speller: Option<&dyn Speller>) -> String {
    let chosen: Vec<Suggestion> = analyze_with(text, speller).into_iter().filter(|s| s.tier <= 2).collect();
    apply_suggestions(text, &chosen)
}

#[cfg(test)]
mod tests;
