# Comprsly in Rust (work in progress)

A rewrite of the Comprsly engine in Rust. It is not shipped. The Python app is
what the Microsoft Store and GitHub releases use, and nothing here changes it.

It reads the same wiki files as the Python app (`product/backend/wiki`), so there
is one list of mistakes to grow.

Run the tests: `cd product/rust/engine && cargo test -- --nocapture`

## Where it is

| Part | Status |
| --- | --- |
| Wiki misspellings and phrases, hand spelling table | done |
| Apostrophes, capital I, sentence capitals, end punctuation, Apply | done |
| Confusables (he dont, she have, then/than and 30 more), a/an | done |
| Fillers, spacing, commas | not started |
| Windows spell checker, keyboard slip ranking, non-English guard | done |
| Windows text box reading, badge, review card, Apply into apps | not started |
| Mac and Linux | not started |

Against Python, on 625 sentences from the Python tests: 606 come out the same
after Apply with no spell checker, 590 with Windows' spell checker on both sides.
Every remaining difference is a rule not ported yet. Practice sentences: 31 of 31.

## Staying in step with Python

`tools/export_from_python.py` writes `engine/data/`: every word list and pattern
the Python rules use, and Python's answers for every sentence in its tests. Rerun
it after changing the Python engine, then `cargo test`. `SHOW=1 cargo test --
--nocapture` prints each sentence where the two differ. Every pull request runs both, and
fails if this data is older than the Python engine.
