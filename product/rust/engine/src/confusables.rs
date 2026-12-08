//! Ports of _find_confusable_suggestions and _find_a_an_suggestions.

use super::{apply_case, grammar, overlaps, tables, Spans, Suggestion, Txt};
use fancy_regex::Regex;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

const PATTERNS: &[&str] = &[
    "_A_AN_RE", "_MODAL_OF_RE", "_SV_DONT_RE", "_SV_HAVE_RE", "_SV_DOESNT_TO_DONT_RE", "_TO_TOO_RE", "_THEN_RE",
    "_YOURE_RE", "_YOURE_GERUND_RE", "_ACCEPT_RE", "_WERE_RE", "_ITS_BEEN_RE", "_ITS_DETERMINER_RE",
    "_ITS_PREDICATE_RE", "_YOURE_TO_YOUR_RE", "_PRINCIPLE_TO_PRINCIPAL_RE", "_LED_TO_LEAD_RE", "_LESS_TO_FEWER_RE",
    "_AFFECT_TO_EFFECT_RE", "_DESERT_TO_DESSERT_RE", "_DISCREET_TO_DISCRETE_RE", "_COMPLIMENT_TO_COMPLEMENT_RE",
    "_STATIONARY_TO_STATIONERY_RE", "_ELICIT_TO_ILLICIT_RE", "_ALLUSION_TO_ILLUSION_RE", "_COUNCIL_TO_COUNSEL_RE",
    "_ENVELOP_TO_ENVELOPE_RE", "_BREATH_RE", "_LOOSE_RE", "_QUIET_TO_QUITE_RE", "_MORAL_TO_MORALE_RE",
    "_PRAY_TO_PREY_RE", "_PEAK_TO_PEEK_RE", "_WAIST_TO_WASTE_RE", "_HANGAR_RE", "_TENANT_TO_TENET_RE",
    "_CORRAL_TO_CORAL_RE", "_UNTIED_TO_UNITED_RE", "_BALE_TO_ABLE_RE", "_CURRANT_TO_CURRENT_RE", "_MANGER_TO_MANAGER_RE",
];
const WORDS: &[&str] = &[
    "_A_AN_AMBIGUOUS", "_A_AN_CONSONANT_SOUND_EXCEPTIONS", "_A_AN_VOWEL_SOUND_EXCEPTIONS", "_VOWEL_LETTERS",
    "_BREATHE_PRECEDERS", "_COMPARATIVE_TRIGGERS", "_COUNSEL_PRECEDERS", "_DESSERT_PRECEDERS", "_HANGER_PRECEDERS",
    "_LEAD_MODIFIER_DETERMINERS", "_LEAD_ROLE_FOLLOWERS", "_LOOKBACK_SKIP_WORDS", "_LOSE_PRECEDERS", "_PLURAL_EXEMPT",
    "_PRINCIPLE_VALUE_ADJECTIVES", "_STATIONERY_FOLLOWERS", "_STATIONERY_PRECEDERS", "_THEN_ACTION_VERBS",
    "_TO_LINKING_PRECEDERS", "_WHERE_CLAUSE_OPENERS", "_WHERE_PRECEDERS",
];

struct Tables {
    re: HashMap<&'static str, Regex>,
    words: HashMap<&'static str, HashSet<String>>,
}

fn tb() -> &'static Tables {
    static T: OnceLock<Tables> = OnceLock::new();
    T.get_or_init(|| Tables {
        re: PATTERNS.iter().map(|n| (*n, tables::pattern(n))).collect(),
        words: WORDS.iter().map(|n| (*n, tables::words(n))).collect(),
    })
}
fn re(n: &str) -> &'static Regex {
    &tb().re[n]
}
fn has(set: &str, w: &str) -> bool {
    tb().words[set].contains(w)
}

fn is_word(c: char, apostrophe: bool) -> bool {
    c.is_alphanumeric() || c == '_' || (apostrophe && c == '\'')
}

/// Python `re.search(r"([\w']+)\s*$", text[:pos])` (or `(\w+)` without the apostrophe), lowercased.
fn prev_word(t: &Txt, pos: usize, apostrophe: bool) -> Option<String> {
    let mut i = pos;
    while i > 0 && t.c[i - 1].is_whitespace() {
        i -= 1;
    }
    let end = i;
    while i > 0 && is_word(t.c[i - 1], apostrophe) {
        i -= 1;
    }
    (i < end).then(|| t.sub(i, end).to_lowercase())
}

/// Python `re.match(r"\s*([A-Za-z']+)", text[pos:])`, or `\s*(\w+)` when `ascii` is false. Case kept.
fn next_word(t: &Txt, pos: usize, ascii: bool) -> Option<String> {
    let mut i = pos;
    while i < t.c.len() && t.c[i].is_whitespace() {
        i += 1;
    }
    let start = i;
    while i < t.c.len() && (if ascii { t.c[i].is_ascii_alphabetic() || t.c[i] == '\'' } else { is_word(t.c[i], false) }) {
        i += 1;
    }
    (i > start).then(|| t.sub(start, i))
}

fn looks_plural(word: &str) -> bool {
    let w = word.to_lowercase();
    let w = w.trim_matches('\'');
    w.chars().count() >= 3 && w.ends_with('s') && !w.ends_with("ss") && !has("_PLURAL_EXEMPT", w)
}

fn trigger_within(t: &Txt, pos: usize, set: &str, max_words: usize) -> bool {
    let before = &t.c[..pos];
    let mut i = before.len();
    while i > 0 && before[i - 1].is_whitespace() {
        if before[i - 1] == '\n' {
            return false;
        }
        i -= 1;
    }
    if i > 0 && ".!?\n".contains(before[i - 1]) {
        return false;
    }
    let words: Vec<String> = before.iter().collect::<String>()
        .split(|c: char| !is_word(c, true)).filter(|w| !w.is_empty()).map(str::to_lowercase).collect();
    let mut checked = 0;
    for w in words.iter().rev() {
        if has(set, w) {
            return true;
        }
        if has("_LOOKBACK_SKIP_WORDS", w) {
            continue;
        }
        checked += 1;
        if checked >= max_words {
            break;
        }
    }
    false
}

pub(crate) fn find_a_an(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let mut out = vec![];
    for g in t.caps(re("_A_AN_RE")) {
        let ((s, e), (a_s, a_e), (w_s, w_e)) = (g[0].unwrap(), g[1].unwrap(), g[2].unwrap());
        if overlaps(s, e, protected) {
            continue;
        }
        let (article, word) = (t.sub(a_s, a_e), t.sub(w_s, w_e));
        let lower = word.to_lowercase();
        if has("_A_AN_AMBIGUOUS", &lower) {
            continue;
        }
        let wants_an = if has("_VOWEL_LETTERS", &t.c[w_s].to_string()) {
            !has("_A_AN_VOWEL_SOUND_EXCEPTIONS", &lower)
        } else {
            has("_A_AN_CONSONANT_SOUND_EXCEPTIONS", &lower)
        };
        if wants_an == (article.to_lowercase() == "an") {
            continue;
        }
        let new = apply_case(t.c[a_s].is_uppercase(), if wants_an { "an" } else { "a" });
        out.push(grammar("grammar", "Fix a/an", s, e, t.sub(s, e), format!("{new}{}{word}", t.sub(a_e, w_s))));
    }
    out
}

const NOUN_READING: &[&str] = &[
    "the", "a", "an", "in", "of", "this", "that", "their", "its", "his", "her", "our", "your", "my", "last", "next",
    "early", "late", "mid",
];
const NOUN_HEADS: &[&str] =
    &["the", "a", "an", "my", "our", "your", "his", "her", "its", "their", "this", "that", "these", "those"];

pub(crate) fn find_confusables(t: &Txt, protected: &Spans) -> Vec<Suggestion> {
    let mut out = vec![];
    let mut add = |s: usize, e: usize, right: &str, label: &str, tier: u8| {
        if overlaps(s, e, protected) {
            return;
        }
        let mut g = grammar("grammar", label, s, e, t.sub(s, e), apply_case(t.c[s].is_uppercase(), right));
        g.tier = tier;
        out.push(g);
    };
    let each = |name: &str| t.caps(re(name));

    // 1. modal + of -> have, unless the modal reads as a noun ("the might of").
    for g in each("_MODAL_OF_RE") {
        let (m1, _) = g[1].unwrap();
        let before = t.sub(0, m1);
        let before = before.trim_end().to_lowercase();
        let prev = before.rsplit(char::is_whitespace).next().unwrap_or("");
        if NOUN_READING.contains(&prev) {
            continue;
        }
        let (s, e) = g[2].unwrap();
        add(s, e, "have", "Use “have”, not “of”", 2);
    }
    // 2. subject-verb agreement.
    for (name, right) in [("_SV_DONT_RE", "doesn't"), ("_SV_HAVE_RE", "has"), ("_SV_DOESNT_TO_DONT_RE", "don't")] {
        for g in each(name) {
            let (s, e) = g[2].unwrap();
            add(s, e, right, "Subject-verb agreement", 2);
        }
    }
    // 3. to -> too after a linking verb, not before a partitive "of".
    for g in each("_TO_TOO_RE") {
        let (s, e) = g[1].unwrap();
        match prev_word(t, s, true) {
            Some(p) if has("_TO_LINKING_PRECEDERS", &p.replace('\'', "")) => {}
            _ => continue,
        }
        let after = g[2].unwrap().1;
        let mut i = after;
        while i < t.c.len() && t.c[i].is_whitespace() {
            i += 1;
        }
        let of = i + 2 <= t.c.len()
            && t.sub(i, i + 2).eq_ignore_ascii_case("of")
            && !t.c.get(i + 2).is_some_and(|&c| is_word(c, false));
        if of {
            continue;
        }
        add(s, e, "too", "Use “too” (excessively)", 0);
    }
    // 4. then -> than right after a comparative, unless an action verb follows.
    for g in each("_THEN_RE") {
        let (s, e) = g[1].unwrap();
        let Some(p) = prev_word(t, s, false) else { continue };
        if !has("_COMPARATIVE_TRIGGERS", &p) {
            continue;
        }
        if p != "rather" {
            let n = next_word(t, e, true).unwrap_or_default().to_lowercase();
            let verb = |w: &str| has("_THEN_ACTION_VERBS", w);
            if verb(&n) || n.strip_suffix("es").is_some_and(verb) || n.strip_suffix('s').is_some_and(verb) {
                continue;
            }
        }
        add(s, e, "than", "Use “than” (comparison)", 0);
    }
    // 5. your -> you're.
    for g in each("_YOURE_RE") {
        let (s, e) = g[1].unwrap();
        add(s, e, "you're", "Use “you’re” (you are)", 0);
    }
    for g in each("_YOURE_GERUND_RE") {
        let Some(f) = next_word(t, g[0].unwrap().1, true) else { continue };
        let fl = f.to_lowercase();
        if NOUN_HEADS.contains(&fl.as_str()) || f.chars().next().is_some_and(char::is_uppercase) || fl.ends_with("'s") {
            continue;
        }
        let (s, e) = g[1].unwrap();
        add(s, e, "you're", "Use “you’re” (you are)", 0);
    }
    // 6. except -> accept.
    for g in each("_ACCEPT_RE") {
        let (s, e) = g[2].unwrap();
        add(s, e, "accept", "Use “accept”, not “except”", 0);
    }
    // 7. were -> where.
    for g in each("_WERE_RE") {
        let (s, e) = g[1].unwrap();
        if !prev_word(t, s, false).is_some_and(|p| has("_WHERE_PRECEDERS", &p)) {
            continue;
        }
        let cs = t.c[..s].iter().rposition(|c| ".!?,;:\n".contains(*c)).map_or(0, |i| i + 1);
        let clause = t.sub(cs, s);
        let plural = clause
            .split(|c: char| !(c.is_ascii_alphabetic() || c == '\''))
            .filter(|w| !w.is_empty())
            .any(looks_plural);
        if plural {
            continue;
        }
        if !next_word(t, e, true).is_some_and(|n| has("_WHERE_CLAUSE_OPENERS", &n.to_lowercase())) {
            continue;
        }
        add(s, e, "where", "Use “where” (location)", 0);
    }
    // 8. its -> it's.
    for (name, label) in [
        ("_ITS_BEEN_RE", "Use “it’s” (it has/is)"),
        ("_ITS_DETERMINER_RE", "Use “it’s” (it is)"),
        ("_ITS_PREDICATE_RE", "Use “it’s” (it is)"),
    ] {
        for g in each(name) {
            let (s, e) = g[1].unwrap();
            add(s, e, "it's", label, 0);
        }
    }
    // 9. you're -> your.
    for g in each("_YOURE_TO_YOUR_RE") {
        let (s, e) = g[1].unwrap();
        add(s, e, "your", "Use “your” (possessive)", 0);
    }
    // 10. principle -> principal, unless a value adjective comes before.
    for g in each("_PRINCIPLE_TO_PRINCIPAL_RE") {
        let (s, e) = g[1].unwrap();
        if prev_word(t, s, true).is_some_and(|p| has("_PRINCIPLE_VALUE_ADJECTIVES", &p)) {
            continue;
        }
        add(s, e, "principal", "Use “principal” (person)", 0);
    }
    // 11. led -> lead in a role-noun phrase.
    for g in each("_LED_TO_LEAD_RE") {
        let (s, e) = g[1].unwrap();
        if !prev_word(t, s, true).is_some_and(|p| has("_LEAD_MODIFIER_DETERMINERS", &p)) {
            continue;
        }
        if next_word(t, g[2].unwrap().1, true).is_some_and(|f| !has("_LEAD_ROLE_FOLLOWERS", &f.to_lowercase())) {
            continue;
        }
        add(s, e, "lead", "Use “lead” (main/principal)", 0);
    }
    // 12. less -> fewer.
    for g in each("_LESS_TO_FEWER_RE") {
        let (s, e) = g[1].unwrap();
        add(s, e, "fewer", "Use “fewer” (countable)", 0);
    }
    // 13. affect -> effect.
    for g in each("_AFFECT_TO_EFFECT_RE") {
        let (s, e) = g[1].unwrap();
        add(s, e, "effect", "Use “effect” (noun)", 0);
    }
    // 14. desert -> dessert after an eating word.
    for g in each("_DESERT_TO_DESSERT_RE") {
        let (s, e) = g[1].unwrap();
        if prev_word(t, s, false).is_some_and(|p| has("_DESSERT_PRECEDERS", &p)) {
            add(s, e, "dessert", "Use “dessert” (food)", 0);
        }
    }
    for (name, right, label) in [
        ("_DISCREET_TO_DISCRETE_RE", "discrete", "Use “discrete” (separate)"),
        ("_COMPLIMENT_TO_COMPLEMENT_RE", "complement", "Use “complement” (completes)"),
    ] {
        for g in each(name) {
            let (s, e) = g[1].unwrap();
            add(s, e, right, label, 0);
        }
    }
    // 17. stationary -> stationery in an office-supplies frame.
    for g in each("_STATIONARY_TO_STATIONERY_RE") {
        let (s, e) = g[1].unwrap();
        let next_hit = next_word(t, e, false).is_some_and(|n| has("_STATIONERY_FOLLOWERS", &n.to_lowercase()));
        if trigger_within(t, s, "_STATIONERY_PRECEDERS", 3) || next_hit {
            add(s, e, "stationery", "Use “stationery” (paper/office supplies)", 0);
        }
    }
    for (name, right, label) in [
        ("_ELICIT_TO_ILLICIT_RE", "illicit", "Use “illicit” (illegal)"),
        ("_ALLUSION_TO_ILLUSION_RE", "illusion", "Use “illusion” (false impression)"),
    ] {
        for g in each(name) {
            let (s, e) = g[1].unwrap();
            add(s, e, right, label, 0);
        }
    }
    // 20. council -> counsel after an advice verb.
    for g in each("_COUNCIL_TO_COUNSEL_RE") {
        let (s, e) = g[1].unwrap();
        if prev_word(t, s, false).is_some_and(|p| has("_COUNSEL_PRECEDERS", &p)) {
            add(s, e, "counsel", "Use “counsel” (advice)", 0);
        }
    }
    for g in each("_ENVELOP_TO_ENVELOPE_RE") {
        let (s, e) = g[1].unwrap();
        add(s, e, "envelope", "Use “envelope” (noun)", 0);
    }
    // 22, 23. breath -> breathe, loose -> lose, after a modal or "to".
    for (name, set, right, label) in [
        ("_BREATH_RE", "_BREATHE_PRECEDERS", "breathe", "Use “breathe” (verb)"),
        ("_LOOSE_RE", "_LOSE_PRECEDERS", "lose", "Use “lose” (verb)"),
    ] {
        for g in each(name) {
            let (s, e) = g[1].unwrap();
            if prev_word(t, s, true).is_some_and(|p| has(set, &p)) {
                add(s, e, right, label, 0);
            }
        }
    }
    for (name, right, label) in [
        ("_QUIET_TO_QUITE_RE", "quite", "Use “quite” (rather)"),
        ("_MORAL_TO_MORALE_RE", "morale", "Use “morale” (spirit/confidence)"),
        ("_PRAY_TO_PREY_RE", "prey", "Use “prey” (victim)"),
        ("_PEAK_TO_PEEK_RE", "peek", "Use “peek” (quick look)"),
        ("_WAIST_TO_WASTE_RE", "waste", "Use “waste” (squander)"),
    ] {
        for g in each(name) {
            let (s, e) = g[1].unwrap();
            add(s, e, right, label, 0);
        }
    }
    // 29. hangar -> hanger near a clothing word.
    for g in each("_HANGAR_RE") {
        let (s, e) = g[1].unwrap();
        if trigger_within(t, s, "_HANGER_PRECEDERS", 3) {
            add(s, e, "hanger", "Use “hanger” (for clothes)", 0);
        }
    }
    for (name, right, label) in [
        ("_TENANT_TO_TENET_RE", "tenet", "Use “tenet” (belief)"),
        ("_CORRAL_TO_CORAL_RE", "coral", "Use “coral” (reef)"),
        ("_UNTIED_TO_UNITED_RE", "united", "Use “united” (proper noun)"),
        ("_BALE_TO_ABLE_RE", "able", "Use “able” (capable)"),
        ("_CURRANT_TO_CURRENT_RE", "current", "Use “current” (present)"),
        ("_MANGER_TO_MANAGER_RE", "manager", "Use “manager” (role)"),
    ] {
        for g in each(name) {
            let (s, e) = g[1].unwrap();
            add(s, e, right, label, 0);
        }
    }
    out
}
