"""Which rules run on which language, and the ones that must not.

The bug this exists to end was measured on the shipped build: an Italian
prompt, `per favore correggi questo codice e spiegami cosa non va, grazie`,
came back offering `cosa non` -> `cos anon`. Two rules test candidate words
against an English word list, so they do not merely fail to help on another
language, they actively damage it.

Everything here runs without a display and without a spell checker.
"""

import ast
import io
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import language
import suggestion_engine as se

ITALIAN = "per favore correggi questo codice e spiegami cosa non va, grazie"
SPANISH = "por favor arregla este codigo y dime que esta mal, gracias"
ENGLISH = "please fix teh code and and tell me whats wrong"

with io.open(os.path.join(HERE, "suggestion_engine.py"), encoding="utf-8") as f:
    SOURCE = f.read()
ANALYZE = [
    n for n in ast.parse(SOURCE).body if isinstance(n, ast.FunctionDef) and n.name == "analyze"
][0]


def offered(text, lang):
    """The edits the rules would make, as (original, replacement) pairs."""
    return [(s["original"], s["replacement"]) for s in se.analyze(text, lang)["suggestions"]]


class NoRuleGoesUnclassified(unittest.TestCase):
    """A rule nobody has classified is a rule that runs on everything, which
    is the state the table exists to end. Both halves are checked: that the
    table names every finder, and that analyze calls every finder through
    the gate rather than directly."""

    def finders_defined(self):
        return {
            n.name
            for n in ast.parse(SOURCE).body
            if isinstance(n, ast.FunctionDef) and n.name.startswith("_find_")
        }

    def test_the_table_names_every_finder_in_the_file(self):
        declared = {f.__name__ for f in se._RULE_LANGUAGES}
        self.assertEqual(self.finders_defined(), declared)

    def test_analyze_calls_none_of_them_directly(self):
        direct = []
        for node in ast.walk(ANALYZE):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id.startswith("_find_")
            ):
                direct.append(node.func.id)
        self.assertEqual([], direct, "these run whatever the language is: %s" % direct)

    def test_every_finder_is_reached_through_run(self):
        gated = set()
        for node in ast.walk(ANALYZE):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "run"
                and node.args
                and isinstance(node.args[0], ast.Name)
            ):
                gated.add(node.args[0].id)
        self.assertEqual(self.finders_defined(), gated)


class WhatSurvivesOutsideEnglish(unittest.TestCase):
    """Four structural rules plus two that are right by convention in all
    six languages. Everything else is keyed to English vocabulary."""

    STRUCTURAL = {
        "_find_repeated_word_suggestions",
        "_find_doubled_comma_suggestions",
        "_find_missing_space_suggestions",
        "_find_space_before_punct_suggestions",
        "_find_capitalization_suggestions",
        "_find_terminal_punctuation_suggestions",
    }

    def claiming(self, lang):
        return {f.__name__ for f, langs in se._RULE_LANGUAGES.items() if lang in langs}

    def test_an_unknown_language_gets_exactly_those(self):
        self.assertEqual(self.STRUCTURAL, self.claiming(None))

    def test_english_gets_all_of_them(self):
        self.assertEqual({f.__name__ for f in se._RULE_LANGUAGES}, self.claiming("en"))

    def test_french_keeps_everything_structural_but_the_space_rule(self):
        """French puts a space before : ; ! and ?, so the rule that removes
        one is wrong there. French is not offered yet; switching it off now
        means it is not a new bug on the day it is."""
        self.assertEqual(
            self.STRUCTURAL - {"_find_space_before_punct_suggestions"}, self.claiming("fr")
        )

    def test_the_other_three_languages_get_the_structural_set(self):
        for code in ("pt", "de", "it"):
            self.assertEqual(self.STRUCTURAL, self.claiming(code), code)

    def test_spanish_also_gets_the_three_trims_with_spanish_tables(self):
        self.assertEqual(
            self.STRUCTURAL
            | {
                "_find_filler_suggestions",
                "_find_spoken_filler_suggestions",
                "_find_verbose_suggestions",
            },
            self.claiming("es"),
        )


class SpanishTrims(unittest.TestCase):
    """R12: Spanish filler, spoken filler and wordy phrases, with Spanish
    words in, Spanish words out, and English left exactly as it was."""

    def applied(self, text, lang="es"):
        return se.apply_suggestions(text, se.analyze(text, lang)["suggestions"])

    def test_a_spanish_prompt_gets_the_spanish_trims(self):
        text = (
            "Me preguntaba si podrías revisar este código con el fin de "
            "encontrar el error, gracias de antemano."
        )
        self.assertEqual("es", language.detect(text))
        edits = offered(text, "es")
        self.assertIn(("con el fin de", "para"), edits)
        self.assertIn(("Me preguntaba si podrías", ""), edits)
        self.assertIn((", gracias de antemano", ""), edits)
        self.assertEqual("Revisar este código para encontrar el error.", self.applied(text))
        self.assertEqual(se.analyze(text, "es"), se.analyze_in_its_own_language(text))

    def test_verbose_phrases(self):
        for wordy, plain in (
            ("debido al hecho de que", "porque"),
            ("a pesar del hecho de que", "aunque"),
            ("en este momento", "ahora"),
        ):
            self.assertEqual(
                "El servidor falla %s no hay memoria." % plain,
                self.applied("El servidor falla %s no hay memoria." % wordy),
                wordy,
            )
        self.assertEqual(
            "El archivo es grande.", self.applied("Cabe destacar que el archivo es grande.")
        )

    def test_sentence_start_keeps_its_capital(self):
        self.assertIn(
            ("Con el fin de", "Para"), offered("Con el fin de probarlo, ejecuta los tests", "es")
        )

    def test_spoken_filler(self):
        self.assertEqual(
            "Necesito ayuda con el script.",
            self.applied("o sea, necesito, eh, ayuda con el script"),
        )

    def test_este_is_a_word_not_filler(self):
        self.assertEqual(
            "Revisa este archivo y este otro.", self.applied("revisa este archivo y este otro")
        )

    def test_spanish_tables_never_touch_english(self):
        text = "con el fin de testing, o sea, eh, please note that it works"
        self.assertNotIn(("con el fin de", "para"), offered(text, "en"))
        self.assertIn(("please note that", ""), offered(text, "en"))

    def test_english_tables_never_touch_spanish(self):
        edits = offered("in order to probar el código, por favor", "es")
        self.assertNotIn(("in order to", "to"), edits)

    def test_other_languages_get_no_trims(self):
        for code in ("pt", "it", "de", "fr", None):
            edits = offered("con el fin de, o sea, eh", code)
            self.assertFalse([e for e in edits if e[1] in ("", "para")], code)


class TheItalianMisfireIsDead(unittest.TestCase):
    """Measured on the shipped build 2026-11-28 and the reason this branch
    exists."""

    def test_cosa_non_is_not_turned_into_cos_anon(self):
        for lang in ("it", None):
            edits = offered(ITALIAN, lang)
            self.assertNotIn(("cosa non", "cos anon"), edits, lang)
            self.assertFalse([e for e in edits if "anon" in e[1]], edits)

    @unittest.skipUnless(
        se.speller is not None and se.speller.is_available(),
        "the rule needs a spell checker to fire at all",
    )
    def test_it_still_was_a_misfire_before_the_gate(self):
        """The rule itself is unchanged and still does this; what changed is
        that it is no longer asked. Without this, the test above would pass
        just as well if somebody had deleted the rule.

        Skipped where there is no spell checker: the rule asks the
        dictionary whether both halves of a split are real words, and with
        no dictionary to ask it returns nothing. That is why a Mac could
        never produce this particular misfire, which the multilingual plan
        got wrong when it said a Mac finds it too.

        That changed in this branch, which gives macOS a spell checker. So
        this now runs on a Mac as well, and a Mac can now do this to Italian
        if the gate is ever removed. The gate is what stops it, and the gate
        is tested above on every platform, checker or no checker."""
        protected = se._protected_spans(ITALIAN)
        raw = se._find_misplaced_space_suggestions(ITALIAN, protected)
        self.assertIn("cos anon", [s["replacement"] for s in raw])

    def test_italian_still_gets_the_two_fixes_that_are_right(self):
        edits = offered(ITALIAN, "it")
        self.assertEqual([("p", "P"), ("e", "e.")], edits)


class EnglishIsUntouched(unittest.TestCase):
    """The whole change is worthless if it costs the users who already have
    the product. Proved in full by the before and after dump of 43 texts
    recorded in the pull request; these are the spot checks that live here."""

    def test_the_default_is_english(self):
        self.assertEqual("en", se.DEFAULT_LANGUAGE)

    def test_calling_it_the_old_way_is_calling_it_with_english(self):
        self.assertEqual(se.analyze(ENGLISH), se.analyze(ENGLISH, "en"))

    def test_english_still_gets_its_spelling_and_doubled_word(self):
        edits = offered(ENGLISH, "en")
        self.assertIn(("teh", "the"), edits)
        self.assertIn(("and and", "and"), edits)
        self.assertIn(("whats", "what's"), edits)

    def test_an_unknown_language_keeps_the_structural_fixes(self):
        """What a Spanish user gets today and still gets: no guesses at
        their words, but a doubled word is still a doubled word."""
        edits = offered("por favor arregla y y revisa este codigo", None)
        self.assertIn(("y y", "y"), edits)


class TheWindowsAppAsksForTheRightLanguage(unittest.TestCase):
    """Read from main.py rather than imported from it, because main.py binds
    kernel32 at module level and this suite runs on the Mac runner too.

    A gate nothing passes a language to is a gate that changes nothing, so
    this is the half that makes the fix real for a user."""

    def main_source(self):
        with io.open(os.path.join(HERE, "main.py"), encoding="utf-8") as handle:
            return handle.read()

    def test_it_never_calls_analyze_without_one(self):
        # A call with one argument is a call that takes the English default.
        # The helper's own call passes two and is the point of the exercise.
        direct = re.findall(r"suggestion_engine\.analyze\([^,)]*\)", self.main_source())
        self.assertEqual(
            [],
            direct,
            "a call site that skips detection gets English rules "
            "on everyone's text, which is the bug this branch is "
            "about",
        )

    def test_it_goes_through_the_one_helper_every_platform_uses(self):
        self.assertIn("suggestion_engine.analyze_in_its_own_language(", self.main_source())

    def test_that_helper_detects_and_passes_what_it_found(self):
        self.assertEqual(se.analyze(ITALIAN, "it"), se.analyze_in_its_own_language(ITALIAN))
        self.assertEqual(se.analyze(ENGLISH, "en"), se.analyze_in_its_own_language(ENGLISH))


class TheOrderInAnalyzeIsNotTouched(unittest.TestCase):
    """The sequence inside analyze is load-bearing and says so in its own
    comments: confusables claim their spans before contractions, which claim
    theirs before spelling. The gate drops rules from that sequence; it must
    never move one."""

    EXPECTED = [
        "_find_filler_suggestions",
        "_find_spoken_filler_suggestions",
        "_find_verbose_suggestions",
        "_find_redundant_sentence_suggestions",
        "_find_repeated_word_suggestions",
        "_find_missing_space_suggestions",
        "_find_space_before_punct_suggestions",
        "_find_doubled_comma_suggestions",
        "_find_a_an_suggestions",
        "_find_lowercase_i_suggestions",
        "_find_capitalization_suggestions",
        "_find_comma_after_intro_suggestions",
        "_find_terminal_punctuation_suggestions",
        "_find_confusable_suggestions",
        "_find_wiki_phrase_suggestions",
        "_find_contraction_suggestions",
        "_find_orphan_letter_join_suggestions",
        "_find_misplaced_space_suggestions",
        "_find_spelling_suggestions",
    ]

    def test_the_rules_are_asked_in_the_order_they_always_were(self):
        asked = re.findall(r"run\((_find_\w+)", ast.get_source_segment(SOURCE, ANALYZE) or SOURCE)
        self.assertEqual(self.EXPECTED, asked)


if __name__ == "__main__":
    unittest.main()
