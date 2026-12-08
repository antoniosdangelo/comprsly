# The Comprsly wiki

Plain text lists that Comprsly reads to fix spelling and grammar. They ship inside the app, so nothing is downloaded and nothing leaves your device.

| File | What it holds |
| --- | --- |
| `misspellings.tsv` | A wrong word and its fix. Applied by default, on every platform. |
| `phrases.tsv` | A wrong phrase and its fix, with a tier. Tier 2 is applied by default. Tier 3 depends on meaning, so it is only offered for review. |
| `practice.tsv` | Sentences with what they should become. Every one is checked on every build. |

## Teach it a new mistake

1. Add one line to `misspellings.tsv` or `phrases.tsv`. Columns are separated by a TAB.
2. Add a sentence that uses it to `practice.tsv`, and the same sentence written right.
3. Run `python -m unittest test_wiki` in `product/backend`.

Try any sentence first with `python tools/tools_practice.py "your sentence"`.

## Rules for entries

- Only add a word that is never right as typed. A real word (`rite`, `weak`) belongs in `phrases.tsv` with a tier 3, or nowhere.
- Add a clean sentence next to every new phrase, so a fix that damages correct writing fails the build.
- Known gaps, not caught yet: `me and him went`, `no` for `know` outside "let me no", `its to late`, `defiantly` for `definitely`, `weak` for `week`.
