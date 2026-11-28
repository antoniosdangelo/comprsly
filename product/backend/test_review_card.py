"""The review card is the product's own card, on both machines.

It moved out of main.py so a Mac can import it (see review_card.py's
docstring). Two things have to stay true for that to be worth anything, and
both are checked here rather than trusted:

  1. The card asks its module for a fixed set of names. If someone adds a
     reference to a Windows-only helper, or configure() stops filling one in,
     the card raises at render time, on the user's screen, with a TypeError
     about None. The first test walks the class for every name it reads and
     fails here instead.

  2. Nothing in review_card.py may import a platform. The moment it does, the
     Mac cannot import it and the whole move was pointless.

Everything runs without a display and without a Mac. The card's real
appearance is a screenshot question, answered by the macOS smoke run and by
Antonio's own eyes on Windows.
"""

import ast
import builtins
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import review_card
from engine.geometry import card_corner, fit_on_one_screen, fit_within_window_and_screen

SOURCE = io.open(os.path.join(HERE, "review_card.py"), encoding="utf-8").read()
TREE = ast.parse(SOURCE)
CARD = [n for n in TREE.body
        if isinstance(n, ast.ClassDef) and n.name == "SuggestionPopup"][0]


def names_the_card_reads():
    """Every name SuggestionPopup reads that it does not itself define.

    The same walk that found the list configure() was written against. Local
    variables, arguments, comprehension targets, except-as names and nested
    function names are all bound by the class itself; builtins are Python's.
    What is left has to come from the module.
    """
    loads, bound = set(), set()
    for node in ast.walk(CARD):
        if isinstance(node, ast.Name):
            (loads if isinstance(node.ctx, ast.Load) else bound).add(node.id)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            bound.add(node.name)
            args = node.args
            for arg in (list(args.posonlyargs) + list(args.args)
                        + list(args.kwonlyargs)):
                bound.add(arg.arg)
            if args.vararg:
                bound.add(args.vararg.arg)
            if args.kwarg:
                bound.add(args.kwarg.arg)
        if isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        if isinstance(node, ast.comprehension):
            for target in ast.walk(node.target):
                if isinstance(target, ast.Name):
                    bound.add(target.id)
    return {n for n in loads if n not in bound and not hasattr(builtins, n)}


def a_full_configure():
    """Configure the card the way a platform layer does, with stand ins.

    Deliberately not main.py's call: this test runs on the Mac runner too,
    where main.py cannot be imported at all.
    """
    review_card.configure(
        scale=lambda px: int(round(px)),
        popup_width=560,
        design_width=560,
        min_text_length=20,
        brand_name="Comprsly",
        brand_primary="#6471db",
        ui_font="Helvetica",
        ui_font_semibold="Helvetica",
        gap_punch=False,
        non_activating=lambda win, owner=None: None,
        on_shown=lambda win: None,
        fit_monitor=lambda x, y, w, h: (x, y),
        fit_window_and_monitor=lambda x, y, w, h, ax, ay: (x, y),
        card_corner=lambda bx, by, ax, ay: "right",
        host_window_rect=lambda x, y: None,
        mark_image=lambda size: None,
        app_icon_image=lambda size: None,
        log_line=lambda message: None,
        log_error=lambda context: None,
    )


class EveryNameTheCardReadsIsOneThePlatformFillsIn(unittest.TestCase):
    """The guard that makes the move safe. A card that reads a name nobody
    sets raises on the user's screen, not here, and only on the platform that
    forgot it."""

    def test_the_module_defines_all_of_them(self):
        missing = sorted(n for n in names_the_card_reads()
                         if not hasattr(review_card, n))
        self.assertEqual([], missing,
                         "review_card.py has no %s for the card to read"
                         % ", ".join(missing))

    def test_configure_leaves_none_of_them_empty(self):
        a_full_configure()
        empty = sorted(n for n in names_the_card_reads()
                       if getattr(review_card, n, None) is None
                       # The one legitimate None: a build with no Pillow draws
                       # a text glyph instead of the logo, exactly as the
                       # badge does.
                       and n != "ImageTk")
        self.assertEqual([], empty,
                         "configure() does not fill in %s" % ", ".join(empty))

    def test_the_list_has_not_quietly_grown(self):
        """A reference to something new is not wrong, but it does need a
        platform to answer it, so it has to be noticed. If this fails, add the
        name to configure() and to this list in the same change."""
        self.assertEqual({
            "ACCENT_GREEN", "ACCENT_VIOLET", "BRAND_NAME", "BRAND_PRIMARY",
            "CORRECTNESS_ACCENT", "DESIGN_POPUP_WIDTH", "GAP_PUNCH", "ImageTk",
            "MIN_TEXT_LENGTH_TO_ANALYZE", "POPUP_BG", "POPUP_BORDER",
            "POPUP_CARD_BG", "POPUP_MUTED_BTN", "POPUP_SUBTEXT", "POPUP_TEXT",
            "POPUP_WIDTH", "S", "STEP2_TITLE", "SUGGESTION_CATEGORY",
            "UI_FONT", "UI_FONT_SEMIBOLD", "_blend", "_card_corner",
            "_draw_header_settings_icon", "_host_window_rect",
            "_load_app_icon_image", "_load_mark_dark_image",
            "estimate_tokens", "fit_on_one_monitor",
            "fit_within_window_and_monitor", "log", "log_exception",
            "make_window_non_activating", "tk", "tkfont", "window_shown",
        }, names_the_card_reads())


class TheCardNeverLearnsWhichPlatformItIsOn(unittest.TestCase):

    def test_it_imports_no_platform_module(self):
        banned = {"ctypes", "winreg", "win32api", "win32gui", "win32con",
                  "platform_mac", "main", "objc", "AppKit", "Quartz",
                  "ApplicationServices"}
        found = set()
        for node in ast.walk(TREE):
            if isinstance(node, ast.Import):
                found.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add(node.module.split(".")[0])
        self.assertEqual(set(), found & banned,
                         "review_card.py imports %s" % (found & banned))

    def test_it_names_no_windows_only_font(self):
        """Segoe UI does not exist on a Mac, and Tk substitutes silently, so
        a leftover literal is a card that looks wrong rather than one that
        fails outright. The family comes from the platform. Checked against
        the card's own code, since this file's docstrings say the word too."""
        for node in ast.walk(CARD):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotIn("Segoe", node.value,
                                 "a font family literal is left in the card")


class TheGapRingIsSkippedWhereThereIsNoColourKey(unittest.TestCase):
    """macOS has no colour key. It was measured dead twice and is written up in
    product/frontend/MACOS_UI.md. Punching the ring anyway would paint a
    magenta disc into the corner of the card."""

    def test_the_punch_is_conditional_on_the_platform_saying_it_can(self):
        finalize = [n for n in ast.walk(CARD)
                    if isinstance(n, ast.FunctionDef) and n.name == "_finalize"][0]
        reads = {n.id for n in ast.walk(finalize) if isinstance(n, ast.Name)}
        self.assertIn("GAP_PUNCH", reads)


class WhereACardFits(unittest.TestCase):
    """The arithmetic that used to be three Win32 shaped functions in main.py.
    Rectangles are (left, top, right, bottom) from the top left of the screen,
    which is what Win32 and the Accessibility API both give."""

    SCREEN = (0, 0, 1920, 1040)

    def test_a_card_that_fits_is_left_alone(self):
        self.assertEqual((300, 200),
                         fit_on_one_screen(300, 200, 560, 600, self.SCREEN))

    def test_one_hanging_off_the_right_is_pulled_back(self):
        self.assertEqual((1360, 200),
                         fit_on_one_screen(1500, 200, 560, 600, self.SCREEN))

    def test_one_above_the_top_is_pushed_down(self):
        self.assertEqual((300, 0),
                         fit_on_one_screen(300, -120, 560, 600, self.SCREEN))

    def test_a_card_wider_than_the_screen_sits_at_its_left_edge(self):
        """It cannot fit, so it is pinned rather than centred: a card half off
        the left edge hides its own checkboxes, which are on that side."""
        self.assertEqual((0, 0),
                         fit_on_one_screen(400, 300, 3000, 2000, self.SCREEN))

    def test_an_unknown_screen_changes_nothing(self):
        self.assertEqual((400, 300),
                         fit_on_one_screen(400, 300, 560, 600, None))

    def test_the_host_window_is_tighter_than_the_screen(self):
        """The snapped half and half bug from 2026-07-25: the screen has room,
        the window does not, and the card must stay in the window."""
        host = (960, 0, 1920, 1040)
        self.assertEqual((960, 100),
                         fit_within_window_and_screen(900, 100, 560, 600,
                                                      self.SCREEN, host))

    def test_without_a_host_window_it_is_the_screen_clamp(self):
        self.assertEqual(
            fit_on_one_screen(1500, 200, 560, 600, self.SCREEN),
            fit_within_window_and_screen(1500, 200, 560, 600, self.SCREEN, None))

    def test_a_window_narrower_than_the_card_pins_to_its_left(self):
        host = (700, 200, 1000, 400)
        self.assertEqual((700, 200),
                         fit_within_window_and_screen(800, 250, 560, 600,
                                                      self.SCREEN, host))


class WhichCornerTheBadgeNestsAt(unittest.TestCase):

    def test_room_to_the_right_grows_right(self):
        """The default, and the fix for the card covering the text being read:
        the box's content sits to the badge's left."""
        self.assertEqual("left", card_corner(900, 38, 560, (0, 0, 1920, 1040)))

    def test_a_badge_near_the_right_edge_grows_left(self):
        self.assertEqual("right", card_corner(1860, 38, 560, (0, 0, 1920, 1040)))

    def test_measured_from_the_badge_centre_not_its_edge(self):
        """The 2026-07-25 margin bug: using the edge over-estimated the room by
        half a badge, and the clamp then detached the card from the badge."""
        bounds, size, width = (0, 0, 1200, 800), 38, 560
        # A badge at 621 has its centre at 640, which leaves exactly 560 to
        # the right: the card fits, so it grows right. Measured from the
        # badge's right EDGE instead, as this used to be, the same badge looks
        # like it has only 541 and the card gets sent the other way.
        self.assertEqual("left", card_corner(621, size, width, bounds))
        # Two pixels further right and it genuinely does not fit.
        self.assertEqual("right", card_corner(623, size, width, bounds))

    def test_a_box_too_close_to_both_edges_picks_the_roomier_side(self):
        self.assertEqual("left", card_corner(300, 38, 560, (0, 0, 700, 800)))
        self.assertEqual("right", card_corner(400, 38, 560, (0, 0, 700, 800)))

    def test_nothing_known_about_the_screen_grows_right(self):
        self.assertEqual("left", card_corner(900, 38, 560, None))


if __name__ == "__main__":
    unittest.main()
