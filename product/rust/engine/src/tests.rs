use super::*;
use serde_json::Value;

#[test]
fn every_python_pattern_compiles() {
    let mut bad = vec![];
    for name in tables::every_pattern_name() {
        if std::panic::catch_unwind(|| {
            let v = &tables_value(name);
            if v.is_array() { v.as_array().unwrap().iter().for_each(|p| { tables::compile(p); }) } else { tables::compile(v); }
        })
        .is_err()
        {
            bad.push(name.clone());
        }
    }
    assert!(bad.is_empty(), "patterns that do not compile: {bad:?}");
}

fn tables_value(name: &str) -> Value {
    let all: Value = serde_json::from_str(include_str!("../data/tables.json")).unwrap();
    all[name].clone()
}

#[test]
fn every_wiki_misspelling_is_fixed_with_its_case_kept() {
    for (wrong, right) in wiki::misspellings() {
        if rules().spelling[&wrong] != right {
            continue; // the hand-checked table wins
        }
        let got = analyze_with(&format!("x {wrong} y"), None);
        assert!(got.iter().any(|s| s.replacement == right), "{wrong}");
    }
}

#[test]
fn review_only_phrases_wait() {
    assert!(analyze_with("their going home", None).iter().any(|s| s.tier == 3));
    assert_eq!(apply_default_with("so their going home now", None), "So their going home now.");
}

#[test]
fn offsets_are_characters_not_bytes() {
    let s: Vec<_> = analyze_with("café adress", None).into_iter().filter(|s| s.kind == "spelling").collect();
    assert_eq!((s[0].start, s[0].end), (5, 11));
}

/// Python's answers for every sentence in the Python tests (data/golden.jsonl),
/// and for scrambled copies of them (data/golden_fuzz.jsonl). Every suggestion
/// and every applied text must be exactly what Python gives.
#[test]
fn golden_against_python() {
    golden(include_str!("../data/golden.jsonl"), None, "no spell checker");
    golden(include_str!("../data/golden_fuzz.jsonl"), None, "scrambled, no spell checker");
}

/// Same, with Windows' spell checker on both sides (Python's answers recorded on Windows).
#[cfg(windows)]
#[test]
fn golden_against_python_with_windows_speller() {
    let sp = speller::os().expect("Windows spell checker");
    golden(include_str!("../data/golden_winspell.jsonl"), Some(sp), "Windows spell checker");
    golden(include_str!("../data/golden_fuzz_winspell.jsonl"), Some(sp), "scrambled, Windows spell checker");
}

fn golden(data: &str, sp: Option<&dyn speller::Speller>, name: &str) {
    let (mut total, mut diffs) = (0, vec![]);
    for line in data.lines() {
        let g: Value = serde_json::from_str(line).unwrap();
        let text = g["text"].as_str().unwrap();
        total += 1;
        let want = g["applied"].as_str().unwrap();
        let got = apply_default_with(text, sp);
        let py: Vec<(u64, u64, String, u64, String)> = g["suggestions"]
            .as_array()
            .unwrap()
            .iter()
            .map(|s| {
                let n = |k: &str| s[k].as_u64().unwrap();
                (n("start"), n("end"), s["replacement"].as_str().unwrap().to_string(), n("tier"), s["label"].as_str().unwrap().to_string())
            })
            .collect();
        let rs: Vec<(u64, u64, String, u64, String)> = analyze_with(text, sp)
            .into_iter()
            .map(|s| (s.start as u64, s.end as u64, s.replacement, s.tier as u64, s.label))
            .collect();
        if got != want || py != rs {
            diffs.push(format!("{text:?}\n  applied py {want:?}\n  applied rs {got:?}\n  py {py:?}\n  rs {rs:?}"));
        }
    }
    println!("golden ({name}): {} of {total} identical", total - diffs.len());
    assert!(diffs.is_empty(), "{} differ from Python:\n{}", diffs.len(), diffs.iter().take(10).cloned().collect::<Vec<_>>().join("\n"));
}

#[test]
fn practice_rows_progress() {
    let (mut pass, mut total) = (0, 0);
    for r in wiki::rows(wiki::PRACTICE).filter(|r| r.len() == 2) {
        total += 1;
        if apply_default_with(r[0], None) == r[1] {
            pass += 1;
        } else {
            assert_ne!(r[0], r[1], "a correct sentence was changed: {}", r[0]);
            if std::env::var("SHOW").is_ok() {
                println!("PRACTICE {:?}\n  got  {:?}\n  want {:?}", r[0], apply_default_with(r[0], None), r[1]);
            }
        }
    }
    println!("practice rows passing: {pass} of {total}");
}

#[cfg(windows)]
#[test]
fn windows_speller_finds_a_typo_and_picks_the_keyboard_slip() {
    let got = apply_default("please chekc the reprot tomorow");
    assert_eq!(got, "Please check the report tomorrow.");
}

#[test]
fn confusables_and_articles() {
    // No period: Python's a/an fix on the last word swallows the end mark too. Kept the same on purpose.
    assert_eq!(apply_default_with("he dont know and she have a apple", None), "He doesn't know and she has an apple");
    assert_eq!(apply_default_with("you should of seen it", None), "You should have seen it.");
    // the might of the empire: "might" is a noun here, so "of" stays.
    assert_eq!(apply_default_with("the might of the empire", None), "The might of the empire.");
    // Homophones wait for review (tier 3), so Apply leaves them.
    let s = analyze_with("its better then nothing", None);
    assert!(s.iter().any(|s| s.replacement == "than" && s.tier == 3));
}
