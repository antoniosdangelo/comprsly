"""The smoke run's verdicts, which are the only part of it a Mac is not needed for.

The value of mac_smoke.py is that it reports what it measured, and that a
permission macOS refused reads as BLOCKED and never as a pass. That promise
lives in a handful of pure functions, so they are tested here, on Windows, in
the same suite as everything else. The rest of that script is subprocess
plumbing only a Mac can run.

The badge verdict is the one worth reading twice. The first real CI run said
`transparency: keyed` and the screenshot showed a dark rectangle: the window
accepted the attribute and the widget inside it was still opaque. The verdict
is a measurement now, and the case where a window claims "keyed" while its
corners keep changing is pinned as FAILED here so it cannot come back quietly.
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "tools")))

import mac_smoke
import suggestion_engine
from mac_smoke import BLOCKED, FAILED, PASS, UNKNOWN

try:
    from PIL import Image
except Exception:          # pragma: no cover
    Image = None

GRANTED = "  pyobjc: installed\n  Accessibility permission: granted\n"
REFUSED = "  pyobjc: installed\n  Accessibility permission: NOT granted\n"

SENTENCE = "i think we should go ahead and and update teh readme."
CORRECTED = "I think we should go ahead and update the readme."


def state(pair):
    return pair[0]


def write_png(folder, name, color, size=(40, 40)):
    path = os.path.join(folder, name)
    Image.new("RGB", size, color).save(path)
    return path


class ACheckThatWasRefusedIsNeverAPass(unittest.TestCase):
    def test_the_normal_refusal(self):
        self.assertEqual(BLOCKED, state(mac_smoke.classify_check(2, REFUSED)))

    def test_a_refusal_still_reads_as_blocked_when_the_exit_code_is_lost(self):
        """A shell pipeline, a CI wrapper or a `| tee` can hand back 0. The text
        has to be enough on its own, or this script would report a pass on a
        machine where the product cannot work at all."""
        self.assertEqual(BLOCKED, state(mac_smoke.classify_check(0, REFUSED)))

    def test_a_pass_needs_both_the_code_and_the_words(self):
        self.assertEqual(PASS, state(mac_smoke.classify_check(0, GRANTED)))
        # Exit 0 with nothing to show for it is not a pass.
        self.assertEqual(FAILED, state(mac_smoke.classify_check(0, "")))

    def test_a_broken_build_is_failed_and_not_blocked(self):
        """pyobjc missing is our bug. A withheld permission is not. Reporting
        them the same way would hide the one we have to fix."""
        self.assertEqual(
            FAILED,
            state(mac_smoke.classify_check(3, "  pyobjc is not installed, so...")),
        )

    def test_a_crash_is_failed(self):
        self.assertEqual(
            FAILED,
            state(mac_smoke.classify_check(1, "Traceback (most recent call last):")),
        )

    def test_a_hang_and_an_unrunnable_binary_are_failed(self):
        self.assertEqual(FAILED, state(mac_smoke.classify_check(124, "")))
        self.assertEqual(FAILED, state(mac_smoke.classify_check(127, "")))


@unittest.skipIf(Image is None, "Pillow is not installed on this machine")
class AScreenshotWeDidNotGetIsNeverAPass(unittest.TestCase):
    """This used to judge a black frame by file size, because the Mac
    dependencies had no image library. Pillow is in them now, so the pixels
    are counted and the guess is gone."""

    def test_no_file_means_blocked(self):
        self.assertEqual(
            BLOCKED,
            state(mac_smoke.classify_screenshot(1, os.path.join(HERE, "nope.png"))),
        )

    def test_screencapture_missing_means_failed(self):
        self.assertEqual(FAILED, state(mac_smoke.classify_screenshot(127, "x.png")))

    def test_a_flat_image_means_blocked(self):
        """Screen Recording refused gives a frame of one colour, however many
        bytes the encoder happens to spend on it."""
        with tempfile.TemporaryDirectory() as folder:
            path = write_png(folder, "black.png", (0, 0, 0))
            self.assertEqual(BLOCKED, state(mac_smoke.classify_screenshot(0, path)))

    def test_an_empty_file_means_blocked(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shot.png")
            open(path, "wb").close()
            self.assertEqual(BLOCKED, state(mac_smoke.classify_screenshot(0, path)))

    def test_a_picture_with_something_in_it_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shot.png")
            img = Image.new("RGB", (40, 40), (10, 20, 30))
            for x in range(40):
                img.putpixel((x, x), (200, 100, 50 + x))
            img.save(path)
            self.assertEqual(PASS, state(mac_smoke.classify_screenshot(0, path)))

    def test_a_file_that_is_not_an_image_is_our_problem(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shot.png")
            with open(path, "wb") as handle:
                handle.write(b"not a png at all")
            self.assertEqual(FAILED, state(mac_smoke.classify_screenshot(0, path)))


class TheBadgeVerdictIsAMeasurement(unittest.TestCase):
    """A window that says it is transparent is not evidence that it is."""

    def test_untouched_corners_are_the_only_pass(self):
        self.assertEqual(PASS, state(mac_smoke.classify_badge("clear", 10.2, 180.0)))

    def test_a_window_that_claims_to_be_clear_and_paints_a_square_is_a_bug(self):
        """This is exactly what shipped the first time: the attribute was
        accepted, the widget inside it was opaque, and the report said keyed
        over a screenshot of a dark rectangle. It must never be a pass."""
        self.assertEqual(FAILED, state(mac_smoke.classify_badge("clear", 214.7, 180.0)))

    def test_a_declared_fallback_is_blocked_rather_than_failed(self):
        """alpha and opaque are documented rungs of the ladder. The square is
        visible, which is not what ships, but the app is behaving as written."""
        for mode in ("alpha", "opaque"):
            with self.subTest(mode=mode):
                self.assertEqual(
                    BLOCKED, state(mac_smoke.classify_badge(mode, 214.7, 180.0)))

    def test_a_badge_that_never_appeared_beats_every_other_complaint(self):
        """Corners that did not move only mean transparency if something was
        drawn at all. Checked first, or an app that failed to start would
        report a perfectly transparent badge."""
        self.assertEqual(FAILED, state(mac_smoke.classify_badge("clear", 0.0, 0.0)))
        self.assertEqual(FAILED, state(mac_smoke.classify_badge(None, 0.0, 0.0)))

    def test_a_window_that_said_nothing_still_gets_judged_on_its_pixels(self):
        """The app may die before printing its mode. The screenshot does not
        care, and a visible square is still reportable."""
        self.assertEqual(PASS, state(mac_smoke.classify_badge(None, 0.2, 80.0)))
        self.assertEqual(BLOCKED, state(mac_smoke.classify_badge(None, 214.7, 90.0)))

    def test_the_marks_own_soft_edge_does_not_count_as_a_square(self):
        """10.2 is what a correct badge measured on a real Mac: the mark's
        anti-aliasing bleeding a pixel past where the reference image says it
        ends. macOS is deliberately not asked to flatten that away."""
        self.assertEqual(PASS, state(mac_smoke.classify_badge("clear", 10.2, 181.5)))
        self.assertEqual(FAILED, state(mac_smoke.classify_badge("clear", 214.7, 167.4)))


@unittest.skipIf(Image is None, "Pillow is not installed on this machine")
class TheMeasurementComesFromTheBadgesOwnArtwork(unittest.TestCase):
    """The first version sampled the four corners of the 38x38 box and called
    a perfectly good badge a square. Two reasons, both of them the artwork's
    doing rather than noise: the heat dot sits IN the bottom right corner, and
    the mark's anti-aliased edge reaches the other three. macOS is deliberately
    not asked to flatten that edge, so it is there by design.

    Measured on one real CI run, over the pixels the artwork leaves fully
    transparent: the working badge moved them 10.2, a faint square 214.7, a
    solid one 232.9. A factor of twenty, which is what makes a threshold
    between them honest rather than tuned."""

    class Rect:
        def __init__(self, left, top, right, bottom):
            self.left, self.top, self.right, self.bottom = left, top, right, bottom

    def art(self, size=40, radius=16):
        """A stand in for the badge: an opaque disc on a transparent square."""
        from PIL import ImageDraw
        art = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        middle = size / 2
        ImageDraw.Draw(art).ellipse(
            (middle - radius, middle - radius, middle + radius, middle + radius),
            fill=(20, 20, 24, 255))
        return art

    def shots(self, folder, paint):
        """A screen before and after something is drawn at (20, 20)."""
        before = Image.new("RGB", (100, 100), (240, 240, 240))
        before.save(os.path.join(folder, "before.png"))
        after = before.copy()
        after.paste(paint, (20, 20), paint)
        after.save(os.path.join(folder, "after.png"))
        return (os.path.join(folder, "before.png"),
                os.path.join(folder, "after.png"))

    def measure(self, folder, paint, scale=1.0, art=None):
        before, after = self.shots(folder, paint)
        return mac_smoke.badge_deltas(before, after, self.Rect(20, 20, 60, 60),
                                      scale, art or self.art())

    def test_the_badge_itself_leaves_its_surroundings_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            invisible, mark = self.measure(folder, self.art())
        self.assertLess(invisible, mac_smoke.SQUARE_VISIBLE)
        self.assertGreater(mark, 100)

    def test_a_square_behind_the_badge_is_caught(self):
        """The failure this exists for. The mark is identical; only the
        transparent part of the picture is filled in."""
        paint = self.art()
        paint.paste((20, 20, 24, 255), (0, 0, 40, 40), None)
        paint.alpha_composite(self.art())
        with tempfile.TemporaryDirectory() as folder:
            invisible, mark = self.measure(folder, paint)
        self.assertGreater(invisible, mac_smoke.SQUARE_VISIBLE)
        self.assertGreater(mark, 100)

    def test_a_badge_that_never_drew_moves_neither(self):
        blank = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        with tempfile.TemporaryDirectory() as folder:
            invisible, mark = self.measure(folder, blank)
        self.assertLess(mark, mac_smoke.PIXEL_NOISE)
        self.assertLess(invisible, mac_smoke.PIXEL_NOISE)

    def test_a_retina_screenshot_is_cropped_and_masked_at_the_right_scale(self):
        """The Accessibility API answers in points and screencapture writes
        pixels. Getting this backwards measures empty desktop and calls a
        working badge missing."""
        big = self.art(size=80, radius=32)
        with tempfile.TemporaryDirectory() as folder:
            before = Image.new("RGB", (200, 200), (240, 240, 240))
            before.save(os.path.join(folder, "before.png"))
            after = before.copy()
            after.paste(big, (40, 40), big)
            after.save(os.path.join(folder, "after.png"))
            invisible, mark = mac_smoke.badge_deltas(
                os.path.join(folder, "before.png"),
                os.path.join(folder, "after.png"),
                self.Rect(20, 20, 60, 60), 2.0, self.art())
        self.assertLess(invisible, mac_smoke.SQUARE_VISIBLE)
        self.assertGreater(mark, 100)

    def test_the_masks_never_overlap(self):
        """A pixel cannot be both the mark and the space around it, and the
        soft edge between them belongs to neither."""
        invisible, mark = mac_smoke.badge_masks(self.art(), 1.0)
        both = [1 for a, b in zip(invisible.getdata(), mark.getdata()) if a and b]
        self.assertEqual([], both)
        self.assertTrue(any(invisible.getdata()), "nothing to check for a square")
        self.assertTrue(any(mark.getdata()), "nothing to check for a mark")


@unittest.skipIf(Image is None, "Pillow is not installed on this machine")
class WhereDidAnythingChangeAtAll(unittest.TestCase):
    """The question that comes after "the badge is not where it belongs".

    The first CI run of the real badge reported corners 0.0 AND centre 0.0:
    the rectangle was byte identical. From one cropped measurement that reads
    the same whether the badge drew somewhere else or never drew at all, and
    those need completely different fixes."""

    def shots(self, folder, paint=None):
        from PIL import ImageDraw
        before = Image.new("RGB", (200, 150), (240, 240, 240))
        # A menu bar with a clock in it, and a Dock, both of which move on
        # their own and would swamp a 38 point badge if they counted.
        ImageDraw.Draw(before).rectangle((0, 0, 199, 12), fill=(200, 200, 200))
        ImageDraw.Draw(before).rectangle((0, 135, 199, 149), fill=(180, 180, 180))
        after = before.copy()
        draw = ImageDraw.Draw(after)
        draw.rectangle((170, 2, 190, 10), fill=(90, 90, 90))      # the clock
        draw.rectangle((10, 138, 30, 147), fill=(20, 20, 20))     # the Dock
        if paint:
            draw.ellipse(paint, fill=(20, 20, 24))
        before.save(os.path.join(folder, "before.png"))
        after.save(os.path.join(folder, "after.png"))
        return (os.path.join(folder, "before.png"),
                os.path.join(folder, "after.png"))

    def test_a_badge_somewhere_else_is_found(self):
        with tempfile.TemporaryDirectory() as folder:
            before, after = self.shots(folder, paint=(60, 60, 97, 97))
            box = mac_smoke.changed_box(before, after, ignore_top=13,
                                        ignore_bottom=15)
        self.assertIsNotNone(box, "a badge on screen was reported as nowhere")
        left, top, right, bottom = box
        self.assertTrue(55 <= left <= 65 and 55 <= top <= 65, box)

    def test_a_badge_that_never_drew_is_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            before, after = self.shots(folder)
            box = mac_smoke.changed_box(before, after, ignore_top=13,
                                        ignore_bottom=15)
        self.assertIsNone(box, "the clock or the Dock was counted as the badge")

    def test_the_box_is_reported_in_points_not_pixels(self):
        """Everything else in the report talks in display points, so a Retina
        screenshot's pixel coordinates would be silently double."""
        self.assertEqual("(10, 20) to (30, 40), 20x20 points",
                         mac_smoke.describe_box((20, 40, 60, 80), scale=2.0))

    def test_nothing_says_so_in_words(self):
        self.assertEqual("nothing changed anywhere",
                         mac_smoke.describe_box(None, scale=1.0))


class TheTypedSentenceHasToArrive(unittest.TestCase):
    def test_exactly_what_was_sent(self):
        self.assertEqual(PASS, state(mac_smoke.classify_typed(SENTENCE, SENTENCE)))

    def test_landing_in_a_box_that_was_not_empty_is_still_a_pass(self):
        self.assertEqual(
            PASS, state(mac_smoke.classify_typed(SENTENCE, "old. " + SENTENCE)))

    def test_an_unreadable_box_is_failed(self):
        self.assertEqual(FAILED, state(mac_smoke.classify_typed(SENTENCE, None)))

    def test_something_else_entirely_is_failed(self):
        """A paste that went to the wrong window is the realistic way this
        breaks, and it looks like success from the sending end."""
        self.assertEqual(FAILED, state(mac_smoke.classify_typed(SENTENCE, "")))
        self.assertEqual(
            FAILED, state(mac_smoke.classify_typed(SENTENCE, "something else")))


class TheBadgeMustNotTakeTheCaret(unittest.TestCase):
    """The one thing that would make the badge unusable: appearing mid
    sentence and stealing focus from what you are typing in."""

    def test_focus_staying_put_is_the_pass(self):
        self.assertEqual(PASS, state(mac_smoke.classify_focus("TextEdit", "TextEdit")))

    def test_focus_moving_is_failed(self):
        self.assertEqual(
            FAILED, state(mac_smoke.classify_focus("TextEdit", "Comprsly")))

    def test_not_being_able_to_tell_is_failed_rather_than_assumed_fine(self):
        self.assertEqual(FAILED, state(mac_smoke.classify_focus("TextEdit", None)))


class TheCorrectionHasToLand(unittest.TestCase):
    def test_the_corrected_sentence_is_the_pass(self):
        self.assertEqual(
            PASS,
            state(mac_smoke.classify_correction(SENTENCE, CORRECTED, CORRECTED)))

    def test_unchanged_text_is_failed(self):
        """--fix-once can exit 0 having written nothing if the write was
        refused silently, so the box is read rather than the exit code."""
        self.assertEqual(
            FAILED,
            state(mac_smoke.classify_correction(SENTENCE, SENTENCE, CORRECTED)))

    def test_changed_into_something_else_is_failed(self):
        self.assertEqual(
            FAILED,
            state(mac_smoke.classify_correction(SENTENCE, "", CORRECTED)))

    def test_an_unreadable_box_is_failed(self):
        self.assertEqual(
            FAILED, state(mac_smoke.classify_correction(SENTENCE, None, CORRECTED)))


class TheRealSentenceReallyDoesGetCorrected(unittest.TestCase):
    """The smoke run compares the text box against what the rules produced, so
    if the rules found nothing the comparison would be vacuous. This runs the
    real engine on the real sentence, here, where a Mac is not needed."""

    def test_the_mistakes_that_need_no_dictionary_are_fixed(self):
        import suggestion_engine
        sys.path.insert(0, HERE)
        found = suggestion_engine.analyze(mac_smoke.TYPED_TEXT)["suggestions"]
        fixed = suggestion_engine.apply_suggestions(mac_smoke.TYPED_TEXT, found)
        self.assertNotEqual(mac_smoke.TYPED_TEXT, fixed)
        self.assertTrue(fixed.startswith("I think"), fixed)
        self.assertNotIn("and and", fixed)
        self.assertNotIn("teh", fixed)      # the override table knows this one

    def test_the_one_that_needs_a_dictionary_is_in_the_sentence(self):
        """The sentence carries a word no override table knows, so the run
        can tell a real checker from no checker. Here we only pin that it is
        still in there and still unknown to the table; whether it gets
        caught is the smoke run's verdict, on the machine itself."""
        import suggestion_engine
        self.assertIn(mac_smoke.DICTIONARY_ONLY, mac_smoke.TYPED_TEXT)
        self.assertNotIn(mac_smoke.DICTIONARY_ONLY,
                         suggestion_engine._SPELLING_OVERRIDES)

    @unittest.skipUnless(
        suggestion_engine.speller is not None
        and suggestion_engine.speller.is_available(),
        "needs a real spell checker on this machine")
    def test_and_a_real_checker_does_catch_it(self):
        found = suggestion_engine.analyze(mac_smoke.TYPED_TEXT)["suggestions"]
        fixed = suggestion_engine.apply_suggestions(mac_smoke.TYPED_TEXT, found)
        self.assertNotIn(mac_smoke.DICTIONARY_ONLY, fixed)


class HowMuchOfARectangleChanged(unittest.TestCase):
    """The measurement under the card's verdict, on pictures small enough to
    count by hand."""

    def shot(self, name, pixels):
        from PIL import Image
        path = os.path.join(self.dir, name)
        img = Image.new("RGB", (10, 10), (255, 255, 255))
        for xy, colour in pixels.items():
            img.putpixel(xy, colour)
        img.save(path)
        return path

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.blank = self.shot("blank.png", {})

    def test_an_identical_pair_changed_nothing(self):
        self.assertEqual(0.0, mac_smoke.changed_share(
            self.blank, self.shot("same.png", {}), (0, 0, 10, 10)))

    def test_ten_pixels_of_a_hundred_is_ten_per_cent(self):
        drawn = self.shot("drawn.png",
                          dict(((x, 0), (0, 0, 0)) for x in range(10)))
        self.assertEqual(10.0, mac_smoke.changed_share(self.blank, drawn,
                                                       (0, 0, 10, 10)))

    def test_a_shade_too_faint_to_see_does_not_count(self):
        """What the threshold is for: a window server that redraws the same
        pixels a shade apart must not read as a card."""
        faint = 255 - mac_smoke.CARD_PIXEL_CHANGE
        soft = self.shot("soft.png",
                         dict(((x, 0), (faint,) * 3) for x in range(10)))
        self.assertEqual(0.0, mac_smoke.changed_share(self.blank, soft,
                                                      (0, 0, 10, 10)))

    def test_only_the_rectangle_asked_about_is_counted(self):
        drawn = self.shot("corner.png",
                          dict(((x, 9), (0, 0, 0)) for x in range(10)))
        self.assertEqual(0.0, mac_smoke.changed_share(self.blank, drawn,
                                                      (0, 0, 10, 5)))
        self.assertEqual(20.0, mac_smoke.changed_share(self.blank, drawn,
                                                       (0, 5, 10, 10)))


class TheCardVerdictIsAMeasurementToo(unittest.TestCase):
    """Same discipline as the badge, for the same reason: the badge reported
    itself mapped, viewable and at exactly the right rectangle on a run where
    it drew nothing at all. What the app says about its own window is evidence,
    never the verdict."""

    def test_the_card_the_runner_really_drew_passes(self):
        """3.2 is not a number picked to pass: it is what the runner
        measured on 2026-11-28, three runs out of three, over the rectangle
        the app reported, between the shot before the card and the shot of
        it. The same card was photographed, and its Apply button worked."""
        verdict, why = mac_smoke.classify_card((332, 142, 705, 453), 3.22)
        self.assertEqual(PASS, verdict)
        self.assertIn("3.2", why)

    def test_a_rectangle_that_never_changed_is_a_failure(self):
        """0.0 is measured too, from two quiet shots of the same screen."""
        verdict, why = mac_smoke.classify_card((100, 100, 660, 700), 0.0)
        self.assertEqual(FAILED, verdict)
        self.assertIn("nothing was drawn", why)

    def test_an_average_would_have_called_that_card_undrawn(self):
        """Why this is a share and not a mean. The same drawn card moved the
        average of its rectangle 5.5, under the badge's noise line of 6, so
        the run failed a card that was on screen and working. A card is
        mostly its own background; a badge is 38 points of solid colour."""
        self.assertLess(5.5, mac_smoke.PIXEL_NOISE)
        self.assertGreater(3.22, mac_smoke.CARD_DRAWN_SHARE)

    def test_an_app_that_never_said_where_the_card_is_is_a_failure(self):
        self.assertEqual(FAILED, state(mac_smoke.classify_card(None, 84.2)))

    def test_no_screenshot_is_blocked_rather_than_failed(self):
        """A refused screen recording permission is not a broken card."""
        self.assertEqual(BLOCKED,
                         state(mac_smoke.classify_card((0, 0, 10, 10), None)))

    def test_a_few_stray_pixels_do_not_count_as_a_card(self):
        self.assertEqual(
            FAILED, state(mac_smoke.classify_card(
                (0, 0, 10, 10), mac_smoke.CARD_DRAWN_SHARE / 2)))


class TheClickHasToReachTheButton(unittest.TestCase):

    def test_an_apply_that_ran_passes_and_says_how(self):
        verdict, why = mac_smoke.classify_click("accessibility", 0)
        self.assertEqual(PASS, verdict)
        self.assertIn("accessibility", why)

    def test_a_card_nobody_managed_to_click_is_a_failure(self):
        """Exit code 5 is --card-once's own word for "shown, never clicked".
        It is the interesting failure: the card drew and the click missed."""
        verdict, why = mac_smoke.classify_click(None, 5)
        self.assertEqual(FAILED, verdict)
        self.assertIn("never reached", why)

    def test_any_other_exit_is_also_a_failure(self):
        self.assertEqual(FAILED, state(mac_smoke.classify_click(None, 4)))
        self.assertEqual(FAILED, state(mac_smoke.classify_click(None, None)))


class TheButtonPositionIsCheckedBeforeItIsClicked(unittest.TestCase):
    """Found on Windows before this reached a Mac: Tk answers 1x1 at +0+0 for
    a button inside a fixed width holder until a full update(), so a position
    printed too early would have sent a real mouse click to the corner of the
    screen."""

    CARD = (120, 40, 680, 635)

    def test_a_button_on_the_card_passes(self):
        self.assertEqual(PASS, state(
            mac_smoke.classify_button(self.CARD, (200, 560))))

    def test_the_tk_not_laid_out_yet_answer_is_caught(self):
        verdict, why = mac_smoke.classify_button(self.CARD, (0, 0))
        self.assertEqual(FAILED, verdict)
        self.assertIn("not inside the card", why)

    def test_a_button_nobody_reported_is_a_failure(self):
        self.assertEqual(FAILED, state(
            mac_smoke.classify_button(self.CARD, None)))

    def test_no_card_means_nothing_to_check_against(self):
        self.assertEqual(FAILED, state(
            mac_smoke.classify_button(None, (200, 560))))

    def test_the_very_edge_of_the_card_still_counts(self):
        self.assertEqual(PASS, state(
            mac_smoke.classify_button(self.CARD, (680, 635))))


class FocusComesBackAfterApply(unittest.TestCase):
    """macOS activates an application when its window is clicked, so the card
    cannot keep focus through its own Apply. It can give it back, and that is
    what gets measured rather than claimed."""

    def test_the_app_the_user_was_typing_in_is_in_front_again(self):
        self.assertEqual(PASS, state(
            mac_smoke.classify_focus_returned("TextEdit", "TextEdit")))

    def test_being_left_in_front_ourselves_is_a_failure(self):
        verdict, why = mac_smoke.classify_focus_returned("TextEdit", "Comprsly")
        self.assertEqual(FAILED, verdict)
        self.assertIn("Comprsly", why)

    def test_an_unreadable_frontmost_app_is_a_failure(self):
        self.assertEqual(FAILED, state(
            mac_smoke.classify_focus_returned("TextEdit", None)))


class ReadingTkBackItsOwnGeometry(unittest.TestCase):
    """The card is sized by its content, so where it is comes from Tk's own
    geometry string rather than from anything this script computed."""

    def test_a_plain_geometry(self):
        self.assertEqual((120, 40, 680, 635),
                         mac_smoke.parse_geometry("560x595+120+40"))

    def test_a_window_placed_off_the_left_edge(self):
        """Negative offsets are how Tk reports a second display to the left,
        which is the case the shared geometry is least sure about."""
        self.assertEqual((-800, 100, -240, 695),
                         mac_smoke.parse_geometry("560x595-800+100"))

    def test_anything_else_is_no_answer_rather_than_a_crash(self):
        for line in ("", "not a geometry", "560x595", "x+1+1"):
            self.assertIsNone(mac_smoke.parse_geometry(line), line)


class TheScriptItselfIsSound(unittest.TestCase):
    def test_it_imports_on_windows_so_this_suite_can_run_anywhere(self):
        """Nothing at module level may touch pyobjc, tkinter or a Mac binary."""
        self.assertTrue(hasattr(mac_smoke, "main"))

    def test_it_never_sends_an_apple_event(self):
        """The Automation prompt hung the first real run for thirty seconds and
        left a dialog over every screenshot after it. `open` and CGEvents only.
        osascript is not inherently wrong, but reaching for it is how the
        prompt comes back, so it is pinned out."""
        with open(os.path.join(HERE, "..", "tools", "mac_smoke.py"),
                  encoding="utf-8") as handle:
            body = handle.read().split('"""', 2)[2]
        self.assertNotIn("osascript", body)
        self.assertNotIn("tell application", body)

    def test_every_verdict_name_is_distinct(self):
        self.assertEqual(4, len({PASS, BLOCKED, FAILED, UNKNOWN}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
