"""The Mac's own spell checker, answering the same three questions as Windows.

`suggestion_engine` asks one name for `is_available()`, `is_correct(word)` and
`check(text)`, and gets winspell.py on Windows and this on a Mac. The shapes
are deliberately identical, offsets included, so no rule has to know which
machine it is running on.

What macOS gives us
-------------------
`NSSpellChecker` is the checker behind every text field in the system, with
the user's own dictionary and whatever languages they have installed. There
is nothing to download and nothing to ship: `availableLanguages` is a list of
what this Mac already has, the same question `get_SupportedLanguages` answers
on Windows.

Three details that are not obvious
----------------------------------
Offsets come back in UTF-16 code units, exactly as they do from COM, because
an NSString is UTF-16. Python indexes by code point and the two agree until
someone types an emoji. engine/text_offsets.py translates them, and it is
shared with winspell for that reason.

A word with no guesses is not reported. Windows skips errors it cannot
suggest a fix for, and a suggestion the user cannot act on is noise either
way, so this skips them too.

The checker is used from the Tk main loop, which on this app is the process
main thread (main_mac.py drives its watch loop with root.after). AppKit is
not promised to be thread safe and this module adds no threads of its own; if
a caller ever moves spelling onto a worker thread, that is the thing to look
at first.

AppKit is imported on first use rather than at the top, so this file can be
imported, read and tested on any machine. On Windows it simply reports that
there is no checker here, which is true.
"""

from engine.text_offsets import utf16_index_map

# The language this build checks in. One entry today; the multilingual plan's
# step three is where this becomes a question the text decides.
ENGLISH = "en"

_checker = None
_tag = None
_language = None
_tried = False


def _spell_checker():
    """The shared NSSpellChecker, and the language it will be asked about.

    Returns (checker, tag, language) or (None, None, None). Resolved once:
    a Mac does not grow a dictionary while the app is running, and asking
    AppKit on every poll tick for an answer that cannot change is waste.
    """
    global _checker, _tag, _language, _tried
    if _tried:
        return _checker, _tag, _language
    _tried = True
    try:
        import AppKit
    except Exception:  # not a Mac, or no pyobjc
        return None, None, None
    try:
        checker = AppKit.NSSpellChecker.sharedSpellChecker()
        if checker is None:
            return None, None, None
        available = [str(code) for code in (checker.availableLanguages() or [])]
        # "en" if this Mac has it, else the first English it does have
        # (en_GB, en_AU and so on are separate entries). Asking for a tag
        # the Mac does not have is how a checker silently answers nothing.
        language = None
        if ENGLISH in available:
            language = ENGLISH
        else:
            language = next(
                (code for code in available if code.split("_")[0].split("-")[0] == ENGLISH), None
            )
        if language is None:
            return None, None, None
        _checker = checker
        _tag = AppKit.NSSpellChecker.uniqueSpellDocumentTag()
        _language = language
    except Exception:
        return None, None, None
    return _checker, _tag, _language


def is_available():
    return _spell_checker()[0] is not None


_correct_cache = {}
_CORRECT_CACHE_MAX = 4000


def is_correct(word):
    """Is this single word spelled correctly?

    Needed by the misplaced-space rule, which tests many candidate splits of
    one word pair. Cached for the same reason winspell caches it: analyze()
    runs on every poll tick and each miss is a real trip into AppKit.
    """
    if not word:
        return False
    hit = _correct_cache.get(word)
    if hit is not None:
        return hit
    checker, tag, language = _spell_checker()
    if checker is None:
        return False
    try:
        found = _first_misspelling(checker, tag, language, word, 0)
    except Exception:
        # Fail-safe and NOT cached, exactly as on Windows: a transient
        # failure is not a verdict about the word, and caching it would pin
        # a correctly spelled word as wrong until the cache clears.
        return False
    ok = found is None
    if len(_correct_cache) >= _CORRECT_CACHE_MAX:
        _correct_cache.clear()
    _correct_cache[word] = ok
    return ok


def _first_misspelling(checker, tag, language, text, start):
    """(location, length) of the next misspelling at or after `start`, in
    UTF-16 units as AppKit counts them, or None."""
    found = (
        checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_(
            text, start, language, False, tag, None
        )
    )
    # pyobjc hands back the range plus the word count it was asked to fill in
    found = found[0] if isinstance(found, tuple) else found
    location, length = int(found.location), int(found.length)
    # AppKit says "nothing found" with NSNotFound, which is a very large
    # number rather than -1, so a length check is the portable question.
    if length <= 0 or location < 0 or location > len(text) * 2:
        return None
    return location, length


def check(text, max_suggestions=3):
    """Returns a list of (start, length, misspelled_word, [suggestions]),
    with start/length in PYTHON code-point offsets, translated from the
    UTF-16 units AppKit reports. Only includes misspellings it can actually
    suggest a fix for, which is what winspell.check does on Windows."""
    checker, tag, language = _spell_checker()
    if checker is None or not text:
        return []
    # Only pay for the translation table when the text really holds an
    # astral character; for ordinary text the two offsets are the same.
    u16map = utf16_index_map(text) if any(ord(c) > 0xFFFF for c in text) else None
    results = []
    at = 0
    limit = len(text) * 2 + 2  # in UTF-16 units, so never short
    try:
        while at < limit:
            found = _first_misspelling(checker, tag, language, text, at)
            if found is None:
                break
            location, length = found
            at = location + length
            if u16map is not None:
                if location + length >= len(u16map):
                    continue  # defensive: past the table, skip it
                start = u16map[location]
                end = u16map[location + length]
            else:
                start, end = location, location + length
            word = text[start:end]
            if not word:
                continue
            guesses = (
                checker.guessesForWordRange_inString_language_inSpellDocumentWithTag_(
                    (location, length), text, language, tag
                )
                or []
            )
            suggestions = [str(g) for g in guesses[:max_suggestions]]
            if suggestions:
                results.append((start, end - start, word, suggestions))
    except Exception:
        # Same posture as Windows: a checker that fails mid-text gives back
        # what it found rather than losing the lot.
        pass
    return results
