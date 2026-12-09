//! Word lists, tables and patterns exported from the Python engine
//! (tools/export_from_python.py), looked up by their Python name.

use fancy_regex::Regex;
use serde_json::Value;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

const TABLES: &str = include_str!("../data/tables.json");

fn all() -> &'static HashMap<String, Value> {
    static T: OnceLock<HashMap<String, Value>> = OnceLock::new();
    T.get_or_init(|| serde_json::from_str(TABLES).expect("tables.json"))
}

fn get(name: &str) -> &'static Value {
    all().get(name).unwrap_or_else(|| panic!("no table {name}; rerun the export"))
}

/// A Python pattern, with its flags turned into inline flags.
pub fn compile(v: &Value) -> Regex {
    let flags = v["flags"].as_u64().unwrap_or(0);
    let mut pre = String::new();
    for (bit, f) in [(2, 'i'), (8, 'm'), (16, 's'), (64, 'x')] {
        if flags & bit != 0 {
            pre.push(f);
        }
    }
    let src = v["pattern"].as_str().unwrap();
    let src = if pre.is_empty() { src.to_string() } else { format!("(?{pre}){src}") };
    Regex::new(&src).unwrap_or_else(|e| panic!("{src}: {e}"))
}

pub fn pattern(name: &str) -> Regex {
    compile(get(name))
}

pub fn patterns(name: &str) -> Vec<Regex> {
    get(name).as_array().unwrap().iter().map(compile).collect()
}

pub fn words(name: &str) -> HashSet<String> {
    get(name).as_array().unwrap().iter().map(|w| w.as_str().unwrap().to_string()).collect()
}

/// A Python list of strings, in its order.
pub fn list(name: &str) -> Vec<String> {
    get(name).as_array().unwrap().iter().map(|w| w.as_str().unwrap().to_string()).collect()
}

/// A Python list of (pattern, replacement) pairs.
pub fn replacements(name: &str) -> Vec<(Regex, String)> {
    get(name).as_array().unwrap().iter().map(|v| (compile(v), v["replacement"].as_str().unwrap().to_string())).collect()
}

pub fn map(name: &str) -> HashMap<String, String> {
    get(name)
        .as_object()
        .unwrap()
        .iter()
        .map(|(k, v)| (k.clone(), v.as_str().unwrap().to_string()))
        .collect()
}

pub fn number(name: &str) -> usize {
    get(name).as_u64().unwrap() as usize
}

#[cfg(test)]
pub fn every_pattern_name() -> Vec<&'static String> {
    all().iter().filter(|(_, v)| v.get("pattern").is_some() || v.as_array().is_some_and(|a| a.first().is_some_and(|x| x.get("pattern").is_some()))).map(|(k, _)| k).collect()
}
