"""Where the Mac badge goes, and that it is the real badge.

Everything here runs without a Mac and without a display, because it is
arithmetic plus one reading of the source. The window itself needs a window
server and is covered by the smoke run, which measures it in a screenshot.
"""

import ast
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from engine.geometry import badge_in_box


def box(left, top, right, bottom):
    return (left, top, right, bottom)


class ABadgeDockedAtTheRightEndOfTheBottomRow(unittest.TestCase):
    """The rule Antonio asked for by name on 2026-11-25, after the badge was
    reported three times for moving around while he typed. The bottom row of
    the pane does not move; the caret's line does."""

    def test_it_sits_inside_the_box_at_the_bottom_right(self):
        rect = badge_in_box(box(100, 0, 500, 400), 38, 11)
        self.assertEqual((451, 351, 489, 389),
                          (rect.left, rect.top, rect.right, rect.bottom))

    def test_the_inset_is_the_same_on_both_edges(self):
        """It used to be eleven in from the right and flush against the
        bottom. Antonio spotted it in a Linux screenshot on 2026-12-01: a
        badge sitting exactly on the bottom edge of a text box reads as
        overlapping the window frame below it, and the lopsided margin shows
        even where it does not overlap anything."""
        box_right, box_bottom, inset = 500, 400, 11
        rect = badge_in_box(box(100, 0, box_right, box_bottom), 38, inset)
        self.assertEqual(inset, box_right - rect.right)
        self.assertEqual(inset, box_bottom - rect.bottom)

    def test_it_is_square(self):
        for height in (200, 49, 34):
            rect = badge_in_box(box(0, 0, 300, height), 38, 11)
            self.assertEqual(rect.right - rect.left, rect.bottom - rect.top,
                             height)

    def test_the_inset_is_measured_from_the_right_edge(self):
        self.assertEqual(500, badge_in_box(box(0, 0, 500, 400), 40, 0).right)
        self.assertEqual(490, badge_in_box(box(0, 0, 500, 400), 40, 10).right)

    def test_a_box_narrower_than_the_badge_still_gets_an_answer(self):
        """A one line search field is narrower than the badge is wide. It must
        produce a rectangle rather than raise; placing it well is a question
        for a Mac, placing it at all is this function's job."""
        rect = badge_in_box(box(0, 0, 20, 30), 38, 11)
        self.assertEqual(rect.right - rect.left, rect.bottom - rect.top)
        self.assertGreater(rect.right - rect.left, 0)

    def test_a_one_line_field_holds_the_whole_badge(self):
        """The audit's finding, 2026-12-01. A 38 point badge with an 11
        point gap needs a 60 point box; a search field is about 34 and a URL
        bar about 28. The old rule stuck the badge 15 and 21 points out of
        the top, and the bottom gap added that morning made both 11 worse.
        Every height here has to keep the badge inside the box."""
        for height in (60, 59, 49, 40, 34, 28, 20, 14):
            top, bottom = 100, 100 + height
            rect = badge_in_box(box(0, top, 600, bottom), 38, 11)
            self.assertGreaterEqual(rect.top, top, "%d tall: pokes out of "
                                    "the top" % height)
            self.assertLessEqual(rect.bottom, bottom, "%d tall: pokes out of "
                                 "the bottom" % height)

    def test_it_does_not_jump_where_the_two_rules_meet(self):
        """A box growing as you type crosses from the short rule to the
        corner rule. The badge must move a point, not leap."""
        corner = badge_in_box(box(0, 100, 600, 160), 38, 11)
        centred = badge_in_box(box(0, 100, 600, 159), 38, 11)
        self.assertLessEqual(abs(corner.top - centred.top), 1)
        self.assertEqual(corner.right - corner.left,
                         centred.right - centred.left)

    def test_it_never_shrinks_below_the_floor(self):
        rect = badge_in_box(box(0, 0, 600, 8), 38, 11, min_size=13)
        self.assertEqual(13, rect.right - rect.left)


class TheMacWindowIsTheSizeTheBoxAllows(unittest.TestCase):
    """MacBadge.show used to choose a size, ask for a rectangle, and build
    the window at the size it chose. Once badge_rect shrinks a badge to fit
    a one line field, that builds a 38 point window on a 30 point rectangle
    and the badge sticks out of the box it was shrunk to fit. Caught by
    reading show() before the shrink shipped, not after.

    Read as source rather than run, like the rest of this file: building
    the badge needs a window server, and a Tk root on the macOS runner ends
    the process rather than raising.
    """

    def show_source(self):
        path = os.path.join(HERE, "mac_badge.py")
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read(), filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "show":
                return ast.unparse(node)
        self.fail("MacBadge.show is gone")

    def test_the_size_comes_from_the_rectangle_after_it_is_placed(self):
        source = self.show_source()
        placed = source.index("badge_rect(")
        sized = source.index("size = rect.right - rect.left")
        built = source.index("self._build(size")
        self.assertLess(placed, sized)
        self.assertLess(sized, built)


class TheMacBadgeAsksTheSharedGeometry(unittest.TestCase):
    """mac_badge imports tkinter, which exists on both machines this suite
    runs on, but it never opens a window at import."""

    def test_badge_rect_matches_the_engine(self):
        import mac_badge
        text_box = box(79, 156, 665, 538)
        rect = mac_badge.badge_rect(text_box)
        expected = badge_in_box(text_box, mac_badge.BADGE_SIZE,
                                mac_badge.BADGE_INSET,
                                mac_badge.BADGE_MIN_SIZE)
        self.assertEqual((expected.left, expected.top, expected.right, expected.bottom),
                          (rect.left, rect.top, rect.right, rect.bottom))

    def test_the_badge_is_inside_the_text_box(self):
        import mac_badge
        rect = mac_badge.badge_rect((79, 156, 665, 538))
        self.assertLess(rect.right, 665)
        self.assertLessEqual(rect.bottom, 538)
        self.assertGreater(rect.left, 79)

    def test_the_heat_colour_runs_green_to_red(self):
        import mac_badge
        clean = mac_badge.heat_color(0)
        busy = mac_badge.heat_color(mac_badge.BADGE_HEAT_MAX)
        self.assertGreater(clean[1], clean[0], "clean should be greener than red")
        self.assertGreater(busy[0], busy[1], "busy should be redder than green")


class ItDrawsTheProductsBadgeAndNotAStandIn(unittest.TestCase):
    """The reason this file exists. The smoke run used to draw a purple circle
    on a Tk canvas, which shared no code with the product, so a screenshot of
    it could not tell you anything about the badge users would see.

    Read as source rather than run, because the drawing needs a window server.
    """

    def tree(self):
        path = os.path.join(HERE, "mac_badge.py")
        with open(path, encoding="utf-8") as handle:
            return ast.parse(handle.read(), filename=path)

    def test_the_picture_comes_from_the_shared_artwork(self):
        src = ast.unparse(self.tree())
        self.assertIn("badge_art.make_heat_badge_image", src)

    def test_it_never_asks_for_the_windows_colour_key(self):
        """Flattening onto the key colour is what turns the Mac badge into a
        dark square. badge_art only does it when asked, so the Mac must never
        ask."""
        src = ast.unparse(self.tree())
        self.assertNotIn("key_color=", src)

    def test_every_widget_takes_its_background_from_the_ladder(self):
        """The toplevel being transparent is not enough: the first CI
        screenshot was an opaque Canvas drawn over a transparent window. Any
        literal background colour here is that bug coming back."""
        src = ast.unparse(self.tree())
        self.assertIn("window.badge_background", src)
        tree = self.tree()
        literals = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.keyword) and node.arg == "bg"
            and isinstance(node.value, ast.Constant)
        ]
        self.assertEqual([], literals,
                          "a widget is given a hardcoded background")

    def test_the_app_turns_itself_into_an_accessory(self):
        """Tk makes this a regular application with a Dock icon and a menu
        bar, whatever Info.plist says, and a regular application activates
        when it shows a window. The badge taking the caret is fatal."""
        path = os.path.join(HERE, "main_mac.py")
        with open(path, encoding="utf-8") as handle:
            src = ast.unparse(ast.parse(handle.read(), filename=path))
        self.assertIn("become_accessory_app", src)

    def test_it_is_positioned_before_it_is_ever_mapped(self):
        """withdraw() then deiconify() on an overrideredirect Aqua window is
        one more candidate for a badge that never appeared. Built in place
        instead, so the only flash possible is one frame in the right spot."""
        build = next(
            node for cls in ast.walk(self.tree())
            if isinstance(cls, ast.ClassDef) and cls.name == "MacBadge"
            for node in cls.body
            if isinstance(node, ast.FunctionDef) and node.name == "_build")
        src = ast.unparse(build)
        self.assertNotIn("withdraw", src)
        self.assertIn("geometry", src, "it is mapped without a position")

    def test_it_gives_key_status_back_after_tk_takes_it(self):
        """Tk's own map makes the window key, which is what greyed out
        TextEdit's title bar the moment the badge appeared. Every Tk level
        way of preventing that reported success and did nothing, so it is
        undone through AppKit instead."""
        src = ast.unparse(self.tree())
        self.assertIn("window.float_without_activating", src)

    def test_it_sets_the_title_appkit_finds_it_by(self):
        src = ast.unparse(self.tree())
        self.assertIn("window.BADGE_WINDOW_TITLE", src)

    def test_the_clearing_happens_after_the_window_is_mapped(self):
        """Tk does not create an NSWindow until it maps, so the first version
        of this ran during construction and found nothing on four CI rounds
        in a row, while the report said the ladder had fallen back."""
        show = next(
            node for cls in ast.walk(self.tree())
            if isinstance(cls, ast.ClassDef) and cls.name == "MacBadge"
            for node in cls.body
            if isinstance(node, ast.FunctionDef) and node.name == "show")
        src = ast.unparse(show)
        self.assertIn("deiconify", src)
        self.assertLess(src.index("deiconify"), src.index("_upgrade"),
                        "the upgrade runs before the window exists")

    def test_a_cleared_window_moves_its_widgets_backgrounds_too(self):
        """A transparent window with an opaque Label painted over it is an
        opaque badge. That is the whole lesson of the first CI screenshot."""
        upgrade = next(
            node for cls in ast.walk(self.tree())
            if isinstance(cls, ast.ClassDef) and cls.name == "MacBadge"
            for node in cls.body
            if isinstance(node, ast.FunctionDef) and node.name == "_upgrade")
        src = ast.unparse(upgrade)
        self.assertIn("badge_background", src)
        self.assertIn("_label", src)

    def test_a_cleared_window_has_appkit_draw_the_mark(self):
        """Tk draws nothing on a clear Aqua window, measured four rounds
        running. The picture comes from an NSImageView after the upgrade."""
        src = ast.unparse(self.tree())
        self.assertIn("window.attach_badge_image", src)
        self.assertIn("window.set_badge_image", src)

    def test_the_heat_ring_reaches_whichever_one_is_drawing(self):
        """Two things can be showing the badge and the count has to move both,
        or the ring freezes on whichever rung the window ended up on."""
        update = next(
            node for cls in ast.walk(self.tree())
            if isinstance(cls, ast.ClassDef) and cls.name == "MacBadge"
            for node in cls.body
            if isinstance(node, ast.FunctionDef) and node.name == "_update_heat")
        src = ast.unparse(update)
        self.assertIn("_label", src)
        self.assertIn("set_badge_image", src)

    def test_it_floats_without_taking_focus(self):
        src = ast.unparse(self.tree())
        self.assertIn("window.keep_on_top", src)
        self.assertIn("overrideredirect", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class OneClickIsOneClick(unittest.TestCase):
    """Binding the window and the label both makes Tk run two bindings for
    one click: the widget's own, then its toplevel's. The badge then opens
    two review cards, one on top of the other.

    Measured on Linux 2026-12-01, where the same two lines had been copied.
    On the Mac it had been there since the badge was written and nobody saw
    it, because a second card looks exactly like the first.

    Read as source rather than run, like the rest of this file: building the
    badge needs a window server, and a Tk root on the macOS runner ends the
    process rather than raising.
    """

    def clicks_bound(self):
        path = os.path.join(HERE, "mac_badge.py")
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read(), filename=path)
        found = []
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "bind"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == "<ButtonRelease-1>"):
                target = node.func.value
                found.append(target.id if isinstance(target, ast.Name)
                             else ast.unparse(target))
        return found

    def test_the_badge_binds_the_click_exactly_once(self):
        self.assertEqual(["win"], self.clicks_bound())

    def test_it_is_not_bound_in_a_loop_over_widgets(self):
        """The shape the bug had: `for widget in (win, label)`. One binding
        today could become two again the same way."""
        path = os.path.join(HERE, "mac_badge.py")
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read(), filename=path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.For):
                continue
            body = ast.unparse(node)
            self.assertNotIn("<ButtonRelease-1>", body,
                             "the click is bound inside a loop again")
