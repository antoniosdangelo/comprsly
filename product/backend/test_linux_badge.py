"""The Linux badge, built for real where a display allows it.

Skipped on macOS, not because the badge means anything there but because Tk
starting on a Mac in a bare test process sends a selector NSApplication does
not answer and AppKit kills the whole run. That cost a CI round on 2026-11-29
and the fix is written up in test_review_card.py.

What a badge LOOKS like is never asked here. That is the smoke run's job, on
a real X server, in a screenshot. This asks the things a screenshot cannot:
that the window is the kind of window a badge has to be, that it lands where
the shared arithmetic said, and that its artwork and its hole are changed
together when the count changes.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import linux_badge
from platform_linux import window

BOX = (400, 300, 900, 540)


class WhereItGoes(unittest.TestCase):
    """Arithmetic, so no display and no Linux. The same two shared helpers
    Windows and macOS use, which is what makes the badge land in the same
    place on all three."""

    def test_it_docks_to_the_bottom_right_of_the_box(self):
        rect = linux_badge.badge_rect(BOX)
        self.assertEqual(linux_badge.BADGE_SIZE, rect.right - rect.left)
        self.assertEqual(linux_badge.BADGE_SIZE, rect.bottom - rect.top)
        self.assertLess(rect.right, BOX[2])        # inside the box
        self.assertGreater(rect.left, BOX[0])

    def test_the_mac_and_linux_agree_on_the_same_box(self):
        """Not a coincidence worth leaving to chance: both call the same two
        engine helpers, and a user on two machines should see the badge in
        the same place."""
        import mac_badge
        mine = linux_badge.badge_rect(BOX)
        theirs = mac_badge.badge_rect(BOX)
        self.assertEqual((theirs.left, theirs.top, theirs.right, theirs.bottom),
                         (mine.left, mine.top, mine.right, mine.bottom))

    def test_the_heat_runs_from_calm_to_hot(self):
        calm = linux_badge.heat_color(0)
        hot = linux_badge.heat_color(linux_badge.BADGE_HEAT_MAX)
        self.assertNotEqual(calm, hot)
        self.assertEqual(hot, linux_badge.heat_color(
            linux_badge.BADGE_HEAT_MAX + 5))       # clamped, not wrapped


@unittest.skipIf(sys.platform == "darwin",
                 "a Tk root aborts the process on the macOS runner")
class TheWindowItBuilds(unittest.TestCase):

    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except Exception as exc:                   # a machine with no display
            self.skipTest("no display: %s" % exc)
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        linux_badge.configure_art()
        self.clicks = []
        self.badge = linux_badge.LinuxBadge(
            self.root, on_click=lambda: self.clicks.append(1))
        self.addCleanup(self.badge.destroy)

    def test_it_is_borderless_and_where_the_arithmetic_said(self):
        rect = self.badge.show(BOX, 3)
        win = self.badge.window
        win.update_idletasks()
        self.assertTrue(win.overrideredirect())
        self.assertEqual(linux_badge.BADGE_SIZE, win.winfo_width())
        self.assertEqual((rect.left, rect.top),
                         (win.winfo_x(), win.winfo_y()))

    def test_it_reports_which_rung_it_reached(self):
        """Never None once shown: the smoke run reads this to say whether
        the badge is a round mark or a dark square, and None would read as
        'nobody asked'."""
        self.badge.show(BOX, 1)
        self.assertIn(self.badge.transparency, ("shaped", "opaque"))

    def test_a_forced_rung_is_taken_without_trying_the_better_one(self):
        badge = linux_badge.LinuxBadge(self.root, transparency="opaque")
        self.addCleanup(badge.destroy)
        badge.show(BOX, 2)
        self.assertEqual("opaque", badge.transparency)

    def test_it_draws_the_real_mark_and_not_the_fallback_letter(self):
        """badge_art answers None until it has been told where the assets
        are, and the badge then quietly draws a letter C. That is a badge
        that looks broken rather than one that fails, and nothing else in
        the product would notice, so it is pinned here."""
        self.badge.show(BOX, 3)
        self.assertIsNotNone(self.badge._photo,
                             "the badge fell back to the glyph, which means "
                             "configure_art was not called or the asset is "
                             "missing from the build")
        self.assertEqual("Label", self.badge._label.winfo_class())
        self.assertEqual("", str(self.badge._label.cget("text")))

    def test_a_click_reaches_the_card_exactly_once(self):
        """Once, not twice. Binding the window and the label both, which is
        what the Mac badge does, makes Tk run two bindings for one click:
        the label's, then its toplevel's. The second card opens on top of
        the first."""
        self.badge.show(BOX, 2)
        # A real click only reaches a widget that is really on screen.
        self.badge.window.update()
        self.badge._label.event_generate("<ButtonRelease-1>")
        self.assertEqual([1], self.clicks)

    def test_the_artwork_changes_only_when_the_count_does(self):
        self.badge.show(BOX, 1)
        first = self.badge._photo
        self.badge.show(BOX, 1)
        self.assertIs(first, self.badge._photo, "repainted for nothing")
        self.badge.show(BOX, 4)
        self.assertIsNot(first, self.badge._photo, "the count changed and "
                                                   "the badge did not")

    def test_the_hole_is_recut_when_the_artwork_changes(self):
        """A shaped window keeps the hole it was given. New artwork through
        an old hole reads as a clipped badge, so the two move together."""
        self.badge.show(BOX, 1)
        # Patched only now, so that building the badge does not count as a
        # recut: the first show legitimately cuts the hole once.
        recut = []
        was = window.cut_to_shape
        window.cut_to_shape = lambda win, image: recut.append(image) or True
        self.addCleanup(setattr, window, "cut_to_shape", was)
        self.badge.transparency = "shaped"         # as a real X server gives
        self.badge.show(BOX, 5)
        self.assertEqual(1, len(recut), "the hole was not recut")
        self.badge.show(BOX, 5)
        self.assertEqual(1, len(recut), "recut for an unchanged count")

    def test_a_one_line_field_gets_a_smaller_badge_inside_it(self):
        """A real window, not arithmetic: a 34 pixel field is too short for
        a 38 pixel badge with an 11 pixel gap, so the badge shrinks and the
        window really is the smaller size, inside the field."""
        field = (100, 100, 700, 134)
        rect = self.badge.show(field, 2)
        win = self.badge.window
        win.update_idletasks()
        self.assertLess(win.winfo_width(), linux_badge.BADGE_SIZE)
        self.assertEqual(rect.right - rect.left, win.winfo_width())
        self.assertGreaterEqual(win.winfo_y(), field[1])
        self.assertLessEqual(win.winfo_y() + win.winfo_height(), field[3])

    def test_moving_to_another_box_moves_the_window(self):
        self.badge.show(BOX, 1)
        first = (self.badge.window.winfo_x(), self.badge.window.winfo_y())
        self.badge.show((100, 100, 400, 260), 1)
        self.badge.window.update_idletasks()
        self.assertNotEqual(first, (self.badge.window.winfo_x(),
                                    self.badge.window.winfo_y()))


if __name__ == "__main__":
    unittest.main()
