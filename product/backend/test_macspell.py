"""The Mac speller's wiring, with a stand-in for AppKit.

What is NOT here: whether NSSpellChecker finds a real misspelling. That is
AppKit's job and asking a fake about it would prove nothing. The macOS smoke
run answers it, on a real Mac, by typing a word no override table knows and
reading what the app offers.

What IS here is everything that sits between AppKit and the rules, which is
where this product has been bitten before:

  * offsets, which AppKit counts in UTF-16 and Python counts in code points,
  * the loop that walks a text, which must always move forward,
  * the same shape winspell returns, since the rules cannot tell them apart,
  * and failing softly, because a checker that throws must not take spelling
    down with it when 75 common typos are fixed without one.

Runs on any machine. On Windows macspell reports no checker, which is true,
so every test here injects its own.
"""

import ast
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import macspell

ROCKET = "\U0001f680"


class Range(object):
    """What AppKit hands back: a location and a length, in UTF-16 units."""

    def __init__(self, location, length):
        self.location = location
        self.length = length


class FakeChecker(object):
    """An NSSpellChecker that finds the words it was told to find.

    Positions are given in UTF-16 units, because that is what the real one
    reports and getting that translation wrong is the bug being guarded.
    """

    NOT_FOUND = Range(9223372036854775807, 0)      # NSNotFound, as AppKit sends it

    def __init__(self, misspellings, guesses=None, explode=False):
        self.misspellings = list(misspellings)     # [(location, length)]
        self.guesses = guesses or {}               # {(location, length): [...]}
        self.explode = explode
        self.asked = []

    def checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_(
            self, text, start, language, wrap, tag, count):
        if self.explode:
            raise RuntimeError("AppKit said no")
        self.asked.append(start)
        if len(self.asked) > 50:
            raise AssertionError("the walk is not moving forward")
        for location, length in self.misspellings:
            if location >= start:
                return Range(location, length), 1
        return self.NOT_FOUND, 0

    def guessesForWordRange_inString_language_inSpellDocumentWithTag_(
            self, rng, text, language, tag):
        return self.guesses.get(tuple(rng), ["one", "two", "three", "four"])


class WithAChecker(unittest.TestCase):
    """Plants a fake where _spell_checker() would have put a real one."""

    def use(self, checker):
        for name, value in (("_checker", checker), ("_tag", 7),
                            ("_language", "en"), ("_tried", True)):
            self.addCleanup(setattr, macspell, name, getattr(macspell, name))
            setattr(macspell, name, value)
        self.addCleanup(macspell._correct_cache.clear)
        macspell._correct_cache.clear()
        return checker


class WhereAMisspellingIs(WithAChecker):

    def test_plain_text_comes_back_at_the_offsets_it_was_given(self):
        text = "fix teh code"
        self.use(FakeChecker([(4, 3)], {(4, 3): ["the"]}))
        self.assertEqual([(4, 3, "teh", ["the"])], macspell.check(text))

    def test_an_emoji_before_the_word_is_translated_away(self):
        """The measured Windows bug of 2026-07-22, which macOS reports in
        exactly the same units and would reproduce exactly the same way: the
        engine sliced out 'eh ' instead of 'teh' and offered a correction
        that would have corrupted the text.
        """
        text = "hey %s fix teh code" % ROCKET
        here = text.index("teh")
        self.use(FakeChecker([(here + 1, 3)], {(here + 1, 3): ["the"]}))
        start, length, word, suggestions = macspell.check(text)[0]
        self.assertEqual("teh", word)
        self.assertEqual(here, start)
        self.assertEqual(3, length)
        self.assertEqual("teh", text[start:start + length])

    def test_two_misspellings_are_both_found(self):
        text = "fix teh cdoe now"
        self.use(FakeChecker([(4, 3), (8, 4)],
                             {(4, 3): ["the"], (8, 4): ["code"]}))
        self.assertEqual([(4, 3, "teh", ["the"]), (8, 4, "cdoe", ["code"])],
                         macspell.check(text))

    def test_the_walk_always_moves_past_what_it_found(self):
        """A checker that keeps reporting the same word would hang the poll
        loop, which on this app is the user's whole typing experience."""
        checker = self.use(FakeChecker([(4, 3)], {(4, 3): ["the"]}))
        macspell.check("fix teh code")
        self.assertEqual(sorted(set(checker.asked)), checker.asked)


class WhatItRefusesToReport(WithAChecker):

    def test_a_word_with_no_suggestion_is_not_reported(self):
        """Windows skips errors it cannot offer a fix for. A flagged word
        with nothing to replace it with is a red underline the user cannot
        act on, and this product only ever offers edits."""
        self.use(FakeChecker([(4, 7)], {(4, 7): []}))
        self.assertEqual([], macspell.check("fix asdfghj now"))

    def test_only_as_many_suggestions_as_asked_for(self):
        self.use(FakeChecker([(4, 3)]))          # the fake offers four
        self.assertEqual(3, len(macspell.check("fix teh code")[0][3]))
        self.assertEqual(1, len(macspell.check("fix teh code", 1)[0][3]))

    def test_nothing_at_all_for_empty_text(self):
        self.use(FakeChecker([(0, 1)]))
        self.assertEqual([], macspell.check(""))

    def test_a_checker_that_throws_loses_nothing_else(self):
        self.use(FakeChecker([], explode=True))
        self.assertEqual([], macspell.check("fix teh code"))
        self.assertFalse(macspell.is_correct("teh"))


class AskingAboutOneWord(WithAChecker):

    def test_a_word_the_checker_flags_is_not_correct(self):
        self.use(FakeChecker([(0, 3)]))
        self.assertFalse(macspell.is_correct("teh"))

    def test_a_word_it_does_not_flag_is_correct(self):
        self.use(FakeChecker([]))
        self.assertTrue(macspell.is_correct("the"))

    def test_the_answer_is_remembered(self):
        """The misplaced-space rule asks about many candidate splits of one
        word pair, on every poll tick."""
        checker = self.use(FakeChecker([]))
        for _ in range(5):
            macspell.is_correct("the")
        self.assertEqual(1, len(checker.asked))

    def test_a_failure_is_never_remembered(self):
        """Caching a transient failure would pin a correctly spelled word as
        wrong until the cache clears. Same rule as winspell."""
        self.use(FakeChecker([], explode=True))
        self.assertFalse(macspell.is_correct("the"))
        self.assertEqual({}, macspell._correct_cache)

    def test_an_empty_word_is_not_a_question(self):
        self.use(FakeChecker([]))
        self.assertFalse(macspell.is_correct(""))


class WithNoCheckerAtAll(unittest.TestCase):
    """Windows, a Mac without pyobjc, and a Mac with no English dictionary
    all land here. The engine keeps going: the override table is scanned
    whatever the checker says, which is how "teh" has been fixed on a Mac
    all along."""

    def test_it_says_so_rather_than_failing(self):
        was = macspell._checker, macspell._tried
        macspell._checker, macspell._tried = None, True
        self.addCleanup(lambda: setattr(macspell, "_tried", was[1]))
        self.addCleanup(lambda: setattr(macspell, "_checker", was[0]))
        self.assertFalse(macspell.is_available())
        self.assertEqual([], macspell.check("fix teh code"))
        self.assertFalse(macspell.is_correct("teh"))

    def test_importing_it_off_a_mac_is_harmless(self):
        """It is imported by name on Windows too, by anything that reads the
        module list, so it must not reach for AppKit until asked."""
        with io.open(os.path.join(HERE, "macspell.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        names = set()
        for node in top:
            if isinstance(node, ast.Import):
                names.update(a.name.split(".")[0] for a in node.names)
            elif node.module:
                names.add(node.module.split(".")[0])
        self.assertNotIn("AppKit", names)
        self.assertNotIn("objc", names)


@unittest.skipUnless(sys.platform == "darwin", "needs a real Mac")
class TheRealCheckerOnThisMac(unittest.TestCase):
    """The half a fake cannot answer: does NSSpellChecker actually reply.

    Runs only on a Mac, and skips with a reason if that Mac reports no
    English dictionary, because a CI runner with no user session is exactly
    the sort of place where a system service quietly is not there. A skip
    here is information; a fake passing in its place would not be.
    """

    def setUp(self):
        if not macspell.is_available():
            self.skipTest("this Mac reports no English dictionary")

    def test_it_names_the_language_it_will_ask_about(self):
        checker, tag, chosen = macspell._spell_checker()
        self.assertIsNotNone(checker)
        self.assertTrue(chosen == "en" or chosen.startswith("en"), chosen)

    def test_it_catches_a_word_no_override_table_knows(self):
        """"teh" proves nothing: the engine's own table fixes it with no
        checker at all. "accomodate" is only ever caught by a dictionary."""
        import suggestion_engine
        self.assertNotIn("accomodate", suggestion_engine._SPELLING_OVERRIDES)
        found = macspell.check("please accomodate this change")
        self.assertTrue(found, "the Mac's dictionary found nothing wrong")
        start, length, word, suggestions = found[0]
        self.assertEqual("accomodate", word)
        self.assertEqual("accomodate", "please accomodate this change"[
            start:start + length])
        self.assertIn("accommodate", suggestions)

    def test_it_leaves_correct_english_alone(self):
        self.assertEqual([], macspell.check("please accommodate this change"))
        self.assertTrue(macspell.is_correct("accommodate"))
        self.assertFalse(macspell.is_correct("accomodate"))

    def test_the_engine_is_wired_to_it(self):
        import suggestion_engine
        self.assertIsNotNone(suggestion_engine.speller)
        self.assertEqual("macspell", suggestion_engine.speller.__name__)


class ItLooksExactlyLikeTheWindowsOne(unittest.TestCase):
    """The engine holds one name for the checker and calls these three
    functions on it. If the two modules drift, the rules break on whichever
    platform nobody ran."""

    def public_functions(self, name):
        with io.open(os.path.join(HERE, name), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        found = {}
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                args = [a.arg for a in node.args.args]
                found[node.name] = args
        return found

    def test_the_three_the_engine_calls_have_the_same_signatures(self):
        mac = self.public_functions("macspell.py")
        win = self.public_functions("winspell.py")
        for name in ("is_available", "is_correct", "check"):
            self.assertIn(name, mac)
            self.assertIn(name, win)
            self.assertEqual(win[name], mac[name], name)


if __name__ == "__main__":
    unittest.main()
