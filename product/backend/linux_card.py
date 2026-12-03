"""The review card on Linux: the answers, not the card.

The card itself is review_card.py, the same 1,450 lines Windows has shown
since July and the Mac since November. Nothing here draws any of it. What
this file does is answer the handful of questions the card asks of whatever
machine it is on, which is the whole point of that file having been moved out
of main.py: Antonio's design lives in one place and gets fixed in one place.

The four answers that are really different on Linux
---------------------------------------------------
**No colour key, so no punched ring.** The see-through ring around the badge
is cut with -transparentcolor, which is Windows only. X11 could in principle
cut it with the SHAPE extension, the way the badge is cut, but the card is a
rounded rectangle with a bite out of one corner rather than a mark on a
square, and it is not worth the complication until somebody misses it. The
card gets the plain corner Windows already shows whenever the badge ends up
flipped or clamped.

**Real buttons.** Aqua draws a tk.Button itself and throws away the colour it
is given, which is why the Mac has to paint its own. X11 Tk draws its own
buttons and keeps the colour, exactly like Windows, so the card keeps the
button Antonio approved.

**Pixels, not points.** X11 measures in pixels and so does Windows, so the
card is the size it was designed to be with no conversion. macOS needed one
because it measures in points.

**Focus is given up by being overrideredirect.** A window with no window
manager decoration is not in the manager's focus list, so it takes clicks
without taking the keyboard. That is the same thing WS_EX_NOACTIVATE buys on
Windows and a non-activating panel buys on a Mac, and it costs nothing here.

Applying
--------
The card writes back to the element it was opened on rather than to whatever
has the caret, for the reason the Mac does: by the time Apply is clicked the
user may have clicked elsewhere. AT-SPI's EditableText either accepts the
write or does not, and the caller is told which, so unlike macOS there is no
clipboard fallback to maintain.
"""

import threading

import local_model
import review_card
import suggestion_engine
import badge_art
import linux_badge
from engine.geometry import _SimpleRect
from platform_linux import accessibility, window

fonts = None

# What a Linux desktop almost always has, most preferred first. Nothing here
# is guessed: these are the families that ship with the fontconfig defaults
# on Debian, Ubuntu, Fedora and Arch. DejaVu is the one that is always there.
PLAIN_FAMILIES = ("Cantarell", "Ubuntu", "Noto Sans", "DejaVu Sans", "Liberation Sans")
SEMIBOLD_FAMILIES = (
    "Cantarell Bold",
    "Ubuntu Medium",
    "Noto Sans Medium",
    "DejaVu Sans Bold",
    "Liberation Sans Bold",
)


def scale(px):
    """A design pixel is a pixel here, as it is on Windows.

    The card's sizes are written for a 144 DPI reference screen and Windows
    scales them by its own UI_SCALE, which is 1.0 by default. X11 reports
    pixels too, so the card comes out the size it was drawn. The first number
    to revisit when Antonio sees it on a real Linux screen.
    """
    return max(1, int(round(px)))


def pick_fonts(root):
    """(plain, semibold) families that really exist on this machine.

    Asked of Tk rather than assumed, because a family that is not installed
    is substituted silently and the card then looks subtly wrong with nothing
    in the log to say why. Same reasoning as the Mac's.
    """
    try:
        import tkinter.font as tkfont

        have = set(tkfont.families(root))
    except Exception:
        return (PLAIN_FAMILIES[-2], PLAIN_FAMILIES[-2])
    plain = next((f for f in PLAIN_FAMILIES if f in have), PLAIN_FAMILIES[-2])
    semibold = next((f for f in SEMIBOLD_FAMILIES if f in have), plain)
    return (plain, semibold)


def mark_image(size):
    return badge_art.load_badge_mark_image(size)


def app_icon_image(size):
    return badge_art.load_logo_image(size)


def not_activating(win, owner=None):
    """Take clicks without taking the keyboard.

    overrideredirect keeps the window out of the window manager's hands
    entirely, which is what the badge already relies on. Called before the
    window is mapped, so there is nothing native to adjust afterwards.
    """
    try:
        win.overrideredirect(True)
    except Exception:
        pass


def on_shown(win):
    """Once it is really on screen, keep it above the text box."""
    window.keep_on_top(win)


def configure(root, log=None):
    """Give review_card the Linux answers. Once, before any card is built."""
    global fonts
    say = log or (lambda message: print(message, flush=True))
    fonts = pick_fonts(root)
    review_card.configure(
        scale=scale,
        popup_width=scale(560),
        design_width=560,
        min_text_length=20,  # main.py's MIN_TEXT_LENGTH_TO_ANALYZE
        brand_name="Comprsly",
        brand_primary="#6471db",
        ui_font=fonts[0],
        ui_font_semibold=fonts[1],
        # See the module docstring: the ring is a Windows colour key and X11
        # has none, so the card gets the plain corner instead.
        gap_punch=False,
        # X11 Tk draws its own buttons and keeps the colour it is given,
        # unlike Aqua. So the card keeps the button Antonio approved.
        flat_buttons=False,
        non_activating=not_activating,
        on_shown=on_shown,
        fit_monitor=_fit_screen,
        fit_window_and_monitor=_fit_window_and_screen,
        card_corner=_card_corner,
        host_window_rect=accessibility.window_rect_at,
        mark_image=mark_image,
        app_icon_image=app_icon_image,
        log_line=say,
        log_error=lambda context: say("  (%s failed)" % context),
    )
    review_card.apply_palette()
    say("card fonts: %s / %s" % fonts)
    return fonts


def _fit_screen(x, y, width, height):
    from engine.geometry import fit_on_one_screen

    return fit_on_one_screen(
        x, y, width, height, window.screen_work_area(x + width // 2, y + height // 2)
    )


def _fit_window_and_screen(x, y, width, height, anchor_x, anchor_y):
    from engine.geometry import fit_within_window_and_screen

    return fit_within_window_and_screen(
        x,
        y,
        width,
        height,
        window.screen_work_area(x + width // 2, y + height // 2),
        accessibility.window_rect_at(anchor_x, anchor_y),
    )


def _card_corner(bx, by, anchor_x, anchor_y):
    from engine.geometry import card_corner

    return card_corner(
        bx,
        linux_badge.BADGE_SIZE,
        review_card.POPUP_WIDTH,
        accessibility.window_rect_at(anchor_x, anchor_y)
        or window.screen_work_area(anchor_x, anchor_y),
    )


def ai_available():
    """True when the AI engine ships in this build. The model itself is a
    separate one time download, fetched the first time Compress is clicked."""
    global AI_ERROR
    try:
        import onnxruntime_genai  # noqa: F401

        return True
    except Exception as exc:
        AI_ERROR = "%s: %s" % (type(exc).__name__, exc)
        return False


AI_ERROR = None  # why the engine did not load, for --check


DOWNLOADING = (
    "Comprsly is downloading its AI model now, about 1 GB and only "
    "once. Try Compress again in a few minutes. Spelling and "
    "grammar work without it."
)


class LinuxCard:
    """The card, opened on a text box, applying back to that same text box.

    Owns the one thing the card has no way to know: which element it was
    opened on. Unlike the Mac there is no application to hand the front back
    to, because an overrideredirect window never took it.
    """

    def __init__(self, root, on_applied=None):
        self.root = root
        self.popup = review_card.SuggestionPopup(root)
        self.on_applied = on_applied
        self.element = None
        self.text = ""
        self.applied = None  # how the last Apply went, for the report
        self.ai = ai_available()
        self.where = (0, 0)

    def open_on(self, element, text_box, text, analysis=None):
        """Show the card for this text box. Returns where the card landed."""
        self.element = element
        self.text = text
        badge = linux_badge.badge_rect(text_box)
        left, top, right, bottom = text_box

        # The three providers Windows fills in from its PersistentBadge. Here
        # the badge rectangle is worked out from the text box, which is the
        # whole of the Linux badge rule.
        self.popup.anchor_provider = lambda: (
            badge.left + (badge.right - badge.left) // 2,
            badge.top + (badge.bottom - badge.top) // 2,
        )
        self.popup.badge_rect_provider = lambda: (
            badge.left,
            badge.top,
            badge.right - badge.left,
            badge.bottom - badge.top,
        )
        self.popup.box_rect_provider = lambda: _SimpleRect(left, top, right, bottom)

        self.where = (badge.left, badge.top)
        if analysis is None:
            analysis = suggestion_engine.analyze_in_its_own_language(text)
        self.popup.show_suggestions(
            badge.left, badge.top, analysis, self.ai, self.apply, len(text.strip())
        )
        return self.popup.last_position()

    def dismiss(self):
        self.popup.dismiss()

    @property
    def window(self):
        return self.popup.window

    def apply(self, checked):
        """Apply the ticked suggestions to the box the card was opened on.

        Written to the captured element rather than to whatever has the caret
        now, because the user may have clicked elsewhere while the card was
        up. With nothing ticked there is nothing to write: without the AI
        that is a dismissal, with it the button was Compress, as on Windows.
        """
        fixed = suggestion_engine.apply_suggestions(self.text, checked) if checked else self.text
        how = None
        if fixed != self.text:
            how = accessibility.write_text(self.element, fixed)
        self.applied = how
        if not self.ai or (fixed != self.text and how is None):
            # No AI, or a write that did not land: step one is the whole job.
            self.popup.dismiss()
        elif not checked:
            # Nothing to fix, so the card's button was Compress itself.
            self.compress(fixed)
        else:
            # Same as Windows: step one collapses to a receipt and step two
            # waits for an explicit Compress, never starting on its own.
            x, y = self.where
            go = lambda: self.compress(fixed)  # noqa: E731
            enough = len(fixed.strip()) >= (review_card.MIN_TEXT_LENGTH_TO_ANALYZE or 20)
            if not self.popup.collapse_step1(len(checked), go, enough):
                self.popup.show_compress_offer(x, y, go, enough)
        if self.on_applied is not None:
            self.on_applied(fixed, how)
        return how

    def compress(self, source):
        """Step two: the local model shortens the already cleaned text, shown
        side by side, and written back only on its own Apply."""
        x, y = self.where
        if not local_model.is_model_downloaded():
            if not local_model.is_downloading():
                threading.Thread(target=local_model.download_model, daemon=True).start()
            self.popup.show_error(x, y, DOWNLOADING)
            return
        if not self.popup.step2_loading():
            self.popup.show_loading(x, y)

        def worker():
            # Fenced: an exception here would strand the loading card.
            try:
                rewritten, error = local_model.rewrite_prompt_via_subprocess(source)
            except Exception:
                rewritten, error = None, "unexpected error"
            if error or not rewritten:
                self.root.after(0, lambda: self.popup.show_error(x, y, review_card.COMPRESS_FAILED))
                return
            self.root.after(
                0,
                lambda: self.popup.show_compress_result(
                    x, y, source, rewritten, lambda: self._apply_rewrite(rewritten)
                ),
            )

        # One event loop turn first, so the loading state paints before the
        # model starts.
        self.root.after(80, lambda: threading.Thread(target=worker, daemon=True).start())

    def _apply_rewrite(self, rewritten):
        how = accessibility.write_text(self.element, rewritten)
        self.applied = how
        self.popup.dismiss()
        if self.on_applied is not None:
            self.on_applied(rewritten, how)
