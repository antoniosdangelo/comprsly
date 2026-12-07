"""Is this window an AI chat? Decided from its title alone.

Shared by Windows, macOS and Linux, so all three use one rule for where
Compress is offered. Pure text in, label out.
"""

import re

# Matched case-insensitively against the browser tab's PAGE title, only
# when the process itself is a browser (see BROWSER_PROCESS_NAMES above).
# The original bare-substring match called the tab-merely-ABOUT-an-LLM
# false positive (a blog post titled "How Gemini Works") a harmless,
# accepted tradeoff. That judgment didn't survive the 2026-07-25 audit:
# "stay active on this tab" is the FULL pipeline, keystroke buffering and
# Apply's write machinery included, armed on a Reddit thread titled "Grok
# vs Claude benchmarks". A hint now has to BE the page title's leading or
# trailing dash-segment, not merely appear somewhere in the title, see
# _llm_title_match below.
LLM_TITLE_HINTS = {
    "gemini": "Gemini",
    "grok": "Grok",
    "chatgpt": "ChatGPT",
    "claude": "Claude",
    # Real ask 2026-07-22: Perplexity and Copilot added the same way, but
    # UNVERIFIED, unlike the four above, which either came from a real
    # KNOWN_LLM_PROCESSES entry or Antonio's own debug.log. Neither
    # Perplexity nor Copilot has ever shown up in debug.log on this
    # machine, so these are a best-effort guess at their real tab titles,
    # not a confirmed match. If the badge doesn't show up correctly in
    # either, that's why, tell me and I'll check what their titles
    # actually are instead of guessing again.
    "perplexity": "Perplexity",
    "copilot": "Copilot",
    # Deliberately NOT adding a bare "meta" hint: unlike the others, it's
    # an ordinary word that shows up constantly outside any AI context
    # (Meta/Facebook's own properties, ads, unrelated pages), so it would
    # false-positive far more often than it would ever help. "meta ai" is
    # specific enough to be safe the same way the others are, but I don't
    # know if that's really what Meta AI's tab title looks like, same
    # caveat as Perplexity/Copilot above.
    "meta ai": "Meta AI",
    # More LLM web UIs (real ask 2026-07-22: "every single LLM"). Each hint is
    # a distinctive-enough substring of the tab title that it won't match
    # unrelated pages. Still best-effort until seen in a real debug.log.
    "deepseek": "DeepSeek",
    "le chat": "Le Chat",  # Mistral's chat
    "mistral": "Mistral",
    "poe.com": "Poe",
    "huggingchat": "HuggingChat",
    "hugging face": "Hugging Face",
    "you.com": "You.com",
    "phind": "Phind",
    "pi.ai": "Pi",
    "character.ai": "Character.AI",
}


# Title shapes _llm_title_match assumes, from real titles seen in debug.log
# plus how the browsers themselves compose them:
#   - A tab title is "<page title>", optionally with a trailing
#     " - <Browser>" suffix (Firefox joins with an em dash: "<page title>
#     — Mozilla Firefox"), and the browser part may carry decorations
#     ("Google Chrome (Incognito)", "Mozilla Firefox Private Browsing"),
#     hence the startswith test rather than equality.
#   - An unread-count prefix "(2) " may precede everything.
#   - LLM sites put their product name FIRST ("Gemini", "ChatGPT") or LAST
#     ("<conversation name> - Claude") in the page title, as its own
#     dash-separated segment, never buried mid-sentence. A mid-title
#     mention ("Grok vs Claude benchmarks : r/LocalLLaMA", "Why ChatGPT is
#     overhyped - YouTube") is a page ABOUT an LLM, not an LLM.
#   - Directionality/zero-width marks carry no meaning and are stripped
#     before comparing (Edge's own suffix ships a U+200B).
# NOT handled, deliberately: an extra profile segment between the site name
# and the browser suffix ("<conversation> - Claude - Personal - Microsoft
# Edge") goes inactive. Precision over recall on purpose: this gate arms
# Apply's write machinery, so a missed tab costs a badge, a false positive
# costs someone's text box.
_TITLE_UNREAD_PREFIX_RE = re.compile(r"^\(\d+\)\s+")
# ZERO WIDTH SPACE, LEFT-TO-RIGHT/RIGHT-TO-LEFT MARK, BOM. Escapes, not
# literals: these are invisible in an editor by definition.
_TITLE_INVISIBLE_MARKS = dict.fromkeys(map(ord, "​‎‏﻿"))
_BROWSER_TITLE_SUFFIX_NAMES = (
    "google chrome",
    "microsoft edge",
    "mozilla firefox",
    "brave",
    "opera",
    "vivaldi",
)


# Real company names only, never a connecting word like "vs"/"why"/"is" --
# see the comment inside _llm_title_match for why this set has to stay small
# and genuinely corporate.
_LLM_TITLE_COMPANY_QUALIFIERS = {"google", "microsoft", "meta", "amazon", "x"}


def _llm_title_match(title):
    """Strict replacement (2026-07-25 audit) for the old `hint in title`
    check: returns the LLM_TITLE_HINTS label only when the hint IS the page
    title's leading or trailing segment, None otherwise. Pure text-in/
    label-out on purpose so it can be probed without a real window."""
    t = title.translate(_TITLE_INVISIBLE_MARKS).lower()
    t = _TITLE_UNREAD_PREFIX_RE.sub("", t).strip()
    t = t.replace(" — ", " - ").replace(" – ", " - ")  # em/en dash
    segments = [s.strip() for s in t.split(" - ") if s.strip()]
    if len(segments) > 1 and any(
        segments[-1] == b or segments[-1].startswith(b + " ") for b in _BROWSER_TITLE_SUFFIX_NAMES
    ):
        segments = segments[:-1]
    if not segments:
        return None
    for hint, name in LLM_TITLE_HINTS.items():
        if segments[0] == hint or segments[-1] == hint:
            return name
    # Company-qualified product name (real regression 2026-07-25, found live
    # on stream): Google's actual page title is "Google Gemini", not bare
    # "Gemini" -- the exact-segment rule above never matches it, so the
    # audit's own stricter matcher silently broke a hint that had worked for
    # months. A generic word-boundary loosening would undo the fix it just
    # replaces (the rejected Reddit example, "grok vs claude benchmarks",
    # ALSO starts with the word "grok"). This is narrower on purpose: only a
    # segment of EXACTLY two words, whose first word is a small closed set
    # of real company names, not "vs"/"why"/"is"/etc. A sentence about a
    # product is never a bare two-word "Company Product" phrase.
    for seg in (segments[0], segments[-1]):
        words = seg.split(" ")
        if len(words) == 2 and words[0] in _LLM_TITLE_COMPANY_QUALIFIERS:
            name = LLM_TITLE_HINTS.get(words[1])
            if name is not None:
                return name
    return None
