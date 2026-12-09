# Comprsly in Rust (work in progress)

A rewrite of the Comprsly engine in Rust. It is not shipped. The Python app is
what the Microsoft Store and GitHub releases use, and nothing here changes it.

It reads the same wiki files as the Python app (`product/backend/wiki`), so there
is one list of mistakes to grow.

Run the tests: `cd product/rust/engine && cargo test -- --nocapture`

## Where it is

| Part | Status |
| --- | --- |
| Every English rule: spelling, grammar, punctuation, spacing, fillers, wordy phrases | done |
| Windows spell checker, keyboard slip ranking, non-English guard | done |
| Other languages (Spanish trims, the language gate) | not started |
| Windows text box reading, badge, review card, Apply into apps | not started |
| Mac and Linux | not started |

Against Python: 625 sentences from the Python tests plus 2,480 scrambled copies
of them (typos, missing spaces and commas, fillers, odd capitals). Every one gives
exactly the same suggestions and the same text after Apply, with no spell checker
and with Windows' spell checker on both sides. Practice sentences: 31 of 31.
Speed is the same as Python: about 0.4 ms a sentence for the rules, about 15 ms
with Windows' spell checker, which is nearly all Windows itself.

## Staying in step with Python

`tools/export_from_python.py` writes `engine/data/`: every word list and pattern
the Python rules use, and Python's answers for every sentence in its tests. Rerun
it after changing the Python engine, then `cargo test`. `SHOW=1 cargo test --
--nocapture` prints each sentence where the two differ. Every pull request runs both, and
fails if this data is older than the Python engine.
