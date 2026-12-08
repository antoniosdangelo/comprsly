# Comprsly in Rust (work in progress)

A rewrite of the Comprsly engine in Rust. It is not shipped. The Python app is
what the Microsoft Store and GitHub releases use, and nothing here changes it.

It reads the same wiki files as the Python app (`product/backend/wiki`), so there
is one list of mistakes to grow.

Run the tests: `cd product/rust/engine && cargo test -- --nocapture`

## Where it is

| Part | Status |
| --- | --- |
| Wiki misspellings and phrases | done, same results as Python |
| Hand written spelling table, contractions, capitals, punctuation, grammar rules | not started |
| Practice sentences | 11 of 31 pass (the test prints the count) |
| Windows text box reading, badge, review card, Apply | not started |
| Mac and Linux | not started |

The Python tests are the spec. A part is done when it gives the same answer as
the Python engine on the practice sentences and the Python test cases.
