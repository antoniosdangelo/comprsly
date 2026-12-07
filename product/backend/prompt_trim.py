"""Compress without a model: cut the padding people wrap prompts in.

Deletions and short swaps only, so nothing the writer meant can be invented
or dropped the way a rewrite can. Code, links and quoted text are never
touched (suggestion_engine's protected spans). English phrases only;
other languages come back unchanged.
"""

import re

import suggestion_engine

_I = re.IGNORECASE

# Stripped from the start of a sentence, repeatedly: "Hey, so could you please".
_OPENERS = [
    r"(?:hey|hi|hello)(?: there)?,?\s+",
    r"(?:so|ok|okay|well|basically),?\s+",
    r"i (?:just )?(?:wanted|want|would like|'d like) to ask if you (?:could|can|would) (?:possibly |please )?",
    r"i was (?:just )?wondering if you (?:could|can|would) (?:possibly |please )?",
    r"(?:can|could|would) you (?:please |possibly |kindly )?",
    r"i (?:would|'d) (?:really )?(?:like|love|want) (?:for )?you to ",
    r"i (?:need|want) you to ",
    r"please (?:make sure (?:that )?(?:you |to )|go ahead and )?",
    r"(?:help me|i need help)(?: to)? ",
]

# Removed anywhere in a sentence.
_DROPS = [
    r"\b(?:basically|honestly|literally|obviously|actually|really|very|simply|definitely),?\s+",
    # "just" only after a pronoun: "change just the header" must keep it.
    r"(?<=\bi )just\s+|(?<=\bwe )just\s+|(?<=\byou )just\s+",
    r"\b(?:kind|sort) of\s+",
    r"\bi (?:think|believe|feel)(?: like| that)?\s+(?=\w)",
    r"\bat the end of the day,?\s*",
    r"\bto be honest,?\s*",
    r"\bas you (?:may |might )?know,?\s*",
    r"\bit would be (?:really )?(?:great|nice|good|awesome|helpful) if (?:it|you) could\s+",
    r"\bi would (?:really )?(?:appreciate it|be grateful) if you could\s+",
    r",?\s*if (?:that's|that is|it's|it is) (?:ok|okay|possible|not too much trouble)\b",
    r",?\s*\bas well\b",
]

_SWAPS = [
    (r"\bmake sure that\b", "ensure"),
    (r"\bin the event that\b", "if"),
    (r"\bwith regards? to\b", "about"),
    (r"\bat this point in time\b", "now"),
    (r"\bis able to\b", "can"),
    (r"\ba (?:large|great) number of\b", "many"),
    (r"\bfor the purpose of\b", "for"),
    (r"\bin spite of the fact that\b", "although"),
]

# A whole sentence that is only a sign-off.
_CLOSER = re.compile(
    r"^(?:(?:many )?thanks?(?: you)?(?: so much| a lot| very much)?(?: in advance)?(?: for (?:your|the) help)?"
    r"|i (?:really )?appreciate (?:it|your help|any help)"
    r"|let me know if you have any questions"
    r"|cheers|best|regards)[.!]*$",
    _I,
)

_OPENER_RES = [re.compile("^" + p, _I) for p in _OPENERS]
_DROP_RES = [re.compile(p, _I) for p in _DROPS]
_SWAP_RES = [(re.compile(p, _I), r) for p, r in _SWAPS]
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
