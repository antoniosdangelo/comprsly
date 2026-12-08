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
| Confusables (he dont, she have), a/an, fillers, spacing, commas | not started |
| Windows spell checker | not started |
| Windows text box reading, badge, review card, Apply into apps | not started |
| Mac and Linux | not started |

Against Python, on 625 sentences from the Python tests: 603 come out the same
after Apply. Practice sentences: 29 of 31.

## Staying in step with Python

`tools/export_from_python.py` writes `engine/data/`: every word list and pattern
the Python rules use, and Python's answers for every sentence in its tests. Rerun
it after changing the Python engine, then `cargo test`. `SHOW=1 cargo test --
--nocapture` prints each sentence where the two differ.
