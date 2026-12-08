"""Try a sentence on the spelling and grammar rules.

    python tools_practice.py "i cant belive teh wierd thing"
    python tools_practice.py            (type sentences, empty line to stop)

Shows what is fixed by default, then what is only offered for review.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
import suggestion_engine as se  # noqa: E402


def show(text):
    sugg = se.analyze(text)["suggestions"]
    ticked = [s for s in sugg if s.get("tier", 1) <= 2]
    review = [s for s in sugg if s.get("tier", 1) > 2]
    print("  fixed :", se.apply_suggestions(text, ticked))
    for s in review:
        print(f"  review: {s['original']!r} -> {s['replacement']!r}  ({s['label']})")


if __name__ == "__main__":
    lines = sys.argv[1:] or iter(lambda: input("> "), "")
    for line in lines:
        show(line)
