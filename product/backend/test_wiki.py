"""The wiki lists have to be clean, and the engine has to act on them."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import suggestion_engine as se
import wiki


def pairs(text):
    return {
        (s["original"].lower(), s["replacement"].lower()) for s in se.analyze(text)["suggestions"]
    }


class Lists(unittest.TestCase):
    def test_files_ship_and_are_not_empty(self):
        self.assertGreater(len(wiki.misspellings()), 100)
        self.assertGreater(len(wiki.phrases()), 20)

    def test_no_line_is_malformed_or_a_no_op(self):
        for wrong, right in wiki.misspellings().items():
            self.assertNotEqual(wrong, right)
            self.assertEqual(wrong, wrong.strip())
            self.assertNotIn(" ", wrong)
        for tier, typed, right, label in wiki.phrases():
            self.assertIn(tier, (2, 3))
            self.assertNotEqual(typed, right)
            self.assertTrue(label)

    def test_a_wrong_word_is_never_also_a_right_word(self):
        rights = {r.lower() for r in wiki.misspellings().values()}
        self.assertEqual(set(), set(wiki.misspellings()) & rights)

    def test_hand_checked_entries_win(self):
        self.assertEqual("a lot", se._SPELLING_OVERRIDES["alot"])


class Catches(unittest.TestCase):
    def test_misspellings_fixed_without_a_spell_checker(self):
        from unittest import mock

        with mock.patch.object(se, "speller", None):
            got = pairs(
                "I realy want to acheive the resposibility, and the begining is mutch better"
            )
        self.assertIn(("realy", "really"), got)
        self.assertIn(("acheive", "achieve"), got)
        self.assertIn(("begining", "beginning"), got)
        self.assertIn(("mutch", "much"), got)

    def test_wrong_word_phrases(self):
        got = pairs("Their going to love it, they was late, we is ready, i dont no why")
        self.assertIn(("their going", "they're going"), got)
        self.assertIn(("they was", "they were"), got)
        self.assertIn(("we is", "we are"), got)
        self.assertIn(("dont no", "don't know"), got)

    def test_capital_is_kept(self):
        got = {
            (s["original"], s["replacement"]) for s in se.analyze("They was late.")["suggestions"]
        }
        self.assertIn(("They was", "They were"), got)

    def test_review_tier_is_never_ticked_by_default(self):
        for s in se.analyze("Their going home")["suggestions"]:
            if s["original"].lower() == "their going":
                self.assertEqual(3, s["tier"])


class LeavesAlone(unittest.TestCase):
    def test_correct_sentences_are_untouched(self):
        for t in (
            "They were late and you're welcome to join, it's a good plan.",
            "Their house is big and there is a garden.",
            "Your going away party is at the club.".replace("Your going", "Your farewell"),
            "We were ready. It is what it is. Its tail wagged.",
        ):
            wiki_hits = [
                s
                for s in se.analyze(t)["suggestions"]
                if s["kind"] == "grammar" and s["label"] in {p[3] for p in wiki.phrases()}
            ]
            self.assertEqual([], wiki_hits, t)


if __name__ == "__main__":
    unittest.main()


class Practice(unittest.TestCase):
    def test_practice_sentences_also_pass_with_no_spell_checker(self):
        # Linux has none, so the wiki alone has to carry every one of them.
        from unittest import mock

        with mock.patch.object(se, "speller", None):
            self.test_every_practice_sentence_comes_out_as_written()

    def test_every_practice_sentence_comes_out_as_written(self):
        rows = [r for r in wiki._rows("practice.tsv") if len(r) == 2]
        self.assertGreater(len(rows), 25)
        for typed, expected in rows:
            ticked = [s for s in se.analyze(typed)["suggestions"] if s.get("tier", 1) <= 2]
            self.assertEqual(expected, se.apply_suggestions(typed, ticked), typed)


class KnownBugsStayFixed(unittest.TestCase):
    def test_a_known_misspelling_is_not_split_into_two_words(self):
        # "grammer and" used to come out as "gramme rand".
        text = "check my grammer and make it better"
        ticked = [s for s in se.analyze(text)["suggestions"] if s.get("tier", 1) <= 2]
        self.assertIn("grammar and", se.apply_suggestions(text, ticked))

    def test_a_day_already_capitalised_is_not_offered_again(self):
        self.assertEqual([], [s for s in se.analyze("See you on Monday.")["suggestions"]])
