"""Fixes from the December 2026 audit: each case below came out wrong before."""

import unittest

import suggestion_engine as se


def fixed(text):
    return se.apply_suggestions(text, se.analyze_in_its_own_language(text)["suggestions"])


class DeletedPleasantriesTakeTheirPunctuation(unittest.TestCase):
    def test_no_stray_marks_left_behind(self):
        for before, after in (
            ("I think teh code is broken, thanks in advance.", "I think the code is broken."),
            ("Please fix this. Thanks in advance.", "Please fix this."),
            ("Fix it. Thanks in advance!", "Fix it."),
            ("Thanks in advance, please fix the login.", "Please fix the login."),
        ):
            self.assertEqual(after, fixed(before))


class CodeAndPathsAreLeftAlone(unittest.TestCase):
    def test_inline_code_keeps_its_dots(self):
        self.assertIn("self.teh = 1", fixed("call self.teh = 1 now"))
        self.assertIn("obj.teh()", fixed("run obj.teh() please"))

    def test_paths_are_not_spell_checked(self):
        out = fixed("see the file ~/docs/teh_notes.md or /etc/teh/conf")
        self.assertIn("~/docs/teh_notes.md", out)
        self.assertIn("/etc/teh/conf", out)
        self.assertIn(r"C:\Users\teh\file", fixed(r"open C:\Users\teh\file now"))

    def test_a_real_missing_space_is_still_fixed(self):
        self.assertIn("done. next", fixed("done.next thing").lower())


class ApplyIsSafeWhenTheTextMoved(unittest.TestCase):
    def test_fixes_for_old_offsets_are_dropped(self):
        old = "I think teh code works"
        suggestions = se.analyze_in_its_own_language(old)["suggestions"]
        new = "Hello, XX" + old
        out = se.apply_suggestions(new, suggestions)
        self.assertIn("teh code works", out)
        self.assertNotIn("s.ode", out)

    def test_indent_and_trailing_blank_lines_survive(self):
        out = fixed("  teh code is broken\n\n")
        self.assertTrue(out.startswith("  "))
        self.assertTrue(out.endswith("\n\n"))
        self.assertIn("The code is broken", out)


if __name__ == "__main__":
    unittest.main()
