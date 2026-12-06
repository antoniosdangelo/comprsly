"""The review card, on macOS. The real one.

This file is deliberately small, and that is the whole claim it makes. The card
is `review_card.SuggestionPopup`, the same 1,450 lines Windows has shown since
July, and what is here is only the answers macOS gives to the questions that
file asks: which font, how big a design pixel is, where the screen ends, where
the host window is, and what to do the moment a window really exists.

Nothing here draws anything. If the card looks wrong on a Mac, it is wrong on
Windows too, which is the point of not writing a second one.

## Sizes

macOS works in points and Windows in physical pixels, so the numbers cannot be
copied across. Antonio approved the card at 560 px on a 144 DPI laptop panel,
which is 560/1.5 = 373 points of the same physical size. That is the same
conversion mac_badge.py made for the badge (58 px -> 38 pt) and it is the same
thing to adjust first when he sees it on a real Mac.

## Focus, honestly

On macOS, clicking a background application's window activates that
application. There is no flag on an ordinary NSWindow that prevents it, and Tk
gives us an ordinary NSWindow. So the card does not pretend focus is never
lost: it captures the text box the moment it opens, writes to that element
whatever has the caret by the time Apply is clicked, and hands the application
the user was typing in back to them afterwards.

That is the same shape as main.py's restore_field_focus, which exists for the
same reason on Windows and is 140 lines. Here it is two calls, because writing
to a captured element needs no focus at all.
"""

import card_steps
import mac_badge
import review_card
import suggestion_engine
from engine.geometry import _SimpleRect
from platform_mac import accessibility, input, paths, processes, window

# A design pixel, in macOS points. See the module docstring.
POINT_SCALE = 1 / 1.5

# Candidate families, best first. macOS has no Segoe UI, and Tk substitutes
# silently, so the family is chosen from what is really installed and the
# choice is printed. A fallback is a card that reads slightly flatter, not a
# card that fails.
PLAIN_FAMILIES = ("Helvetica Neue", "Helvetica", "Lucida Grande", "Arial")
SEMIBOLD_FAMILIES = (
    "Helvetica Neue Medium",
    "Helvetica Neue Bold",
    "Lucida Grande Bold",
    "Arial Bold",
)

fonts = (None, None)  # what configure() actually found, for the log


def scale(px):
    """A design pixel in macOS points, never smaller than one."""
    return max(1, int(round(px * POINT_SCALE)))


def pick_fonts(root):
    """(plain, semibold) from the families this Mac really has.

    Tk reports the families it can use, and on Aqua the styled faces are
    separate families or not at all depending on the Tk build, which is
    exactly the kind of thing to read rather than assume. Falls back to the
    plain family for semibold, which loses the weight contrast in the card's
    headings and nothing else.
    """
    try:
        from tkinter import font as tkfont

        have = set(tkfont.families(root))
    except Exception:
        return PLAIN_FAMILIES[0], PLAIN_FAMILIES[0]
    plain = next((f for f in PLAIN_FAMILIES if f in have), PLAIN_FAMILIES[0])
    semibold = next((f for f in SEMIBOLD_FAMILIES if f in have), plain)
    return plain, semibold


def mark_image(size):
    """The dark glyph in the card's header, from the bundle's own assets."""
    try:
        from PIL import Image

        img = Image.open(paths.asset_path("mark_dark.png")).convert("RGBA")
        return img.resize((size, size), Image.LANCZOS)
    except Exception:
        return None


def app_icon_image(size):
    """The app icon. Windows sets it on the card for the taskbar's sake; an
    accessory app on macOS has no Dock tile, so this is only ever a no-op
    safety net for whatever Tk does with iconphoto."""
    try:
        from PIL import Image

        img = Image.open(paths.asset_path("icon.png")).convert("RGBA")
        return img.resize((size, size), Image.LANCZOS)
    except Exception:
        return None


def configure(root, log=None):
    """Give review_card the macOS answers. Once, before any card is built."""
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
        # No colour key on macOS. Measured dead twice; see MACOS_UI.md. The
        # card gets the plain corner that Windows already shows whenever the
        # badge ends up flipped or clamped.
        gap_punch=False,
        # Aqua draws a tk.Button itself and throws away the background it is
        # given, while honouring the foreground: measured on the runner
        # 2026-11-28, Apply arrived as a grey system button with white text on
        # it. The card draws its own buttons here instead.
        flat_buttons=True,
        # Nothing can be done to the native window before it maps, so the
        # work is in window_shown below instead.
        non_activating=lambda win, owner=None: None,
        on_shown=window.float_card,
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
        mac_badge.BADGE_SIZE,
        review_card.POPUP_WIDTH,
        accessibility.window_rect_at(anchor_x, anchor_y)
        or window.screen_work_area(anchor_x, anchor_y),
    )


class MacCard(card_steps.TwoSteps):
    """The card, opened on a text box, applying back to that same text box.

    Owns the two things the card itself has no way to know on macOS: which
    element it was opened on, and which application the user was typing in.
    """

    def __init__(self, root, on_applied=None):
        self.root = root
        self.popup = review_card.SuggestionPopup(root)
        self.on_applied = on_applied
        self.element = None
        self.owner_pid = None
        self.text = ""
        self.applied = None  # how the last Apply went, for the report
        self.ai = card_steps.ai_available()
        self.where = (0, 0)

    # ------------------------------------------------------------------ open

    def open_on(self, element, text_box, text, analysis=None):
        """Show the card for this text box. Returns where the card landed."""
        self.element = element
        self.text = text
        front = accessibility.frontmost()
        self.owner_pid = front[0] if front else None
        pid, bundle, name = front or (None, "", "")
        in_ai_terminal = bundle in processes.TERMINAL_HOST_BUNDLES and bool(
            processes.ai_cli_under(pid)
        )
        self.ai = card_steps.ai_available() and card_steps.compress_here(
            name, accessibility.window_title(element), in_ai_terminal
        )
        badge = mac_badge.badge_rect(text_box)
        left, top, right, bottom = text_box

        # The three providers Windows fills in from PersistentBadge. Here the
        # badge's rectangle is computed from the text box, which is the whole
        # of the macOS badge rule.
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

    # ----------------------------------------------------------------- apply
    # The steps themselves are card_steps.TwoSteps. Writes go to the captured
    # element rather than to whatever has the caret, because clicking the
    # card activated us. See the module docstring.

    def write(self, text):
        # The user's app goes back to the front first: if it refuses the
        # direct write, the fallback is a paste, and a paste lands in whatever
        # app is active, which after a click on the card is Comprsly.
        import time

        if window.activate_app(self.owner_pid):
            time.sleep(0.15)
        self._handed_back = True
        return input.write_into(self.element, text)

    def hand_back(self):
        # Give the user back the application they were typing in, unless the
        # write just did.
        if not getattr(self, "_handed_back", False):
            window.activate_app(self.owner_pid)
        self._handed_back = False
