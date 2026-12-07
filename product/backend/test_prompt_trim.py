"""Compress without a model: padding goes, every fact and all code stays."""

import unittest

from prompt_trim import trim


class Trim(unittest.TestCase):
    def test_chatty_prompt_gets_much_shorter_and_keeps_its_facts(self):
        src = (
            "Hi there, I was wondering if you could please write me an email to my landlord. "
            "Basically the heater has been broken for two weeks and I think that he is just "
            "ignoring my texts. I would really like you to keep it polite but firm, and actually "
            "mention that I will call the city if it is not fixed by Friday. Thank you so much!"
        )
        out = trim(src)
        self.assertLess(len(out), len(src) * 0.7)
        for fact in ("landlord", "two weeks", "ignoring my texts", "polite but firm", "Friday"):
            self.assertIn(fact, out)
        self.assertTrue(out.startswith("Write me an email"))
        self.assertNotIn("Thank", out)

    def test_tight_prompt_is_left_alone(self):
        src = "Refactor parse_config in config.py to return a tuple. Keep the public API."
        self.assertEqual(src, trim(src))

    def test_code_and_links_are_never_touched(self):
        src = "Could you please explain this?\n```\nx = really_just(very)  # please basically\n```\nSee https://a.b/just/really"
        out = trim(src)
        self.assertIn("x = really_just(very)  # please basically", out)
        self.assertIn("https://a.b/just/really", out)
        self.assertTrue(out.startswith("Explain this."))

    def test_just_meaning_only_is_kept(self):
        self.assertEqual("Change just the header.", trim("Change just the header."))

    def test_lines_and_bullets_survive(self):
        src = "Please write a plan:\n- I think that step one is setup\n- step two is tests\n\nThanks in advance!"
        self.assertEqual("Write a plan:\n- step one is setup\n- step two is tests", trim(src))

    def test_never_returns_nothing(self):
        for src in ("Thanks!", "Please", "Hey", ""):
            self.assertEqual(src, trim(src) or src)
            self.assertTrue(trim(src) == src or trim(src).strip())


if __name__ == "__main__":
    unittest.main()
