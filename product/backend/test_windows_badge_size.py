"""The Windows badge fits short boxes, and nothing else about it moved.

Windows is the shipped product, so this pins both halves of the
2026-12-01 change: a box too short for the badge now gets a smaller badge
that sits inside it, and every box that already held the badge places it
exactly where it always did.

The case it fixes, measured before the change: a collapsed composer is about
44 px tall and the laptop badge is 58, so the badge stuck out 7 px above and
7 below; a 30 px box, 14 each way.

Runs only on Windows, like test_audit_fixes, because main.py binds kernel32
at import. The windows-latest job runs it on every pull request.
"""

import os
import sys
import unittest

if sys.platform != "win32":
    raise unittest.SkipTest("the Windows layer; see the windows-latest job")

sys.argv = ["test_windows_badge_size.py"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import main as app                                       # noqa: E402
from engine.geometry import SHORT_BOX_MARGIN             # noqa: E402

FULL = app.BADGE_ICON_SIZE


class FakeBadge(object):
    """The two pieces of state _position_for reads, and nothing else."""
    MIN_SIZE = app.PersistentBadge.MIN_SIZE

    def __init__(self):
        self._current_app_label = "ChatGPT"
        self._size = FULL


def box(top, height, **extra):
    r = app._SimpleRect(100, top, 700, top + height)
    for key, value in extra.items():
        setattr(r, key, value)
    return r


def place(rect):
    """Size and position the way show_near does, with the final clamp to
    the window and monitor taken out: it asks Win32 what is on this screen
    right now, and it is not what this change is about."""
    badge = FakeBadge()
    badge._size = app.PersistentBadge._size_for_rect(badge, rect)
    real = app.fit_within_window_and_monitor
    app.fit_within_window_and_monitor = lambda x, y, w, h, ax, ay: (x, y)
    try:
        x, y = app.PersistentBadge._position_for(badge, rect)
    finally:
        app.fit_within_window_and_monitor = real
    return badge._size, x, y


class AShortBoxHoldsTheWholeBadge(unittest.TestCase):

    def test_every_short_height_keeps_the_badge_inside(self):
        for height in (FULL + 3, 44, 30, 20):
            rect = box(100, height)
            size, _x, y = place(rect)
            self.assertGreaterEqual(y, rect.top, "%d tall: out of the top"
                                    % height)
            self.assertLessEqual(y + size, rect.bottom,
                                 "%d tall: out of the bottom" % height)

    def test_it_keeps_the_same_margin_the_mac_and_linux_do(self):
        # Relative to the badge, which is 58 on a laptop and about 38 on a
        # monitor (CI's runner): a fixed 44 is only short on one of them.
        rect = box(100, FULL - 14)
        size, _x, y = place(rect)
        self.assertEqual(SHORT_BOX_MARGIN, y - rect.top)
        self.assertEqual(SHORT_BOX_MARGIN, rect.bottom - (y + size))

    def test_shrinking_keeps_its_distance_from_the_right_edge(self):
        """Smaller, but in the same place relative to the box's edge, so it
        does not wander left as the box gets shorter."""
        tall_size, tall_x, _ = place(box(100, 200))
        short_size, short_x, _ = place(box(100, 44))
        self.assertEqual(tall_x + tall_size, short_x + short_size)

    def test_it_never_shrinks_below_the_floor(self):
        size, _x, _y = place(box(100, 8))
        self.assertEqual(app.PersistentBadge.MIN_SIZE, size)


class EveryBoxThatAlreadyFitIsUntouched(unittest.TestCase):
    """The diff that proved this was run before and after against the
    shipped code: these rows were identical, byte for byte."""

    def test_a_tall_box_keeps_the_full_badge_centred(self):
        size, _x, y = place(box(100, 200))
        self.assertEqual(FULL, size)
        self.assertEqual(100 + 100 - FULL // 2, y)

    def test_a_terminal_badge_never_touches_the_pane_edge(self):
        """Split terminals, 2026-12-01: a badge as tall as the row touched
        the divider and read as spilling into the pane below. It keeps the
        chat boxes' gap from the pane edge, at a row and a half tall so it
        is big enough to see, growing up into the row above."""
        for line_h in (14, 17, 18, 25, 40):
            rect = app._pane_bottom_row(100, 900, 600, line_h)
            rect.line_h = line_h
            size, _x, y = place(rect)
            self.assertEqual(max(app.PersistentBadge.MIN_SIZE,
                                 min(round(line_h * 1.5), FULL)), size)
            self.assertEqual(SHORT_BOX_MARGIN, 600 - (y + size),
                             "%d row: not sitting just above the pane edge"
                             % line_h)

    def test_the_rect_the_watch_loop_builds_keeps_the_row_height(self):
        """The real app rebuilds the terminal row as a _BadgeRect before it
        sizes the badge. That copy dropped line_h, so the terminal rules
        above never ran outside these tests (found live, 2026-12-01)."""
        rect = app._BadgeRect(100, 583, 900, 600, line_h=17)
        size, _x, y = place(rect)
        self.assertEqual(min(26, FULL), size)
        self.assertEqual(SHORT_BOX_MARGIN, 600 - (y + size))

    def test_the_toolbar_row_layouts_are_left_to_their_own_rules(self):
        """Tuned per site and already clamped to their box; this change does
        not reach them, even when the box is short."""
        rect = box(100, 44, toolbar_row_top=110, toolbar_row_bottom=140)
        size, _x, _y = place(rect)
        self.assertEqual(FULL, size)

    def test_a_caret_point_is_not_mistaken_for_a_short_box(self):
        """Under 100 px wide the rectangle is a caret point, not a field,
        so its height says nothing about how big the badge may be."""
        rect = app._SimpleRect(300, 400, 340, 420)
        size, _x, _y = place(rect)
        self.assertEqual(FULL, size)


if __name__ == "__main__":
    unittest.main()
