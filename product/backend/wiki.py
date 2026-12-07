"""The wiki: plain text lists the spelling and grammar rules read.

Everything in wiki/ ships inside the app, so there is nothing to download and
no network. To teach Comprsly a new mistake, add a line to a file there and a
test case to test_wiki.py.
"""

import os

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wiki")


def _rows(name):
    # A missing file is a broken build, not a reason to stop the app: the rules
    # in suggestion_engine still run, and test_wiki fails the build instead.
    try:
        with open(os.path.join(_DIR, name), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    return [ln.split("\t") for ln in lines if ln.strip() and not ln.startswith("#")]


def misspellings():
    """{wrong word: right text}, lowercase keys."""
    return {r[0].lower(): r[1] for r in _rows("misspellings.tsv") if len(r) == 2}


def phrases():
    """[(tier, typed phrase, right phrase, label)] for phrases.tsv."""
    return [(int(r[0]), r[1].lower(), r[2], r[3]) for r in _rows("phrases.tsv") if len(r) == 4]
