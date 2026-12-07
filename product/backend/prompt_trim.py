"""Compress without a model: cut the padding people wrap prompts in.

Deletions and short swaps only, so nothing the writer meant can be invented
or dropped the way a rewrite can. Code, links and quoted text are never
touched (suggestion_engine's protected spans). The phrases themselves live
in phrase_library.py.
"""

import re

import phrase_library
import suggestion_engine

_I = re.IGNORECASE

_CLOSER = re.compile(r"^(?:" + "|".join(phrase_library.CLOSERS) + r")[.!]*$", _I)

_OPENER_RES = [re.compile("^" + p, _I) for p in phrase_library.OPENERS]
_DROP_RES = [re.compile(p, _I) for p in phrase_library.DROPS]
_SWAP_RES = [(re.compile(p, _I), r) for p, r in phrase_library.SWAPS]
_ASKED = re.compile(r"^(?:can|could|would) you\b", _I)
_SENTENCES = re.compile(r"(?<=[.!?])\s+")
# The engine's own wording rules count as padding too.
_ENGINE_KINDS = {"filler", "verbose", "redundant"}


def _protected(s):
    """Spans that must survive as typed: code, links, file names, numbers.
    The engine also protects plain capitalised words (names, "I"); those are
    not code, and "I think that" has to be cuttable."""
    return [
        (a, b)
        for a, b in suggestion_engine._protected_spans(s)
        if not re.fullmatch(r"[A-Za-z ]+", s[a:b])
    ]


def _cut(pattern, to, s, count=0):
    spans = _protected(s)

    def swap(m):
        hit = suggestion_engine._overlaps_any(m.start(), m.end(), spans)
        return m.group(0) if hit else to

    return pattern.sub(swap, s, count=count)


def _sentence(s):
    start = s
    was_question = bool(_ASKED.match(s))
    changed = True
    while changed:
        changed = False
        for opener in _OPENER_RES:
            cut = _cut(opener, "", s, count=1)
            if cut != s and re.search(r"\w", cut):
                s, changed = cut, True
    for drop in _DROP_RES:
        s = _cut(drop, "", s)
    for swap, to in _SWAP_RES:
        s = _cut(swap, to, s)
    if s == start:
        return s
    s = re.sub(r" {2,}", " ", s)
    s = re.sub(r" +([,.!?])", r"", s).strip(" ,")
    if not re.search(r"\w", s):
        return start  # never delete a sentence down to nothing
    first = re.search(r"[A-Za-z]", s)
    if first and not _protected(s[: first.end()]) and s[: first.start()] == start[: first.start()]:
        s = s[: first.start()] + first.group(0).upper() + s[first.end() :]
    if was_question and s.endswith("?"):
        s = s[:-1] + "."  # "Could you add tests?" is now "Add tests."
    return s


def _line(line):
    kept = [_sentence(s) for s in _SENTENCES.split(line)]
    return " ".join(s for s in kept if not _CLOSER.match(s.strip()))


def trim(text):
    """The same prompt with the padding cut. Returns text unchanged when
    there is nothing to cut."""
    parts = re.split(r"(```.*?```)", text, flags=re.S)  # fenced code stays whole
    for i in range(0, len(parts), 2):
        lines = parts[i].split("\n")
        new = [_line(line) for line in lines]
        # A line that held only a sign-off is now empty: drop it, keep real blanks.
        parts[i] = "\n".join(n for n, old in zip(new, lines) if n.strip() or not old.strip())
    out = "".join(parts)
    wording = [
        s
        for s in suggestion_engine.analyze_in_its_own_language(out)["suggestions"]
        if s["kind"] in _ENGINE_KINDS
    ]
    if wording:
        out = suggestion_engine.apply_suggestions(out, wording)
    out = out.strip()
    return out if re.search(r"\w", out) else text
