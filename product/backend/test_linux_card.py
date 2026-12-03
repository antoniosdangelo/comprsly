"""The Linux card's own wiring: the answers Linux gives the shared card.

linux_card.py draws nothing, so there is nothing here about how the card
looks. What it owns is a handful of answers, and each is worth pinning
because getting one wrong gives a card that is subtly wrong rather than one
that fails:

  * a design pixel is a pixel, as on Windows and unlike macOS
  * the font family comes from what is really installed, not from a literal
  * there is no colour key, so the ring around the badge is not punched
  * X11 Tk keeps a button's colour, so the card keeps its real buttons
  * Apply writes to the box the card was opened on, whatever has the caret
    by the time it is clicked

Skipped on macOS where a display is needed, for the reason written up in
test_review_card.py: a Tk root in a bare process on a Mac ends the process
rather than raising.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import linux_card
import review_card
import suggestion_engine

SENTENCE = "i think we should fix teh readme and and move on, if that helps"
BOX = (400, 300, 900, 540)


class ADesignPixelIsAPixel(unittest.TestCase):
    """Unlike macOS, which measures in points and needed 560 to become 373.
    X11 counts pixels and so does Windows, so the card is the size it was
    drawn."""

    def test_the_card_is_560_wide(self):
        self.assertEqual(560, linux_card.scale(560))

    def test_nothing_scales_away_to_nothing(self):
        """A one pixel separator has to stay a visible line."""
        self.assertEqual(1, linux_card.scale(1))
        self.assertEqual(1, linux_card.scale(0))


class TheFontComesFromWhatIsInstalled(unittest.TestCase):
    """A family that is not installed is substituted silently, so a guess
    gives a card that looks subtly wrong with nothing in the log to say
    why."""

    def fake_families(self, families):
        import tkinter.font as tkfont
        original = tkfont.families
        tkfont.families = lambda root=None: tuple(families)
        self.addCleanup(setattr, tkfont, "families", original)
        return None

    def test_it_takes_the_best_family_it_finds(self):
        self.fake_families(["DejaVu Sans", "Cantarell", "Cantarell Bold"])
        self.assertEqual(("Cantarell", "Cantarell Bold"),
                         linux_card.pick_fonts(None))

    def test_a_desktop_without_the_bold_face_reuses_the_plain_one(self):
        """The headings lose their weight contrast. A flatter card, not a
        broken one, and the log says which happened."""
        self.fake_families(["Cantarell", "Monospace"])
        self.assertEqual(("Cantarell", "Cantarell"),
                         linux_card.pick_fonts(None))

    def test_a_desktop_with_none_of_them_still_gets_a_family(self):
        self.fake_families(["Monospace", "Fixed"])
        plain, semibold = linux_card.pick_fonts(None)
        self.assertIn(plain, linux_card.PLAIN_FAMILIES)
        self.assertEqual(plain, semibold)

    def test_tk_refusing_to_answer_is_not_an_error(self):
        import tkinter.font as tkfont
        original = tkfont.families

        def explode(root=None):
            raise RuntimeError("no display")

        tkfont.families = explode
        self.addCleanup(setattr, tkfont, "families", original)
        plain, semibold = linux_card.pick_fonts(None)
        self.assertIn(plain, linux_card.PLAIN_FAMILIES)
        self.assertEqual(plain, semibold)


class WhatLinuxTellsTheSharedCard(unittest.TestCase):

    def setUp(self):
        import tkinter.font as tkfont
        original = tkfont.families
        tkfont.families = lambda root=None: ("Cantarell",)
        self.addCleanup(setattr, tkfont, "families", original)
        self.said = []
        linux_card.configure(None, log=self.said.append)

    def test_the_card_is_fully_configured(self):
        """The same check the other two platforms make: a name the card
        reads and nobody set raises on the user's screen."""
        from test_review_card import names_the_card_reads
        empty = sorted(n for n in names_the_card_reads()
                       if getattr(review_card, n, None) is None
                       and n not in ("ImageTk", "GAP_PUNCH", "FLAT_BUTTONS"))
        self.assertEqual([], empty)

    def test_there_is_no_colour_key_so_the_ring_is_not_punched(self):
        """-transparentcolor is Windows only. Punching anyway would paint a
        magenta disc into the corner of the card."""
        self.assertFalse(review_card.GAP_PUNCH)

    def test_the_card_keeps_its_real_buttons(self):
        """Aqua throws away a button's colour and the Mac has to paint its
        own. X11 Tk keeps it, so the card keeps the button Antonio
        approved."""
        self.assertFalse(review_card.FLAT_BUTTONS)
        self.assertIs(review_card.tk.Button, review_card.button_class())

    def test_the_font_choice_is_printed(self):
        self.assertTrue(any("card fonts:" in line for line in self.said),
                        self.said)

    def test_the_palette_is_the_light_one_windows_ships(self):
        self.assertEqual(review_card.CARD_LIGHT["POPUP_BG"],
                         review_card.POPUP_BG)


class ApplyWritesToTheBoxTheCardWasOpenedOn(unittest.TestCase):
    """By the time Apply is clicked the user may have clicked somewhere
    else. Writing to the captured element sidesteps the question."""

    def setUp(self):
        self.written = []
        original = linux_card.accessibility.write_text

        def write_text(element, new_text):
            self.written.append((element, new_text))
            return "accessibility"

        linux_card.accessibility.write_text = write_text
        self.addCleanup(setattr, linux_card.accessibility, "write_text",
                        original)

    def card(self):
        """A card with no Tk root. SuggestionPopup touches Tk only when it
        builds a window, and nothing here builds one."""
        card = linux_card.LinuxCard(None)
        card.element = "the text box"
        card.text = SENTENCE
        card.ai = False   # these are the step one rules; the AI has its own tests
        return card

    def test_with_the_ai_step_one_hands_over_to_step_two(self):
        """Fixes written, then the card waits for Compress instead of closing."""
        card = self.card()
        card.ai = True
        card.popup = _NoWindow()
        found = suggestion_engine.analyze_in_its_own_language(
            SENTENCE)["suggestions"]
        card.apply(found)
        self.assertEqual(1, len(self.written))
        self.assertEqual(["collapse_step1"], card.popup.calls)

    def test_with_the_ai_and_nothing_ticked_the_button_was_compress(self):
        card = self.card()
        card.ai = True
        card.popup = _NoWindow()
        compressed = []
        card.compress = compressed.append
        card.apply([])
        self.assertEqual([SENTENCE], compressed)
        self.assertEqual([], self.written)

    def test_the_ticked_fixes_are_written_to_that_element(self):
        card = self.card()
        found = suggestion_engine.analyze_in_its_own_language(
            SENTENCE)["suggestions"]
        self.assertTrue(found, "the rules found nothing to tick")
        card.popup = _NoWindow()
        self.assertEqual("accessibility", card.apply(found))
        element, text = self.written[0]
        self.assertEqual("the text box", element)
        self.assertEqual(
            suggestion_engine.apply_suggestions(SENTENCE, found), text)
        self.assertNotEqual(SENTENCE, text)

    def test_unticking_everything_writes_nothing_at_all(self):
        """Apply with no boxes ticked is a dismissal, not an empty write.
        The Windows card has always behaved this way."""
        card = self.card()
        card.popup = _NoWindow()
        self.assertIsNone(card.apply([]))
        self.assertEqual([], self.written)

    def test_what_happened_is_reported_to_the_caller(self):
        seen = []
        card = linux_card.LinuxCard(None,
                                    on_applied=lambda t, how: seen.append(how))
        card.element, card.text = "box", SENTENCE
        card.ai = False
        card.popup = _NoWindow()
        card.apply(suggestion_engine.analyze_in_its_own_language(
            SENTENCE)["suggestions"])
        self.assertEqual(["accessibility"], seen)

    def test_a_refused_write_is_reported_as_a_refusal(self):
        linux_card.accessibility.write_text = lambda element, text: None
        card = self.card()
        card.popup = _NoWindow()
        self.assertIsNone(card.apply(
            suggestion_engine.analyze_in_its_own_language(
                SENTENCE)["suggestions"]))


class _NoWindow(object):
    """Stands in for the popup when there is no display, and remembers what
    apply() asked of it."""

    window = None

    def __init__(self):
        self.calls = []

    def dismiss(self):
        self.calls.append("dismiss")

    def collapse_step1(self, fixed_count, on_compress, enough_text=True):
        self.calls.append("collapse_step1")
        return True


if __name__ == "__main__":
    unittest.main()
