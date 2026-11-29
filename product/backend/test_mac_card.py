"""The Mac card's own wiring: the answers macOS gives the shared card.

mac_card.py draws nothing, so there is nothing here about how the card looks.
What it does own is four answers and one decision, and all five are worth
pinning:

  * a design pixel is 1/1.5 of a point, the same conversion the badge made
  * the font family comes from what is really installed, not from a literal
  * there is no colour key, so the ring around the badge is not punched
  * Apply writes to the text box the card was opened on, whatever has the
    caret by then, because clicking the card activated us
  * and the application the user was typing in gets the front back

Runs without a Mac and without a display. The card on screen is the smoke
run's job, and it measures it in a screenshot.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import mac_card
import review_card
import suggestion_engine


class ADesignPixelInPoints(unittest.TestCase):
    """Antonio approved the card at 560 px on a 144 DPI panel. The same
    physical size in points is 560/1.5, which is the conversion mac_badge.py
    already made for the badge, and the first number to change when he sees
    it on a real Mac."""

    def test_the_card_is_373_points_wide(self):
        self.assertEqual(373, mac_card.scale(560))

    def test_it_is_the_badge_s_own_conversion_factor(self):
        """The badge took 58 px to 38 pt by dividing by 1.5 and dropping the
        fraction; this rounds, so the same 58 comes out 39. One point on one
        number nobody has seen on a Mac yet, and both move together when
        Antonio looks at it, which is why the FACTOR is what is pinned here
        rather than the two results agreeing."""
        import mac_badge
        self.assertEqual(1 / 1.5, mac_card.POINT_SCALE)
        self.assertEqual(38, int(58 * mac_card.POINT_SCALE))
        self.assertEqual(mac_badge.BADGE_SIZE, int(58 * mac_card.POINT_SCALE))

    def test_nothing_ever_scales_away_to_nothing(self):
        """A one pixel separator has to stay a visible line."""
        self.assertEqual(1, mac_card.scale(1))
        self.assertEqual(1, mac_card.scale(0))


class TheFontComesFromWhatIsInstalled(unittest.TestCase):
    """Segoe UI does not exist on a Mac and Tk substitutes silently, so a
    guessed family is a card that looks subtly wrong with nothing in the log
    to say why."""

    def fake_families(self, families):
        class Root:
            pass
        import tkinter.font as tkfont
        original = tkfont.families
        tkfont.families = lambda root=None: tuple(families)
        self.addCleanup(setattr, tkfont, "families", original)
        return Root()

    def test_it_takes_the_best_family_it_finds(self):
        root = self.fake_families(["Helvetica", "Helvetica Neue", "Monaco",
                                   "Helvetica Neue Medium"])
        self.assertEqual(("Helvetica Neue", "Helvetica Neue Medium"),
                         mac_card.pick_fonts(root))

    def test_a_mac_without_the_semibold_face_reuses_the_plain_one(self):
        """The headings lose their weight contrast. That is a flatter card,
        not a broken one, and the log says which happened."""
        root = self.fake_families(["Helvetica Neue", "Monaco"])
        self.assertEqual(("Helvetica Neue", "Helvetica Neue"),
                         mac_card.pick_fonts(root))

    def test_a_mac_with_none_of_them_still_gets_a_family(self):
        root = self.fake_families(["Monaco", "Courier"])
        plain, semibold = mac_card.pick_fonts(root)
        self.assertEqual(mac_card.PLAIN_FAMILIES[0], plain)
        self.assertEqual(plain, semibold)

    def test_tk_refusing_to_answer_is_not_an_error(self):
        import tkinter.font as tkfont
        original = tkfont.families

        def explode(root=None):
            raise RuntimeError("no display")

        tkfont.families = explode
        self.addCleanup(setattr, tkfont, "families", original)
        self.assertEqual((mac_card.PLAIN_FAMILIES[0],) * 2,
                         mac_card.pick_fonts(None))


class WhatMacOSTellsTheSharedCard(unittest.TestCase):

    def setUp(self):
        import tkinter.font as tkfont
        original = tkfont.families
        tkfont.families = lambda root=None: ("Helvetica Neue",)
        self.addCleanup(setattr, tkfont, "families", original)
        self.said = []
        mac_card.configure(None, log=self.said.append)

    def test_the_card_is_fully_configured(self):
        """The same check test_review_card makes of the Windows call: a name
        the card reads and nobody set raises on the user's screen."""
        from test_review_card import names_the_card_reads
        empty = sorted(n for n in names_the_card_reads()
                       if getattr(review_card, n, None) is None
                       and n not in ("ImageTk", "GAP_PUNCH"))
        self.assertEqual([], empty)

    def test_there_is_no_colour_key_so_the_ring_is_not_punched(self):
        """macOS has no -transparentcolor. It was measured dead twice; see
        product/frontend/MACOS_UI.md. Punching anyway would paint a magenta
        disc into the corner of the card."""
        self.assertFalse(review_card.GAP_PUNCH)

    def test_the_card_draws_its_own_buttons(self):
        """Measured on the runner 2026-11-28: Aqua drew the Apply button
        itself, kept the white text it was given and threw away the violet
        behind it, so the one control that changes the user's text was white
        on white. The screenshot in the smoke run is what proves the look;
        this pins the answer that gets the card there."""
        self.assertTrue(review_card.FLAT_BUTTONS)
        self.assertIs(review_card._FlatButton, review_card.button_class())

    def test_the_font_choice_is_printed(self):
        self.assertTrue(any("card fonts:" in line for line in self.said),
                        self.said)

    def test_the_palette_is_the_light_one_windows_ships(self):
        self.assertEqual(review_card.CARD_LIGHT["POPUP_BG"],
                         review_card.POPUP_BG)


class TheMacAsksAboutTheLanguageToo(unittest.TestCase):
    """The rules are English and used to run on everything, which is how an
    Italian prompt was offered "cosa non" -> "cos anon". The engine will only
    skip those rules if it is told what language the text is in, so every
    place the Mac analyses text has to ask.

    Read from the files rather than imported, because main_mac.py starts an
    AppKit application when it runs.
    """

    def source(self, name):
        with open(os.path.join(HERE, name), encoding="utf-8") as handle:
            return handle.read()

    def test_no_mac_call_site_takes_the_english_default(self):
        import re
        for name in ("main_mac.py", "mac_card.py"):
            bare = re.findall(r"suggestion_engine\.analyze\([^,)]*\)",
                              self.source(name))
            self.assertEqual([], bare, name)

    def test_they_all_go_through_the_shared_helper(self):
        for name in ("main_mac.py", "mac_card.py"):
            self.assertIn("analyze_in_its_own_language", self.source(name), name)

    def test_the_bundle_carries_the_detector(self):
        """A module PyInstaller does not pack is an app that crashes on the
        first keystroke in the real world and never in CI."""
        spec = os.path.join(HERE, "..", "build", "Comprsly-mac.spec")
        with open(spec, encoding="utf-8") as handle:
            self.assertIn("'language'", handle.read())


class ApplyWritesToTheBoxTheCardWasOpenedOn(unittest.TestCase):
    """The macOS fact the card is built around: clicking a background
    application's window activates that application, so by the time Apply
    runs, the caret is ours and not the user's. Writing to the captured
    element sidesteps the whole question."""

    SENTENCE = "i think we should go ahead and and update teh readme."

    def setUp(self):
        self.written = []
        self.activated = []
        original_write = mac_card.input.write_into
        original_activate = mac_card.window.activate_app
        original_front = mac_card.accessibility.frontmost

        def write_into(element, text, settle=0.4):
            self.written.append((element, text))
            return "accessibility"

        mac_card.input.write_into = write_into
        mac_card.window.activate_app = lambda pid: self.activated.append(pid)
        mac_card.accessibility.frontmost = lambda trace=None: (4242, "x", "TextEdit")
        self.addCleanup(setattr, mac_card.input, "write_into", original_write)
        self.addCleanup(setattr, mac_card.window, "activate_app", original_activate)
        self.addCleanup(setattr, mac_card.accessibility, "frontmost", original_front)

    def card(self):
        """A MacCard with no Tk root. SuggestionPopup touches Tk only when it
        builds a window, and nothing here builds one."""
        card = mac_card.MacCard(None)
        card.element = "the text box"
        card.owner_pid = 4242
        card.text = self.SENTENCE
        return card

    def test_the_ticked_fixes_are_written_to_that_element(self):
        card = self.card()
        found = suggestion_engine.analyze(self.SENTENCE)["suggestions"]
        self.assertTrue(found, "the rules found nothing to tick")
        how = card.apply(found)
        self.assertEqual("accessibility", how)
        element, text = self.written[0]
        self.assertEqual("the text box", element)
        self.assertEqual(suggestion_engine.apply_suggestions(self.SENTENCE, found),
                         text)
        self.assertNotEqual(self.SENTENCE, text)

    def test_unticking_everything_writes_nothing_at_all(self):
        """Apply with no boxes ticked is a dismissal, not an empty write. The
        Windows card has always behaved this way."""
        card = self.card()
        self.assertIsNone(card.apply([]))
        self.assertEqual([], self.written)

    def test_the_user_gets_their_application_back(self):
        card = self.card()
        card.apply(suggestion_engine.analyze(self.SENTENCE)["suggestions"])
        self.assertEqual([4242], self.activated)

    def test_focus_is_handed_back_even_when_the_write_failed(self):
        """A refused write must not also leave the user in front of our own
        window with no way back to what they were typing."""
        mac_card.input.write_into = lambda element, text, settle=0.4: None
        card = self.card()
        self.assertIsNone(card.apply(
            suggestion_engine.analyze(self.SENTENCE)["suggestions"]))
        self.assertEqual([4242], self.activated)

    def test_what_happened_is_reported_to_the_caller(self):
        seen = []
        card = mac_card.MacCard(None, on_applied=lambda text, how: seen.append((text, how)))
        card.element, card.owner_pid, card.text = "box", 1, self.SENTENCE
        card.apply(suggestion_engine.analyze(self.SENTENCE)["suggestions"])
        self.assertEqual(1, len(seen))
        self.assertEqual("accessibility", seen[0][1])


if __name__ == "__main__":
    unittest.main()
