"""The review card: the panel that lists what would change, and applies it.

Lifted out of main.py on 2026-11-28 for the same reason badge_art.py was, and
in the same shape: main.py imports ctypes.wintypes and binds kernel32 at module
level, so it cannot be imported on a Mac at all, and anything a Mac needs has
to live somewhere a Mac can reach.

The class below is main.py's SuggestionPopup, moved rather than rewritten. Its
1,450 lines read like a Windows thing because of where they lived, but they are
Tk: four touch points in the whole class name something only Windows has, and
each one is now a value handed in by configure() rather than imported from
above. The body is otherwise what shipped, which is the point. A second card
written for macOS would be a second thing to keep in step with Antonio's
design, and the badge already taught what a stand in is worth: a screenshot of
one tells you nothing about the real thing.

The five touch points, and what each platform answers with:

    make_window_non_activating   a window that takes clicks but never focus.
                                 Win32 WS_EX_NOACTIVATE; on macOS an accessory
                                 app plus a floated window.
    window_shown                 called the moment the window maps. Windows
                                 needs nothing there; macOS cannot touch its
                                 NSWindow any earlier.
    GAP_PUNCH                    the see-through ring around the docked badge.
                                 Windows punches it with a colour key; macOS
                                 has none (measured dead twice, see
                                 product/frontend/MACOS_UI.md) and gets the
                                 plain corner that the flipped and clamped
                                 cases on Windows already show.
    UI_FONT, UI_FONT_SEMIBOLD    Segoe UI exists on one of the two.
    FLAT_BUTTONS                 whether a tk.Button keeps the colours it is
                                 given. Windows: yes. macOS draws the button
                                 natively and throws the fill away, which put
                                 white text on a white button, so the card
                                 draws its own there (_FlatButton).

Everything else arrives through configure() because it is something the
platform owns: the scale, the card's live width, where the host window is, and
how to load an asset. Nothing here imports a platform module, and nothing here
decides anything about a platform.
"""

import tkinter as tk
from tkinter import font as tkfont

from suggestion_engine import estimate_tokens

try:
    from PIL import ImageTk
except Exception:  # pragma: no cover - a build without Pillow
    ImageTk = None


# --- what only the platform knows -------------------------------------------
# Every name here is a module global the card reads at render time, which is
# exactly how it read them when it lived in main.py. configure() fills them in.
# test_review_card.py walks the class for the names it reads and fails if one
# is still None after a configure(), so this list cannot quietly fall behind
# the card.

S = None  # a design pixel -> a pixel on this screen
POPUP_WIDTH = None  # the live card width, re-set per open
DESIGN_POPUP_WIDTH = None
MIN_TEXT_LENGTH_TO_ANALYZE = None
BRAND_NAME = None
BRAND_PRIMARY = None
UI_FONT = None
UI_FONT_SEMIBOLD = None
GAP_PUNCH = None
FLAT_BUTTONS = None
make_window_non_activating = None
window_shown = None
fit_on_one_monitor = None
fit_within_window_and_monitor = None
_card_corner = None
_host_window_rect = None
_load_mark_dark_image = None
_load_app_icon_image = None
log = None
log_exception = None


def configure(
    scale,
    popup_width,
    design_width,
    min_text_length,
    brand_name,
    brand_primary,
    ui_font,
    ui_font_semibold,
    gap_punch,
    flat_buttons,
    non_activating,
    on_shown,
    fit_monitor,
    fit_window_and_monitor,
    card_corner,
    host_window_rect,
    mark_image,
    app_icon_image,
    log_line,
    log_error,
):
    """Called once by the platform layer, before any card is built."""
    global S, POPUP_WIDTH, DESIGN_POPUP_WIDTH, MIN_TEXT_LENGTH_TO_ANALYZE
    global BRAND_NAME, BRAND_PRIMARY, UI_FONT, UI_FONT_SEMIBOLD, GAP_PUNCH
    global FLAT_BUTTONS
    global make_window_non_activating, window_shown
    global fit_on_one_monitor, fit_within_window_and_monitor, _card_corner
    global _host_window_rect, _load_mark_dark_image, _load_app_icon_image
    global log, log_exception
    S = scale
    POPUP_WIDTH = popup_width
    DESIGN_POPUP_WIDTH = design_width
    MIN_TEXT_LENGTH_TO_ANALYZE = min_text_length
    BRAND_NAME = brand_name
    BRAND_PRIMARY = brand_primary
    UI_FONT = ui_font
    UI_FONT_SEMIBOLD = ui_font_semibold
    GAP_PUNCH = gap_punch
    FLAT_BUTTONS = flat_buttons
    make_window_non_activating = non_activating
    window_shown = on_shown
    fit_on_one_monitor = fit_monitor
    fit_within_window_and_monitor = fit_window_and_monitor
    _card_corner = card_corner
    _host_window_rect = host_window_rect
    _load_mark_dark_image = mark_image
    _load_app_icon_image = app_icon_image
    log = log_line
    log_exception = log_error


def set_width(width):
    """The card width changes per open; see main.py's clamp_popup_width_to_host.

    It stays a module global rather than becoming an argument because the card
    reads it in eighteen places, and threading it through all eighteen would be
    a bigger change than the one line in each of the two functions that
    actually move it.
    """
    global POPUP_WIDTH
    POPUP_WIDTH = width


# --- the card's own colours and names ---------------------------------------
# main.py globals too, until now. They are here because only the card reads
# them, and main.py imports the few it still shows elsewhere back from here.

POPUP_BG = "#232228"
POPUP_BORDER = "#33323c"
POPUP_CARD_BG = "#1d1c23"
POPUP_TEXT = "#ecebf0"
POPUP_SUBTEXT = "#9c99a8"
POPUP_MUTED_BTN = "#2c2b34"
ACCENT_VIOLET = "#1b1a21"
ACCENT_GREEN = "#6e6b7b"


# Step two's title, defined once. See the note above _render_step2_offer:
# a longer title overruns the header row wherever a button sits beside it,
# and Tk draws the overrun UNDER the button rather than clipping it. Having
# this as a literal in four render paths meant fixing it three times.
STEP2_TITLE = "Make it concise"


# --- Theme-adaptive card palette (2026-07-22) --------------------------------
# The native card follows the same theme setting as the web UI (System / Light
# / Dark). Two Deep Iris palettes; _apply_card_palette() reassigns the
# POPUP_*/ACCENT_* globals the card reads at render time, called right before a
# card opens (see open_suggestions). White button text is readable on both
# accents, so no per-theme button-text handling is needed.
CARD_DARK = {
    "POPUP_BG": "#232228",
    "POPUP_BORDER": "#33323c",
    "POPUP_CARD_BG": "#1d1c23",
    "POPUP_TEXT": "#ecebf0",
    "POPUP_SUBTEXT": "#9c99a8",
    "POPUP_MUTED_BTN": "#2c2b34",
    "ACCENT_VIOLET": "#7b61e8",
    "ACCENT_GREEN": "#4fb980",
}
CARD_LIGHT = {
    "POPUP_BG": "#ffffff",
    "POPUP_BORDER": "#eceaf2",
    "POPUP_CARD_BG": "#fbfafd",
    "POPUP_TEXT": "#1b1a21",
    "POPUP_SUBTEXT": "#6e6b7b",
    "POPUP_MUTED_BTN": "#f0eff4",
    # 2026-07-26: monochrome pass, was violet/green ("purple's too gamified", Antonio) -- now black/gray
    "ACCENT_VIOLET": "#1b1a21",
    "ACCENT_GREEN": "#6e6b7b",
}


def _blend(fg, bg, t):
    """Mix hex colour fg into bg by fraction t (0..1). Used for subtle tints
    like the numbered step circles, so they read as a soft accent wash rather
    than a hard block, matching the web mockup."""
    try:
        fg = fg.lstrip("#")
        bg = bg.lstrip("#")
        fr, fgc, fb = int(fg[0:2], 16), int(fg[2:4], 16), int(fg[4:6], 16)
        br, bgc, bb = int(bg[0:2], 16), int(bg[2:4], 16), int(bg[4:6], 16)
        r = round(fr * t + br * (1 - t))
        g = round(fgc * t + bgc * (1 - t))
        b = round(fb * t + bb * (1 - t))
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return bg


def _draw_header_settings_icon(canvas, d, color):
    """The card header's settings icon: three horizontal sliders, each with
    its own knob at a different position (2026-07-26, Antonio, direct: "this
    is what the settings button should look like, rather than the make-shift
    gear"). Drawn on a live Tk Canvas, not a baked PIL image, so it can
    recolour on hover the same way the gear it replaces did."""
    canvas.delete("all")
    margin = d * 0.16
    x0, x1 = margin, d - margin
    track_w = max(1, round(d * 0.06))
    # Real bug caught by screenshotting the actual rendered header icon, not
    # just the isolated PIL preview (Antonio: "the image isn't correct"): at
    # this canvas's real size (~20px), a 0.115*d knob radius and 0.22*d row
    # spacing put adjacent rows' knobs closer together than their own
    # diameter, so they merged into one blob instead of three sliders. Row
    # spacing must clear the knob's full diameter with margin to spare, and
    # both need a hard pixel floor since fractions of ~20px round away to
    # nothing reliable.
    knob_r = max(1.6, d * 0.09)
    rows_y = [d * 0.20, d * 0.50, d * 0.80]
    # Knob position per row as a fraction along the track -- three different
    # spots so it reads as "sliders set to different levels", not one glyph
    # repeated three times.
    fracs = [0.64, 0.30, 0.50]
    rows = list(zip(rows_y, fracs))
    for y, frac in rows:
        canvas.create_line(x0, y, x1, y, fill=color, width=track_w, capstyle="round")
        kx = x0 + (x1 - x0) * frac
        canvas.create_oval(kx - knob_r, y - knob_r, kx + knob_r, y + knob_r, fill=color, outline="")


def apply_palette():
    """Point the card's colour globals at the light Deep Iris palette.

    Light-only (real ask 2026-07-25, Antonio, direct: "get rid of the
    system and dark, only keep light... I only want it to be the white
    display"). Used to resolve a "theme" setting (System→OS, or a forced
    light/dark) and pick between CARD_LIGHT/CARD_DARK -- now always
    light, on purpose, not just defaulted there. CARD_DARK stays defined
    (unused) rather than deleted, in case dark is ever revisited."""
    global POPUP_BG, POPUP_BORDER, POPUP_CARD_BG, POPUP_TEXT, POPUP_SUBTEXT
    global POPUP_MUTED_BTN, ACCENT_VIOLET, ACCENT_GREEN
    p = CARD_LIGHT
    POPUP_BG = p["POPUP_BG"]
    POPUP_BORDER = p["POPUP_BORDER"]
    POPUP_CARD_BG = p["POPUP_CARD_BG"]
    POPUP_TEXT = p["POPUP_TEXT"]
    POPUP_SUBTEXT = p["POPUP_SUBTEXT"]
    POPUP_MUTED_BTN = p["POPUP_MUTED_BTN"]
    ACCENT_VIOLET = p["ACCENT_VIOLET"]
    ACCENT_GREEN = p["ACCENT_GREEN"]


# Each suggestion kind gets a friendly category name and an accent color,
# the small colored strip + label on each card, same idea as Grammarly's
# colored underline categories. Correctness (spelling/grammar) uses a red
# accent like Grammarly's own correctness cards; conciseness rules (filler,
# verbose, redundant) use the brand purple, since that's the token-saving
# core of the product.
# Shown when step two fails for any reason; step one's fixes are already in.
COMPRESS_FAILED = (
    "Couldn't shorten this one. Your fixed text is still in the box. Try again in a minute."
)
CORRECTNESS_ACCENT = "#6e6b7b"  # 2026-07-26: monochrome pass -- category color-coding removed
SUGGESTION_CATEGORY = {
    "spelling": ("Spelling", CORRECTNESS_ACCENT),
    "grammar": ("Grammar", CORRECTNESS_ACCENT),
    "filler": ("Wordiness", CORRECTNESS_ACCENT),
    "verbose": ("Wordiness", CORRECTNESS_ACCENT),
    "redundant": ("Redundancy", CORRECTNESS_ACCENT),
}


class _FlatButton(tk.Label):
    """A button that keeps the colours it was given.

    Measured on the macOS runner 2026-11-28: the Apply button came out as a
    plain grey system button with white text on it, which is to say an
    invisible label on the one control that changes the user's text. Aqua
    draws a tk.Button itself and ignores -background, so the violet never
    arrived, while -foreground was honoured. A Label is drawn by Tk on every
    platform, so it keeps the fill.

    Only the options the card's three button builders actually pass are
    supported, and only the calls it actually makes: config(command=...) from
    _busy_button, and config(state=, text=) when Apply goes busy. invoke()
    is here because the card's own tooling clicks the button that way.

    Windows keeps the real tk.Button: that is what Antonio approved, and
    test_review_card.py pins the widget class per platform so this cannot
    silently become the look on both.
    """

    def __init__(
        self, parent, command=None, activebackground=None, activeforeground=None, **options
    ):
        tk.Label.__init__(self, parent, **options)
        self._command = command
        self._rest = (options.get("bg"), options.get("fg"))
        self._active = (activebackground or self._rest[0], activeforeground or self._rest[1])
        self._live = True
        self.bind("<Button-1>", self._clicked)
        self.bind("<Enter>", lambda _e: self._paint(self._active))
        self.bind("<Leave>", lambda _e: self._paint(self._rest))

    def _paint(self, pair):
        if self._live and pair[0] and pair[1]:
            tk.Label.configure(self, bg=pair[0], fg=pair[1])

    def _clicked(self, _event=None):
        if self._live and self._command:
            self._command()

    def invoke(self):
        self._clicked()

    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        if "command" in options:
            self._command = options.pop("command")
        if options.get("state") == "disabled":
            # A disabled Label still looks like the live one, and this is the
            # repaint that tells the user Apply was heard. Same colours the
            # card uses for a muted control.
            self._live = False
            options["bg"] = POPUP_MUTED_BTN
            options["fg"] = POPUP_SUBTEXT
        return tk.Label.configure(self, **options)

    config = configure


def button_class():
    """tk.Button, or the card's own when the system eats the colours."""
    return _FlatButton if FLAT_BUTTONS else tk.Button


class SuggestionPopup:
    """Real product pivot 2026-07-20: rules-first, AI-second, reviving the
    itemized Grammarly-style review card (each suggestion independently
    acceptable) that predates the earlier full-AI-rewrite pivot, now backed
    by the rewritten span-based suggestion_engine.py plus content
    protection. One Apply button commits whatever's checked and, only when
    the rules genuinely couldn't confidently handle the text, chains the
    local LLM on top as a fallback, not the default path."""

    def __init__(self, root):
        self.root = root
        self.window = None
        self._suggestion_vars = []  # [(BooleanVar, suggestion_dict), ...] for shown items
        self._extra_suggestions = []  # accepted-by-default overflow beyond MAX_SHOWN_SUGGESTIONS
        self._photos = []  # keep PhotoImage refs alive per-window (Tk GC's them otherwise)
        self._body = None  # inner content frame, everything below the header goes here
        # The two step containers, so a step can be collapsed or swapped in
        # place instead of the whole card being torn down and rebuilt.
        self._step1_frame = None
        self._step2_frame = None
        # Set in main() to PersistentBadge.current_popup_anchor. Every card
        # asks this for its position at display time so it always opens
        # attached to where the badge actually is, even after a drag.
        self.anchor_provider = None
        # Set in main() to PersistentBadge.current_badge_rect, so the card
        # can avoid landing on top of the badge.
        self.badge_rect_provider = None
        # Set in main() to PersistentBadge.current_box_rect. Used ONLY for
        # the window-aware clamp's anchor point (see _finalize) -- the
        # badge's own rect can't serve that role, WindowFromPoint at the
        # badge's own center just finds the badge's own topmost window.
        self.box_rect_provider = None
        self._pos = (0, 0)
        # Which edge of the card stays put as it grows (real ask 2026-07-22).
        # "top": card is below the badge, so it grows DOWNWARD (top edge fixed
        # next to the badge). "bottom": card is above the badge (badge low on
        # screen), so it grows UPWARD (bottom edge fixed next to the badge).
        # Growing away from the badge means a large AI output expands the card
        # in place instead of the whole card jumping up and leaving dead space.
        self._anchor_edge = "top"
        # Set in main() to open_settings, so the card's own gear button
        # (2026-07-24: moved here from the badge at Antonio's direction — "the
        # gear should be in the popup UI, not on the badge") reaches the same
        # Settings path the tray menu does.
        self.on_settings_click = None
        # Recycled-window pool (2026-07-25, real ask: card felt ~0.5s slow to
        # pop up on every click). Measured with cProfile: rebuilding the
        # Toplevel + ~15 header widgets (incl. reloading and re-resizing the
        # logo PNG from disk) from absolute zero on EVERY open, then a full
        # Tk render pass, cost ~400-440ms steady-state, not just a one-time
        # cold start. The header is BYTE-IDENTICAL every time the palette
        # hasn't changed, so tearing it down and rebuilding it per click was
        # pure waste. dismiss() now hides+keeps the window here instead of
        # destroying it; _new_window reuses it when the palette still
        # matches. `self.window` itself still goes back to None on every
        # dismiss exactly as before -- every "is the card open" check
        # elsewhere in this file (~13 of them) reads that, unchanged, so this
        # is purely an internal reuse detail, invisible from outside the class.
        self._pool = None
        self._pool_theme_sig = None
        self._built_theme_sig = None
        # Real ask 2026-07-26: a card shrunk for a small host window looked
        # like the SAME card reflowed narrower (text unchanged -> more
        # wrapping -> taller, not smaller) rather than a true miniature of
        # the original. text_scale drives _fs() below so text shrinks along
        # with the width. Recomputed in _new_window every open from the
        # CURRENT POPUP_WIDTH (itself set per-tick by
        # clamp_popup_width_to_host), so it always reflects the host window
        # this exact open is for.
        self.text_scale = 1.0

    def _fs(self, pt):
        """Scaled point size for card text -- see text_scale's comment in
        __init__. Only ever shrinks (never inflates past the approved
        design size), and floors at 0.65x so small-window text stays
        legible rather than shrinking to nothing."""
        return max(1, round(pt * self.text_scale))

    def _current_theme_sig(self):
        """(theme setting, resolved dark/light, text-scale bucket). Light-
        only now (real ask 2026-07-25, see _apply_card_palette) -- theme is
        a constant. The scale bucket was added 2026-07-26 alongside
        text_scale above: pooling (self._pool_theme_sig == theme_sig in
        _new_window) must fall through to a real rebuild whenever the
        scale actually changes, since font size is baked into each Label/
        Button at construction and a reused pooled window can't pick up a
        new scale on its own. Bucketed to the nearest 0.05 so ordinary
        window-resize jitter doesn't force a rebuild on every single tick,
        only a real size-class change does."""
        return ("light", False, round(self.text_scale, 2))

    def dismiss(self):
        if self.window is not None:
            win = self.window
            self.window = None
            pooled = False
            try:
                if self._pool is not None and self._pool is not win:
                    try:
                        self._pool.destroy()
                    except Exception:
                        pass
                win.withdraw()
                self._pool = win
                self._pool_theme_sig = self._built_theme_sig
                pooled = True
            except Exception:
                pass
            if not pooled:
                try:
                    win.destroy()
                except Exception:
                    pass
                self._pool = None
                # Only the pooled window's header keeps its logo PhotoImage
                # reference alive on purpose (Tk GC's an image with no live
                # Python ref) -- if we're NOT pooling, nothing needs it kept.
                self._photos = []
                self._body = None
        self._suggestion_vars = []
        self._extra_suggestions = []
        self._step1_frame = None
        self._step2_frame = None

    def _trigger_settings(self):
        """Slide the CARD down a bit as a transition cue, then open Settings
        and dismiss the card (real ask: the gear now lives in the card, not
        the badge, but the same 'slides down, then Settings shows up' feel
        applies to whichever UI the gear is actually on)."""
        win = self.window
        if win is None:
            if self.on_settings_click is not None:
                self.on_settings_click()
            return
        try:
            x0, y0 = win.winfo_x(), win.winfo_y()
        except Exception:
            self.dismiss()
            if self.on_settings_click is not None:
                self.on_settings_click()
            return
        drop = int(S(48))
        steps = 7

        def _step(i=0):
            try:
                frac = 1 - (1 - (i + 1) / steps) ** 2  # ease-out: a soft drop
                win.geometry(f"+{x0}+{y0 + int(drop * frac)}")
            except Exception:
                pass
            if i + 1 < steps:
                win.after(14, lambda: _step(i + 1))
            else:
                self.dismiss()
                if self.on_settings_click is not None:
                    self.on_settings_click()

        _step()

    def _badge_rect(self):
        if self.badge_rect_provider is None:
            return None
        try:
            return self.badge_rect_provider()
        except Exception:
            return None

    def last_position(self):
        """Where the card last opened, so a late error can reuse the same
        spot instead of the caller having to thread coordinates through."""
        return self._pos if self._pos is not None else (100, 140)

    def _new_window(self, x, y):
        """Creates (or reuses, see __init__'s pooling note) the card shell
        (border + logo header) shared by every popup state, and returns the
        inner body frame to pack content into. The header keeps the brand
        present in every state, same as Grammarly's own card always showing
        its mark."""
        design_width = S(DESIGN_POPUP_WIDTH)
        self.text_scale = max(0.65, min(1.0, POPUP_WIDTH / design_width)) if design_width else 1.0
        self.dismiss()
        # Prefer the badge's live position over whatever coordinates the
        # caller captured earlier, those go stale the moment the badge is
        # dragged (see PersistentBadge.current_popup_anchor).
        if self.anchor_provider is not None:
            try:
                live = self.anchor_provider()
                if live is not None:
                    x, y = live
            except Exception:
                pass
        self._pos = (x, y)

        theme_sig = self._current_theme_sig()
        if self._pool is not None and self._pool_theme_sig == theme_sig:
            # Fast path (the common case): the header this window was built
            # with is still correct for the current theme, so reuse the
            # whole Toplevel instead of rebuilding ~15 widgets from scratch.
            # Only the body needs clearing -- _new_window always used to
            # hand back an empty body frame, callers that don't go through
            # _render_review_body (show_loading/show_error) rely on that.
            win = self._pool
            self._pool = None
            self.window = win
            # Destroying the OLD body frame itself (one call, native Tcl
            # recursion over its descendants) then building a fresh empty one
            # is measurably faster than looping over winfo_children() and
            # calling .destroy() on each individually (every one of those is
            # its own Python-level Tkinter call, not just the one C-level
            # recursive teardown a single parent .destroy() gets for free).
            self._body.destroy()
            body = tk.Frame(self._card, bg=POPUP_BG)
            body.pack(fill="both", expand=True)
            self._body = body
            return win
        if self._pool is not None:
            # Stale pool with a mismatched theme signature -- can no longer
            # actually happen now that _current_theme_sig() is a constant
            # (see its docstring), kept as a real guard rather than assumed
            # unreachable. Drop it and build fresh below, same as the
            # pre-pooling behaviour.
            try:
                self._pool.destroy()
            except Exception:
                pass
            self._pool = None
            self._photos = []

        win = tk.Toplevel(self.root)
        # REVERTED 2026-07-26: same regression as the badge window's
        # identical change (see its comment) -- .transient(self.root)
        # against the hidden, withdrawn main root stopped this window from
        # showing at all. FIXED 2026-07-27 the same way as the badge window
        # too -- see the owner=self.root argument below and
        # make_window_non_activating's docstring.
        # Built hidden, then shown in _finalize. make_window_non_activating
        # has to realize the window to work at all (see its docstring), and
        # doing that while visible would flash an empty card at the wrong
        # position first.
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=POPUP_BORDER)  # acts as a 1px border via padding below
        make_window_non_activating(win, owner=self.root)
        # Same belt-and-suspenders fix as the badge window (2026-07-26): if a
        # taskbar entry appears despite WS_EX_TOOLWINDOW, it must never show
        # the default Tk/Tcl feather icon instead of the real logo.
        taskbar_icon = _load_app_icon_image(32)
        # ImageTk is optional and this file says so at the top, where the
        # import is wrapped. These two call sites forgot, and it never
        # showed on Windows or a Mac because Pillow's Tk bridge is always
        # there. On Debian it is a separate package, python3-pil.imagetk,
        # and without it the card died on the first open with "NoneType has
        # no attribute PhotoImage". An icon is worth less than a card.
        if taskbar_icon is not None and ImageTk is not None:
            self._taskbar_icon_photo = ImageTk.PhotoImage(taskbar_icon)
            try:
                win.iconphoto(True, self._taskbar_icon_photo)
            except Exception:
                pass
        # Same tooltip-text fix as the badge window (2026-07-26): a
        # Toplevel's title defaults to the literal "tk" until set, and the
        # taskbar/Alt-Tab tooltip reads that regardless of overrideredirect
        # hiding the title bar itself.
        try:
            win.title(BRAND_NAME)
        except Exception:
            pass

        # Inner white card, inset 1px so POPUP_BORDER shows as a hairline frame.
        card = tk.Frame(win, bg=POPUP_BG)
        card.pack(fill="both", expand=True, padx=S(1), pady=S(1))

        # Brand header: new teardrop logo + wordmark on the left, close on
        # the right, matching Antonio's 2026-07-21 mockup.
        header = tk.Frame(card, bg=POPUP_BG)
        header.pack(fill="x", padx=S(18), pady=(S(14), S(12)))
        # REVERTED 2026-07-26: the plain-text "C/" tried here looked
        # "extremely wrong compared to the settings" once actually seen
        # live. The filled-circle badge mark tried right after THAT still
        # wasn't actually right either -- Settings' own header doesn't use
        # that circular mark at all, it uses mark_dark.png, the bare glyph
        # with no shape behind it (see _load_mark_dark_image). Using that
        # same asset here is what actually makes the two surfaces match,
        # not just superficially resemble each other.
        # "Comprsly" wordmark REMOVED (real ask 2026-07-26, Antonio, direct:
        # "remove the word... increase the size of the icon instead") --
        # the mark carries the header alone now, bigger than it was
        # (26 -> 36) to fill the space the wordmark left.
        logo = _load_mark_dark_image(36)
        if logo is not None and ImageTk is not None:
            photo = ImageTk.PhotoImage(logo)
            self._photos.append(photo)
            tk.Label(header, image=photo, bg=POPUP_BG).pack(side="left")
        close = tk.Label(
            header,
            text="✕",
            font=(UI_FONT, self._fs(11)),
            fg=POPUP_SUBTEXT,
            bg=POPUP_BG,
            cursor="hand2",
        )
        close.pack(side="right")
        close.bind("<Button-1>", lambda e: self.dismiss())
        # Settings gear (2026-07-24, moved here from the badge per Antonio: "I
        # don't want the settings gear on the actual badge, I wanted it in the
        # UI that pops up"). Sits beside the close X, top-right of the card.
        gear_d = S(20)
        gear = tk.Canvas(
            header,
            width=gear_d,
            height=gear_d,
            bg=POPUP_BG,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        gear.pack(side="right", padx=(0, S(10)))
        _draw_header_settings_icon(gear, gear_d, POPUP_SUBTEXT)

        def _gear_enter(_e):
            _draw_header_settings_icon(gear, gear_d, ACCENT_VIOLET)

        def _gear_leave(_e):
            _draw_header_settings_icon(gear, gear_d, POPUP_SUBTEXT)

        gear.bind("<Enter>", _gear_enter)
        gear.bind("<Leave>", _gear_leave)
        gear.bind("<Button-1>", lambda e: self._trigger_settings())
        # Quick theme toggle removed (real ask 2026-07-25, Antonio, direct:
        # "get rid of the system and dark, only keep light" -- see
        # _apply_card_palette). Used to be a System->Light->Dark->System
        # cycling icon right here; nothing left to cycle to now.
        # Header "On your device" pill REMOVED (real ask 2026-07-26, Antonio,
        # direct: "Remove this from the badge pop-up UI"). The fuller privacy
        # line in _footer_bar ("100% on your device — nothing you type leaves
        # it") stays -- that's the one disclosure kept, not this shorthand
        # duplicate.
        tk.Frame(card, bg=POPUP_BORDER, height=S(1)).pack(fill="x")

        body = tk.Frame(card, bg=POPUP_BG)
        body.pack(fill="both", expand=True)

        self.window = win
        self._card = card  # body's parent, kept so a reuse can recreate just the body (see above)
        self._body = body
        self._built_theme_sig = theme_sig
        return win

    # Colour key for the see-through gap punched around the docked badge.
    # Magenta never appears in the card's content, so ONLY these pixels go
    # transparent (a hole through to the app behind).
    _GAP_KEY = "#ff00fe"

    def _finalize(self, win, x, y):
        """Fixes the card to a consistent width (height auto), so it reads as
        a real designed card instead of shrink-wrapping raggedly to content.

        Badge connection (2026-07-23, Antonio's mockup): the card's bottom
        CORNER (right by default, see _card_corner) sits at the badge's
        CENTRE, so the real 3D badge (its own window, lifted on top)
        protrudes past the corner, and we punch a see-through gap RING into
        the card around it (see _punch_gap) so it reads as a distinct
        circle docked to the card, not embedded in it.

        Corner side is chosen per-open, not hardcoded (real ask 2026-07-25:
        the badge itself moved inside the box to its own right edge, see
        PersistentBadge._position_for, so a box near the screen's left side
        no longer has room to grow a card further left at all -- see
        _card_corner)."""
        win.update_idletasks()
        height = win.winfo_reqheight()
        badge = self._badge_rect()
        self._gap_bw = None
        self._gap_corner = "right"
        if badge is not None:
            bx, by, bw, bh = badge
            # Window-aware (2026-07-25, real bug on stream: a snapped
            # half-and-half layout let the card spill straight into the
            # OTHER app's window, since the monitor alone still had "room").
            # MUST anchor on the real app box's centre, not the badge's own
            # centre: the badge is itself a topmost floating window sitting
            # at exactly that point, so WindowFromPoint(badge centre) just
            # finds the badge's own tiny window and clamps the card into it
            # (found 2026-07-25 night, re-verifying this same fix on install
            # -- the card no longer hugged the badge with the right gap/
            # corner, it landed wherever the badge itself last happened to
            # be). Fall back to the badge centre only if no box rect is on
            # hand (e.g. the badge-rect-only warm-card path).
            box = self.box_rect_provider() if self.box_rect_provider else None
            if box is not None:
                anchor_x = (box.left + box.right) / 2
                anchor_y = (box.top + box.bottom) / 2
            else:
                anchor_x, anchor_y = bx + bw / 2, by + bh / 2
            corner = _card_corner(bx, by, anchor_x, anchor_y)
            self._gap_corner = corner
            # Card corner at the badge centre -> badge half-overlaps (top)
            # / half-protrudes (bottom) on whichever side `corner` picked.
            if corner == "right":
                px = bx + bw // 2 - POPUP_WIDTH
            else:
                px = bx + bw // 2
            host = _host_window_rect(anchor_x, anchor_y)
            # Real bug confirmed live 2026-07-30 (Antonio, screenshots +
            # direct: "the placement when it's [a taller card, e.g. 3
            # fixes] is bad and not corrected to the correct area"): this
            # always opened ABOVE the badge (card's bottom edge at the
            # badge's centre). A short card (1-2 fixes) fits above almost
            # any badge position, so this looked fine -- but a taller card
            # (more fixes, or Step 2 also showing) on a badge sitting
            # mid-screen routinely doesn't fit above at all, went negative,
            # and got clamped straight to the HOST WINDOW'S TOP -- stranding
            # the card far from the badge instead of anywhere near it.
            # Flip below the badge instead (top edge at the badge centre)
            # whenever there's genuinely more room below than above --
            # still not a perfect docked connection (the gap-punch notch is
            # bottom-only, see _punch_gap, so this still reads as
            # disconnected up close, same as any other clamped open below),
            # but "right below the badge" reads as connected at a glance;
            # "at the top of the screen" does not.
            flipped = False
            if host is not None:
                space_above = by - host[1]
                space_below = host[3] - (by + bh)
                if height > space_above and space_below > space_above:
                    flipped = True
            py = (by + bh // 2) if flipped else (by + bh // 2 - height)
            pre_clamp = (px, py)
            px, py = fit_within_window_and_monitor(px, py, POPUP_WIDTH, height, anchor_x, anchor_y)
            # Diagnostic only (real ask 2026-07-25: card landing somewhere
            # disconnected from the badge/box on a second, larger monitor --
            # "I like where the badge is... but I do not like how it pops up
            # in that area"). Every real open, not rate-limited (unlike the
            # 0.7s poll-loop diagnostic above) -- opening the card is a rare
            # enough event that this can't spam the log the way a per-tick
            # line would.
            clamped = (px, py) != pre_clamp
            log(
                f"card _finalize: badge=({bx},{by},{bw},{bh}) "
                f"box_rect={(box.left, box.top, box.right, box.bottom) if box is not None else None} "
                f"anchor=({anchor_x:.0f},{anchor_y:.0f}) corner={corner} flipped={flipped} "
                f"pre_clamp={pre_clamp} host_window={host} "
                f"final=({px:.0f},{py:.0f}) clamped={clamped}"
            )
            self._anchor_edge = "top" if flipped else "bottom"
            # Skip the badge-docking notch entirely when flipped (wrong
            # corner for it, see _punch_gap -- always punches at the
            # BOTTOM) or when the clamp above still had to move the card
            # away from its badge-anchored position (real ask 2026-07-25:
            # an over-constrained screen -- box too close to BOTH edges for
            # the 560px card to fit either way -- would otherwise punch a
            # circular hole in a card corner the badge no longer actually
            # sits behind, showing raw background through it instead of the
            # badge). _card_corner's own room check (now fixed to match
            # this exact math, see its docstring) means the clamped case
            # should be rare, not the common case -- a plain corner in
            # either case reads as "no special treatment here," not broken.
            self._gap_bw = None if (flipped or clamped or not GAP_PUNCH) else bw
        else:
            # No badge (rare): fall back to the anchored position, grow down.
            px, py = fit_on_one_monitor(self._pos[0], self._pos[1], POPUP_WIDTH, height)
            self._anchor_edge = "top"
        self._pos = (px, py)
        win.geometry(f"{POPUP_WIDTH}x{height}+{int(px)}+{int(py)}")
        if self._gap_bw is not None:
            self._punch_gap(win, POPUP_WIDTH, height, self._gap_bw, self._gap_corner)
        # Only now reveal it, positioned and sized correctly, see _new_window.
        win.deiconify()
        # Anything that needs the real native window happens here rather than
        # at construction. macOS does not create one until the window maps,
        # which cost the badge two CI rounds of reporting a transparency
        # fallback it had never actually tried. See platform_mac/window.py.
        window_shown(win)

    def _punch_gap(self, win, w, h, bw, corner="right"):
        """Punch a see-through gap ring into the card's bottom corner (left
        or right, matching whichever corner _finalize docked the badge at)
        around the docked badge (Antonio's mockup, 2026-07-23). A colour-keyed
        transparent disc, centred on the card corner (= the badge centre), a
        little larger than the badge; the badge window covers the middle, so
        the ring between them shows through to the app behind. Hard-edged oval
        (not a soft image) to keep the keyed edge crisp and halo-free."""
        try:
            win.attributes("-transparentcolor", self._GAP_KEY)
            r_gap = bw / 2 + S(5)
            D = int(r_gap) + S(3)
            if getattr(self, "_gap_canvas", None) is not None:
                try:
                    self._gap_canvas.destroy()
                except Exception:
                    pass
            cv = tk.Canvas(win, width=D, height=D, bg=POPUP_BG, highlightthickness=0, bd=0)
            cv_x = int(w) - D if corner == "right" else 0
            cv.place(x=cv_x, y=int(h) - D)
            # Disc centred at the card's very corner (canvas bottom-right,
            # or bottom-left when the card opened the other way).
            cx = D if corner == "right" else 0
            cy = D
            cv.create_oval(
                cx - r_gap, cy - r_gap, cx + r_gap, cy + r_gap, fill=self._GAP_KEY, outline=""
            )
            self._gap_canvas = cv
        except Exception:
            log_exception("_punch_gap")

    def _primary_button(self, parent, text, command):
        return button_class()(
            parent,
            text=text,
            font=(UI_FONT_SEMIBOLD, self._fs(9)),
            fg="white",
            bg=ACCENT_VIOLET,
            activebackground=ACCENT_VIOLET,
            activeforeground="white",
            relief="flat",
            padx=S(18),
            pady=S(7),
            command=command,
            takefocus=0,
            cursor="hand2",
            borderwidth=0,
        )

    def _busy_button(self, parent, text, command, busy_text):
        """Same as _primary_button, for a command that does real, slow OS
        work (apply_new_text's focus-restore/clipboard-paste sequence can
        run up to ~1s) synchronously on this same thread. Real ask
        2026-07-21: Fix All and Apply looked frozen because nothing
        repainted, not even the button itself, until that work finished.
        Tk can't preempt a blocked callback, but it CAN paint once before
        the callback starts, so relabel and disable first, force that one
        repaint, then run the real command. The button is about to be
        replaced or torn down by whatever screen this leads to either way,
        so there's no state to restore afterward."""
        btn = self._primary_button(parent, text, None)

        def _wrapped():
            try:
                btn.config(state="disabled", text=busy_text)
                # Real bug found live 2026-07-27 (Antonio, screenshot: a
                # "Dismiss" ghost fragment reading "iss" left hanging next
                # to the button). Root cause: this only repainted the ONE
                # button whose text changed. That's fine on its own, but
                # Step 1 packs this button and Dismiss side-by-side from
                # the left, so when this button's text shrinks (e.g.
                # "Apply 4 fixes" -> "Fixing..."), Dismiss has to physically
                # shift left to stay adjacent -- a SIBLING widget moving,
                # not just this one repainting. update_idletasks() on btn
                # alone doesn't force Windows to repaint the region Dismiss
                # vacated, leaving a stale fragment of its old position
                # behind. Step 2's busy button never showed this because
                # its neighbour is anchored independently from the right,
                # so nothing has to move when its own text changes.
                # Fixed generally, not just for Step 1: update the PARENT
                # row, not just this button, so every sibling that had to
                # reflow gets a real repaint too.
                parent.update_idletasks()
            except Exception:
                pass
            command()

        btn.config(command=_wrapped)
        return btn

    def _fixed_width_apply_holder(self, parent, n):
        """A fixed-size frame for the Step 1 Apply button -- see the real-bug
        note where this is used (the Dismiss ghost-fragment glitch). Sized
        in real pixels (font.measure, not Tk's character-count Button width)
        to the WIDEST label the button can ever show for THIS card instance
        -- "Apply n fixes" (n is already the max possible tick count) or
        "Fixing..." -- so its footprint never changes and Dismiss, packed
        right after it, never has to shift."""
        fnt = tkfont.Font(family=UI_FONT_SEMIBOLD, size=self._fs(9))
        candidates = ["Fixing..."] + [self._fix_btn_label(k) for k in range(1, max(n, 1) + 1)]
        text_w = max(fnt.measure(t) for t in candidates)
        w = text_w + S(18) * 2 + S(4)  # match _primary_button's padx, plus a small rounding buffer
        h = fnt.metrics("linespace") + S(7) * 2 + S(4)  # match _primary_button's pady
        holder = tk.Frame(parent, width=w, height=h, bg=POPUP_BG)
        holder.pack_propagate(False)
        return holder

    def _muted_button(self, parent, text, command):
        return button_class()(
            parent,
            text=text,
            font=(UI_FONT, self._fs(9)),
            fg=POPUP_TEXT,
            bg=POPUP_MUTED_BTN,
            activebackground=POPUP_MUTED_BTN,
            activeforeground=POPUP_TEXT,
            relief="flat",
            padx=S(16),
            pady=S(7),
            command=command,
            takefocus=0,
            cursor="hand2",
            borderwidth=0,
        )

    def _ghost_button(self, parent, text, command):
        """Transparent text button (the mockup's 'Dismiss'): no fill, muted
        text, so it reads as secondary next to the filled primary."""
        return button_class()(
            parent,
            text=text,
            font=(UI_FONT, self._fs(9)),
            fg=POPUP_SUBTEXT,
            bg=POPUP_BG,
            activebackground=POPUP_BG,
            activeforeground=POPUP_TEXT,
            relief="flat",
            padx=S(14),
            pady=S(7),
            command=command,
            takefocus=0,
            cursor="hand2",
            borderwidth=0,
        )

    def _step_header(self, parent, glyph, glyph_fg, step_label, title, subtitle):
        """One step's heading block, matching the web mockup: a small NUMBERED
        CIRCLE badge (the number taken from step_label, tinted with glyph_fg),
        the title beside it, an explanatory line beneath, and a right-hand slot
        for that step's action button. glyph_fg drives the accent: violet for
        an active step, muted for an idle one."""
        row = tk.Frame(parent, bg=POPUP_BG)
        row.pack(fill="x", padx=S(18), pady=(S(14), S(0)))
        # Pack the action slot FIRST so it reserves its width. Packed last,
        # a long subtitle consumed the whole row and squeezed the Step 2
        # button off the panel entirely (caught in a render check).
        action = tk.Frame(row, bg=POPUP_BG)
        action.pack(side="right", padx=(S(10), S(0)))
        # Numbered circle badge (mockup style) instead of the old text glyph +
        # "Step N:" prefix. Number parsed from step_label ("Step 1:" -> "1").
        # No number when the card has a single step (everyday apps).
        num = "".join(c for c in step_label if c.isdigit())
        if num:
            D = S(24)
            badge = tk.Canvas(row, width=D, height=D, bg=POPUP_BG, highlightthickness=0, bd=0)
            # Level with the title, not floating between title and subtitle.
            badge.pack(side="left", anchor="n", pady=(S(3), 0))
            badge.create_oval(
                S(1), S(1), D - S(1), D - S(1), fill=_blend(glyph_fg, POPUP_BG, 0.16), outline=""
            )
            badge.create_text(
                D / 2, D / 2 - S(1), text=num, fill=glyph_fg, font=(UI_FONT_SEMIBOLD, self._fs(9))
            )
        titles = tk.Frame(row, bg=POPUP_BG)
        titles.pack(side="left", padx=(S(10) if num else S(0), S(0)), fill="x", expand=True)
        tk.Label(
            titles,
            text=title,
            font=(UI_FONT_SEMIBOLD, self._fs(11)),
            fg=POPUP_TEXT,
            bg=POPUP_BG,
            anchor="w",
        ).pack(anchor="w")
        sub = tk.Label(
            titles,
            text=subtitle,
            font=(UI_FONT, self._fs(9)),
            fg=POPUP_SUBTEXT,
            bg=POPUP_BG,
            # Reserve enough for the WIDEST button that can sit in the action
            # slot, so the subtitle never runs under it. Tk labels don't clip,
            # so an over-wide wraplength only shows up in a render.
            anchor="w",
            justify="left",
            wraplength=POPUP_WIDTH - S(205),
        )
        sub.pack(anchor="w", pady=(S(2), S(0)))
        # Exposed so a live refresh can update the count text in place without
        # rebuilding the header (2026-07-23, seamless live update).
        self._hdr_subtitle = sub
        return action

    def _footer_bar(self, parent):
        tk.Frame(parent, bg=POPUP_BORDER, height=S(1)).pack(fill="x", pady=(S(14), S(0)))
        bar = tk.Frame(parent, bg=POPUP_BG)
        bar.pack(fill="x", padx=S(18), pady=(S(10), S(12)))
        # Single green privacy line, matching the web mockup's footer.
        tk.Label(
            bar,
            text="🔒  100% on your device. Nothing you type leaves it.",
            font=(UI_FONT, self._fs(8)),
            fg=ACCENT_GREEN,
            bg=POPUP_BG,
        ).pack(side="left")

    @staticmethod
    def _animate_dots(label):
        """Cycle the trailing dots so a slow Compress visibly moves."""
        base = label.cget("text").rstrip(".")

        def tick(k=0):
            try:
                label.config(text=base + "." * (k % 3 + 1))
                label.after(400, tick, k + 1)
            except Exception:
                pass  # the label is gone: the card moved on

        tick()

    def show_loading(
        self, x, y, message="Compressing your prompt with the local AI, this takes a few seconds..."
    ):
        win = self._new_window(x, y)
        loading = tk.Label(
            self._body,
            text=message,
            font=(UI_FONT, self._fs(9)),
            fg=POPUP_TEXT,
            bg=POPUP_BG,
            padx=S(16),
            pady=S(14),
            wraplength=POPUP_WIDTH - S(40),
            justify="left",
            anchor="w",
        )
        loading.pack(fill="x")
        self._animate_dots(loading)
        self._finalize(win, x, y)
        # Real bug found 2026-07-20: Antonio saw the loading card render as a
        # half-blank white box, background and separator painted, but the
        # header and message text never drew, then freeze. Cause: the AI
        # worker thread saturates the CPU the instant it starts, starving the
        # Tk main thread before it finishes painting this card. update_idletasks
        # (in _finalize) does layout but NOT a full repaint; a real update()
        # forces every pending paint to complete NOW, while the CPU is still
        # free, so the card is fully drawn before the heavy work begins. The
        # caller also defers the worker by one event-loop cycle, see
        # compress_with_ai.
        try:
            win.update()
        except Exception:
            pass

    def show_error(self, x, y, message):
        win = self._new_window(x, y)
        tk.Label(
            self._body,
            text=message,
            font=(UI_FONT, self._fs(9)),
            bg=POPUP_BG,
            fg=CORRECTNESS_ACCENT,
            padx=S(16),
            pady=S(12),
            wraplength=POPUP_WIDTH - S(40),
            justify="left",
            anchor="w",
        ).pack(fill="x")
        footer = tk.Frame(self._body, bg=POPUP_BG)
        footer.pack(fill="x", padx=S(16), pady=(S(0), S(12)))
        self._muted_button(footer, "Dismiss", self.dismiss).pack(side="right")
        self._footer_bar(self._body)
        self._finalize(win, x, y)

    def show_suggestions(self, x, y, analysis, ai_enabled, on_apply, text_length):
        """analysis is suggestion_engine.analyze()'s return value for the
        current text. ai_enabled reflects the settings toggle. The card
        always frames Apply as one combined action: rules clean up + (when
        AI is on) the AI compresses the whole prompt. on_apply(checked)
        fires when Apply is clicked. text_length is the raw text's length,
        used to decide whether Step 2 offers to compress at all, see
        _render_step2_offer."""
        win = self._new_window(x, y)
        # Live-refresh bookkeeping (2026-07-23): the card updates in place as
        # the user keeps typing (see refresh()). active flips off once they
        # click Apply/Compress so we stop rebuilding under them.
        self._live = {
            "on_apply": on_apply,
            "ai_enabled": ai_enabled,
            "text_length": text_length,
            "sig": self._suggestions_sig(analysis),
            "active": True,
        }
        self._render_review_body(analysis, ai_enabled, on_apply, text_length)
        self._finalize(win, x, y)

    @staticmethod
    def _suggestions_sig(analysis):
        """Cheap identity for the current fix set, so refresh() only rebuilds
        when the fixes actually change, not on every 0.7s poll."""
        return tuple(
            (s.get("kind"), s.get("original"), s.get("replacement"))
            for s in analysis.get("suggestions", [])
        )

    def refresh(self, analysis, ai_enabled, text_length, text=None):
        """Rebuild the OPEN card's body in place when the fixes change as the
        user types (same window, so no flicker or reposition). Only while the
        card is still in its initial review state; once Apply/Compress fires we
        stop (self._live['active']=False) so the card isn't yanked around.

        `text` is the current field text; it updates the apply state so Apply
        acts on what's actually in the box now, matching the shown fixes."""
        live = getattr(self, "_live", None)
        if self.window is None or not live or not live.get("active"):
            return
        # Keep the apply target in sync with the current text even if the fix
        # set itself didn't change (e.g. text grew but no new fixes yet).
        if text is not None and getattr(self, "_apply_state", None) is not None:
            self._apply_state["text"] = text
        sig = self._suggestions_sig(analysis)
        if sig == live["sig"]:
            return
        suggestions = analysis["suggestions"]
        # Only a STRUCTURAL change (list appears/disappears, or the AI/Step-2
        # state flips) needs a full body rebuild. The common case — new typos
        # while a list is already showing — updates the list INCREMENTALLY:
        # existing rows are untouched, just the new row is added, so there's no
        # white flash and no wholesale "replacement" (2026-07-23, seamless).
        structural = (
            bool(suggestions) != bool(self._fl_sigs)
            or ai_enabled != live.get("ai_enabled")
            or not self._fl
        )
        live["sig"] = sig
        live["ai_enabled"] = ai_enabled
        live["text_length"] = text_length
        try:
            if structural:
                self._render_review_body(analysis, ai_enabled, live["on_apply"], text_length)
                self._refit()
            else:
                prev_h = self._fl_visible_h()
                self._sync_fixrows(suggestions)
                self._update_fixlabels(len(suggestions))
                # Only resize the window when the visible list height actually
                # changed (first few rows); past the 3-row cap it never resizes.
                if self._fl_visible_h() != prev_h:
                    self._refit()
        except Exception:
            log_exception("card live refresh")

    # ---- fixes list: built once, updated incrementally (seamless) ----------
    @staticmethod
    def _fix_subtitle(n):
        return f"{n} thing{'s' if n != 1 else ''} to clean up · tick the ones to apply"

    @staticmethod
    def _fix_btn_label(n):
        return f"Apply {n} fix{'es' if n != 1 else ''}"

    def _fl_visible_h(self):
        return round(
            min(len(getattr(self, "_fl_sigs", [])), getattr(self, "_fl_max", 5))
            * getattr(self, "_fl_rowh", S(58))
        )

    def _update_fixlabels(self, n):
        try:
            if getattr(self, "_step1_subtitle", None) is not None:
                self._step1_subtitle.config(text=self._fix_subtitle(n))
        except Exception:
            pass
        self._refresh_apply_count()

    def _refresh_apply_count(self):
        """Keep the primary button showing how many fixes will ACTUALLY apply
        (the ticked ones), not the total found — Tier 3 items start unticked,
        so 'Apply N fixes' must reflect the checked count and track toggles."""
        btn = getattr(self, "_apply_btn", None)
        if btn is None:
            return
        try:
            k = sum(1 for var, _s in self._suggestion_vars if var.get())
            btn.config(text=self._fix_btn_label(k))
        except Exception:
            pass

    def _build_fixlist(self, parent, suggestions):
        """The scrollable fixes list, built ONCE into a STABLE canvas+inner so
        a live refresh can add rows incrementally (see _sync_fixrows) with no
        full rebuild and no flash. Caps at 5 visible rows; the rest scroll."""
        MAX = 5
        ROW_H = S(58)
        SB_W = S(8)
        self._fl_max = MAX
        self._fl_rowh = ROW_H
        holder = tk.Frame(parent, bg=POPUP_BG)
        holder.pack(fill="x", padx=S(17), pady=(S(10), S(0)))
        h0 = min(len(suggestions), MAX) * ROW_H
        canvas = tk.Canvas(holder, bg=POPUP_BG, highlightthickness=0, bd=0, height=h0)
        sb = tk.Canvas(holder, width=SB_W, height=h0, bg=POPUP_BG, highlightthickness=0, bd=0)

        def paint(first, last):
            sb.delete("thumb")
            try:
                first, last = float(first), float(last)
            except Exception:
                return
            if first <= 0.0 and last >= 1.0:
                return
            track = int(canvas.cget("height")) or h0
            r = (SB_W - S(2)) / 2
            pad = S(2)
            usable = track - 2 * pad
            y0 = pad + first * usable
            y1 = pad + last * usable
            if y1 - y0 < 2 * r + S(10):
                y1 = y0 + 2 * r + S(10)
            cx = SB_W / 2
            sb.create_line(
                cx,
                y0 + r,
                cx,
                y1 - r,
                fill=_blend(POPUP_SUBTEXT, POPUP_BG, 0.45),
                width=SB_W - S(4),
                capstyle="round",
                tags="thumb",
            )

        canvas.configure(yscrollcommand=paint)
        inner = tk.Frame(canvas, bg=POPUP_BG)
        cw = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind(
            "<Configure>",
            lambda _e: (canvas.configure(scrollregion=canvas.bbox("all")), paint(*canvas.yview())),
        )
        canvas.bind(
            "<Configure>",
            lambda e: (canvas.itemconfigure(cw, width=e.width), paint(*canvas.yview())),
        )
        sb.bind("<Configure>", lambda _e: paint(*canvas.yview()))
        sb.pack(side="right", padx=(S(4), 0))
        canvas.pack(side="left", fill="x", expand=True)
        sb.after(60, lambda: paint(*canvas.yview()))

        def sb_jump(e):
            frac = max(0.0, min(1.0, e.y / max(int(canvas.cget("height")), 1)))
            canvas.yview_moveto(frac)

        sb.bind("<Button-1>", sb_jump)
        sb.bind("<B1-Motion>", sb_jump)

        def wheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

        canvas.bind("<Enter>", lambda _e: canvas.bind_all("<MouseWheel>", wheel))
        canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))

        self._fl = {"canvas": canvas, "inner": inner, "sb": sb, "paint": paint}
        self._fl_sigs = []
        self._sync_fixrows(suggestions)

    def _sync_fixrows(self, suggestions):
        """Bring the list rows in line with `suggestions`. Pure appends (the
        typical case while typing) add ONLY the new tail rows, leaving existing
        rows and their checkbox states untouched — seamless. Any other change
        rebuilds the rows, but confined to the list (the header, Step 2 and
        footer are never touched, so the whole card never flashes)."""
        fl = getattr(self, "_fl", None)
        if not fl:
            return
        inner = fl["inner"]
        new_sigs = [(s["kind"], s["original"], s["replacement"]) for s in suggestions]
        old = self._fl_sigs
        if len(new_sigs) >= len(old) and new_sigs[: len(old)] == old:
            for s in suggestions[len(old) :]:
                # Tier 1/2 (safe/objective) start CHECKED; Tier 3 (homophones,
                # stylistic punctuation, style trims) start UNCHECKED so a bulk
                # "Apply" never forces a judgment call (grammar spec v2).
                var = tk.BooleanVar(value=(s.get("tier", 1) != 3))
                self._suggestion_vars.append((var, s))
                self._render_suggestion_card(inner, s, var)
        else:
            for w in inner.winfo_children():
                w.destroy()
            self._suggestion_vars = []
            for s in suggestions:
                # Tier 1/2 (safe/objective) start CHECKED; Tier 3 (homophones,
                # stylistic punctuation, style trims) start UNCHECKED so a bulk
                # "Apply" never forces a judgment call (grammar spec v2).
                var = tk.BooleanVar(value=(s.get("tier", 1) != 3))
                self._suggestion_vars.append((var, s))
                self._render_suggestion_card(inner, s, var)
        self._fl_sigs = new_sigs
        # Measure a real row: a guessed height cut the last visible row in half.
        inner.update_idletasks()
        if suggestions:
            self._fl_rowh = inner.winfo_reqheight() / len(suggestions)
        h = round(min(len(suggestions), self._fl_max) * self._fl_rowh)
        fl["canvas"].configure(height=h)
        fl["sb"].configure(height=h)
        inner.update_idletasks()
        fl["canvas"].configure(scrollregion=fl["canvas"].bbox("all"))
        fl["paint"](*fl["canvas"].yview())

    def _render_review_body(self, analysis, ai_enabled, on_apply, text_length):
        """Builds (or, on live refresh, rebuilds) everything below the header:
        Step 1 + Step 2 + footer. Kept separate from show_suggestions so
        refresh() can re-run it into the same window."""
        body = self._body
        for w in body.winfo_children():  # reused by refresh(): clear first
            w.destroy()
        self._suggestion_vars = []
        # Fixes-list refs, rebuilt below when there are fixes to show. Cleared
        # here so a live refresh knows there's no list in the empty state.
        self._fl = None
        self._fl_sigs = []
        self._step1_subtitle = None
        self._apply_btn = None

        suggestions = analysis["suggestions"]
        # Show EVERY fix (each with its own checkbox) inside a height-capped
        # scrollable list, rather than truncating to "+N more" (2026-07-22,
        # matches the web mockup's capped checklist). See the list build below.
        shown, self._extra_suggestions = suggestions, []

        def _fix_clicked():
            live = getattr(self, "_live", None)
            if live:
                live["active"] = False  # user acted; stop live refresh
            checked = [s for var, s in self._suggestion_vars if var.get()]
            checked.extend(self._extra_suggestions)
            on_apply(checked)

        # Nothing-to-do state (real ask 2026-07-22): if there are no grammar
        # fixes AND nothing to compress (box empty/too short, or AI off), do
        # NOT show the confusing "Step 1 done / Step 2: nothing to compress"
        # skeleton. Show one honest line instead. Two numbered steps only make
        # sense when there's actually something for them to do.
        can_compress = ai_enabled and text_length >= MIN_TEXT_LENGTH_TO_ANALYZE
        if not suggestions and not can_compress:
            if text_length < MIN_TEXT_LENGTH_TO_ANALYZE:
                msg = (
                    "Nothing to fix yet. Start typing and Comprsly will "
                    "catch spelling, grammar and punctuation as you go."
                )
            else:
                msg = "No spelling, grammar or punctuation issues found. Looks clean."
            tk.Label(
                body,
                text=msg,
                font=(UI_FONT, self._fs(10)),
                fg=POPUP_SUBTEXT,
                bg=POPUP_BG,
                padx=S(18),
                pady=S(16),
                wraplength=POPUP_WIDTH - S(40),
                justify="left",
                anchor="w",
            ).pack(fill="x")
            self._footer_bar(body)
            return

        # Real ask 2026-07-21: the two steps must read as ONE card
        # progressing, not as a card being replaced by a different card.
        # Each step therefore lives in its own container frame, so step one
        # can be swapped for a one-line receipt in place and step two can
        # move up into the space it vacated, without ever destroying and
        # rebuilding the window. See collapse_step1 / _swap_step2.
        step1 = tk.Frame(body, bg=POPUP_BG)
        step1.pack(fill="x")
        self._step1_frame = step1

        # --- Step 1: grammar & clarity -------------------------------------
        n = len(suggestions)
        if not suggestions:
            # Real ask 2026-07-21: with nothing to fix, don't make the user
            # look at an empty Step 1 and work out that it's inert. Show the
            # same one-line receipt the collapsed state uses and let Step 2
            # be the live thing, so the card opens already on the part they
            # actually want.
            tk.Label(
                step1,
                text="✓  No grammar or spelling issues found",
                font=(UI_FONT_SEMIBOLD, self._fs(9)),
                fg="#2e9e5b",
                bg=POPUP_BG,
                anchor="w",
            ).pack(fill="x", padx=S(18), pady=(S(14), S(0)))
        else:
            # Buttons go BELOW the fixes list (see after the list), matching the
            # mockup, so the subtitle gets the full width and never runs under a
            # button. The header's right-hand action slot stays empty here.
            self._step_header(
                step1,
                "✓",
                ACCENT_VIOLET,
                "Step 1:" if ai_enabled else "",
                "Fix grammar & clarity",
                self._fix_subtitle(n),
            )
            # Captured so a live refresh can update the count in place.
            self._step1_subtitle = self._hdr_subtitle

        if shown:
            self._build_fixlist(step1, shown)
            # Apply + Dismiss below the list (mockup layout).
            btnrow = tk.Frame(step1, bg=POPUP_BG)
            btnrow.pack(fill="x", padx=S(18), pady=(S(12), S(0)))
            # Real bug found live 2026-07-27, and reproduced again 2026-07-30
            # (Antonio, screenshots both times): a stale "Dismiss" fragment
            # left hanging when this button's label shrinks (e.g. "Apply 4
            # fixes" -> "Fixing..."), because Dismiss -- packed right after
            # it -- has to physically slide left to stay adjacent, and this
            # window's -transparentcolor attribute doesn't always repaint
            # the region it vacates. The 2026-07-27 fix (parent.
            # update_idletasks() in _busy_button) wasn't reliable enough.
            # Real fix: stop Dismiss from ever having to move. Wrap the
            # button in a frame sized to the WIDEST label it can ever show
            # for this card -- "Apply n fixes" or "Fixing..." -- with
            # pack_propagate off, so the button's own footprint is fixed
            # for the Fixing transition AND every per-toggle count change.
            apply_holder = self._fixed_width_apply_holder(btnrow, n)
            # Same order as every other state: primary, then Dismiss, on the right.
            self._muted_button(btnrow, "Dismiss", self.dismiss).pack(side="right")
            apply_holder.pack(side="right", padx=(S(0), S(8)))
            self._apply_btn = self._busy_button(
                apply_holder, self._fix_btn_label(n), _fix_clicked, "Fixing..."
            )
            self._apply_btn.pack(fill="both", expand=True)
            # Reflect the DEFAULT-checked count (Tier 1/2), since Tier 3 rows
            # start unticked.
            self._refresh_apply_count()

        # --- Step 2: compression -------------------------------------------
        if ai_enabled:
            step2 = tk.Frame(body, bg=POPUP_BG)
            step2.pack(fill="x")
            self._step2_frame = step2
            self._render_step2_offer(
                step2,
                waiting_on_step1=bool(suggestions),
                on_compress=_fix_clicked,
                enough_text=text_length >= MIN_TEXT_LENGTH_TO_ANALYZE,
            )

        self._footer_bar(body)

    # ONE title for step two everywhere. The long form ("Make It Concise
    # (Save Tokens)") overruns the header row whenever a real button sits in
    # the right slot, and Tk labels do not clip, they get drawn under the
    # button. That bug has now been fixed three separate times in three
    # separate render paths, so the variable is gone entirely.
    def _render_step2_offer(self, parent, waiting_on_step1, on_compress, enough_text=True):
        """Step two's resting state. When step one still has fixes pending
        this is inert and just says so; once step one is done the same block
        is re-rendered with a live button (see collapse_step1).

        Real ask 2026-07-21: a near-empty box (one stray keystroke, or just
        the placeholder) still offered a live compress button as if there
        were a real prompt to shorten. Compressing almost nothing isn't a
        meaningful action, so enough_text (same MIN_TEXT_LENGTH_TO_ANALYZE
        threshold the rules stage already uses) gates the live button
        ahead of waiting_on_step1, not after it: not enough text wins even
        once step one is otherwise done."""
        tk.Frame(parent, bg=POPUP_BORDER, height=S(1)).pack(
            fill="x", padx=S(18), pady=(S(14), S(0))
        )
        action = self._step_header(
            parent,
            "◎",
            ACCENT_VIOLET,
            "Step 2:",
            STEP2_TITLE,
            "Shorten it with the local AI, then review the result before applying.",
        )
        if not enough_text:
            tk.Label(
                action,
                text="nothing to compress",
                font=(UI_FONT, self._fs(8)),
                fg=POPUP_SUBTEXT,
                bg=POPUP_BG,
            ).pack()
        elif waiting_on_step1:
            tk.Label(
                action,
                text="after Step 1",
                font=(UI_FONT, self._fs(8)),
                fg=POPUP_SUBTEXT,
                bg=POPUP_BG,
            ).pack()
        else:
            # Real fix 2026-07-25 (button text/placement report): this used
            # to pack a "✦ Optimize Now" button into the header's action
            # slot, TWO bugs at once. (1) Text: collapse_step1's own footer
            # button for the exact same action says "Compress with AI" --
            # two different labels for one action depending on which path
            # rendered it. (2) Placement: the header slot vertically CENTERS
            # its content against the whole title+subtitle block, and this
            # subtitle wraps to two lines, so the button visibly floats
            # mid-text instead of sitting cleanly below it -- measured
            # directly (row height 95px, button centered at y=21..73, deep
            # inside the wrapped second line). collapse_step1's own comment
            # already diagnosed this exact slot as collision-prone ("a
            # footer row cannot collide with the title the way that slot
            # repeatedly has") and moved off it; this path just never got
            # the same fix. Do the same thing here: a footer row below the
            # header, not the header's own action slot.
            footer = tk.Frame(parent, bg=POPUP_BG)
            footer.pack(fill="x", padx=S(18), pady=(S(12), S(0)))
            self._primary_button(footer, "Compress with AI", on_compress).pack(side="right")

    def _refit(self):
        """Resize the existing card to its new content height, growing it from
        the edge next to the badge so it EXPANDS to fit new content (like a
        large AI output) instead of the whole card jumping.

        Real ask 2026-07-22: when the compressed output loaded, the card moved
        higher up to fit it and left dead space. The old code re-anchored the
        TOP to the live y and grew downward, then a clamp shoved the whole
        card up when it ran past the screen bottom, which is the jump. Now the
        edge beside the badge stays fixed (see self._anchor_edge) and the card
        extends AWAY from the badge: down when it sits below the badge, up when
        it sits above (badge low on screen). No reposition, no dead space.

        Reads the LIVE window position, not the stale creation _pos, so a card
        dragged with the badge still resizes where it actually is (2026-07-21).
        """
        win = self.window
        if win is None:
            return
        try:
            win.update_idletasks()
            new_h = win.winfo_reqheight()
            cur_x, cur_y = win.winfo_x(), win.winfo_y()
            cur_h = win.winfo_height()
            if self._anchor_edge == "bottom":
                # Keep the bottom edge fixed; the top rises to make room.
                new_y = (cur_y + cur_h) - new_h
            else:
                # Keep the top edge fixed; the bottom drops to make room.
                new_y = cur_y
            # Still guarantee the card stays wholly on one monitor; this only
            # nudges when the content genuinely can't fit in the grow direction.
            px, py = fit_on_one_monitor(cur_x, new_y, POPUP_WIDTH, new_h)
            win.geometry(f"{POPUP_WIDTH}x{new_h}+{int(px)}+{int(py)}")
            self._pos = (px, py)
            # The bottom corner moved (height changed), so re-place the
            # see-through gap notch there. Same corner as when the card
            # opened (self._gap_corner) -- height changing never moves the
            # card left/right, so the side chosen in _finalize still holds.
            if getattr(self, "_gap_bw", None):
                self._punch_gap(
                    win, POPUP_WIDTH, new_h, self._gap_bw, getattr(self, "_gap_corner", "right")
                )
        except Exception:
            log_exception("popup _refit")

    def _swap_step2(self, builder):
        """Replaces step two's contents in place. Returns False if the card
        isn't in the expected state, so callers can fall back to rebuilding
        rather than silently doing nothing."""
        if self.window is None or self._step2_frame is None:
            return False
        try:
            for child in self._step2_frame.winfo_children():
                child.destroy()
            builder(self._step2_frame)
            self._refit()
            return True
        except Exception:
            log_exception("popup _swap_step2")
            return False

    def collapse_step1(self, fixed_count, on_compress, enough_text=True):
        """Step one collapses to a single confirmation line and step two
        moves up into its place, in the same card. Returns False if this
        can't be done, so the caller can fall back to the old rebuild.

        enough_text: same reasoning as _render_step2_offer. Rare here (a fix
        was just applied, so there was at least some real text), but a very
        short corrected prompt ("helo" -> "hello") still isn't worth
        offering to compress."""
        if self.window is None or self._step1_frame is None or self._step2_frame is None:
            return False
        try:
            receipt = tk.Label(
                self._body,
                text=f"✓  Step 1 done · {fixed_count} issue{'s' if fixed_count != 1 else ''} fixed",
                font=(UI_FONT_SEMIBOLD, self._fs(9)),
                fg="#2e9e5b",
                bg=POPUP_BG,
                anchor="w",
            )
            # `before` is what actually puts the receipt where step one was.
            # Packed without it, the receipt would land underneath step two.
            receipt.pack(fill="x", padx=S(18), pady=(S(14), S(0)), before=self._step2_frame)
            self._step1_frame.destroy()
            self._step1_frame = None

            def build(parent):
                tk.Frame(parent, bg=POPUP_BORDER, height=S(1)).pack(
                    fill="x", padx=S(18), pady=(S(12), S(0))
                )
                self._step_header(
                    parent,
                    "◎",
                    ACCENT_VIOLET,
                    "Step 2:",
                    STEP2_TITLE,
                    "Shorten this with the local AI, then review the result before applying.",
                )
                # Buttons on their own row, not in the header's action slot.
                # Two reasons: there must be a visible way to stop here after
                # the grammar fixes (Antonio's correction, the compression
                # must never start by itself), and a footer row cannot
                # collide with the title the way that slot repeatedly has.
                footer = tk.Frame(parent, bg=POPUP_BG)
                footer.pack(fill="x", padx=S(18), pady=(S(12), S(0)))
                self._muted_button(footer, "Dismiss", self.dismiss).pack(side="right")
                if enough_text:
                    self._primary_button(footer, "Compress with AI", on_compress).pack(
                        side="right", padx=(S(0), S(8))
                    )
                else:
                    tk.Label(
                        footer,
                        text="nothing to compress",
                        font=(UI_FONT, self._fs(8)),
                        fg=POPUP_SUBTEXT,
                        bg=POPUP_BG,
                    ).pack(side="right", padx=(S(0), S(8)))

            return self._swap_step2(build)
        except Exception:
            log_exception("popup collapse_step1")
            return False

    def step2_loading(self, message="Compressing with the local AI, a few seconds..."):
        """Loading state rendered inside step two rather than as a new card."""

        def build(parent):
            tk.Frame(parent, bg=POPUP_BORDER, height=S(1)).pack(
                fill="x", padx=S(18), pady=(S(12), S(0))
            )
            self._step_header(
                parent,
                "◎",
                ACCENT_VIOLET,
                "Step 2:",
                STEP2_TITLE,
                message,
            )

        ok = self._swap_step2(build)
        if ok and self.window is not None:
            self._animate_dots(self._hdr_subtitle)
            # update_idletasks does layout but NOT a repaint, and the worker
            # thread saturates the CPU the instant it starts. Without a real
            # update() this card renders half-blank, which is a bug that has
            # already happened once here.
            try:
                self.window.update()
            except Exception:
                pass
        return ok

    def _render_suggestion_card(self, parent, s, var):
        """One fix, styled to match the web mockup as closely as Tk allows:
        a bordered row with a custom Deep Iris checkbox (canvas-drawn, real
        checkmark), the change shown as struck-through old → bold new, and a
        muted category label on the right."""
        cat_name, _accent = SUGGESTION_CATEGORY.get(s["kind"], ("Suggestion", BRAND_PRIMARY))
        card = tk.Frame(
            parent, bg=POPUP_CARD_BG, highlightbackground=POPUP_BORDER, highlightthickness=1
        )
        card.pack(fill="x", pady=S(4), padx=S(1))

        # Custom checkbox: a filled Deep Iris square with a white tick when on,
        # a hairline outline when off (the OS Checkbutton can't be themed to
        # match). Clicking it toggles the same BooleanVar _fix_clicked reads.
        cbsz = S(20)
        chk = tk.Canvas(
            card,
            width=cbsz,
            height=cbsz,
            bg=POPUP_CARD_BG,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        chk.pack(side="left", padx=(S(10), S(4)), pady=S(10))

        def _redraw():
            chk.delete("all")
            if var.get():
                chk.create_rectangle(
                    S(2), S(2), cbsz - S(2), cbsz - S(2), fill=ACCENT_VIOLET, outline=ACCENT_VIOLET
                )
                chk.create_line(
                    S(6),
                    S(10),
                    S(9),
                    S(13),
                    S(15),
                    S(6),
                    fill="white",
                    width=S(2),
                    capstyle="round",
                    joinstyle="round",
                )
            else:
                chk.create_rectangle(
                    S(2), S(2), cbsz - S(2), cbsz - S(2), fill=POPUP_CARD_BG, outline=POPUP_SUBTEXT
                )

        def _toggle(_e=None):
            var.set(not var.get())
            _redraw()
            self._refresh_apply_count()  # keep "Apply N fixes" honest

        chk.bind("<Button-1>", _toggle)
        _redraw()

        # Category label, muted, on the right (like the mockup).
        tk.Label(
            card,
            text=cat_name.lower(),
            font=(UI_FONT, self._fs(8)),
            fg=POPUP_SUBTEXT,
            bg=POPUP_CARD_BG,
        ).pack(side="right", padx=(S(6), S(12)))

        # The change: struck-through old → bold new, on one line.
        def _clip(txt, limit=18):
            txt = " ".join(txt.split())
            return txt if len(txt) <= limit else txt[: limit - 1] + "…"

        row = tk.Frame(card, bg=POPUP_CARD_BG)
        row.pack(side="left", fill="x", expand=True, padx=(S(2), S(6)), pady=S(9))
        tk.Label(
            row,
            text=_clip(s["original"]) or "space",
            font=(UI_FONT, self._fs(10), "overstrike"),
            fg=POPUP_SUBTEXT,
            bg=POPUP_CARD_BG,
        ).pack(side="left")
        tk.Label(
            row, text="→", font=(UI_FONT, self._fs(10)), fg=POPUP_SUBTEXT, bg=POPUP_CARD_BG
        ).pack(side="left", padx=S(6))
        new = _clip(s["replacement"]) if s["replacement"].strip() else "removed"
        tk.Label(
            row, text=new, font=(UI_FONT_SEMIBOLD, self._fs(10)), fg=POPUP_TEXT, bg=POPUP_CARD_BG
        ).pack(side="left")

    def show_compress_offer(self, x, y, on_compress, enough_text=True):
        """Step two of the two-step Apply flow (real ask 2026-07-20): shown
        after the spelling/grammar fixes have already been applied to the
        box. Offers the AI compression of that now-cleaned text as a
        separate, deliberate action, so the AI always works on corrected
        text, never the raw typo'd version."""
        win = self._new_window(x, y)
        body = self._body

        # A small green check chip + title, to signal step one succeeded.
        title_row = tk.Frame(body, bg=POPUP_BG)
        title_row.pack(fill="x", padx=S(16), pady=(S(12), S(4)))
        tk.Label(
            title_row,
            text="✓",
            font=(UI_FONT, self._fs(11), "bold"),
            fg="#2e9e5b",
            bg=POPUP_BG,
        ).pack(side="left")
        tk.Label(
            title_row,
            text="Spelling & grammar fixed",
            font=(UI_FONT_SEMIBOLD, self._fs(11)),
            fg=POPUP_TEXT,
            bg=POPUP_BG,
        ).pack(side="left", padx=(S(6), S(0)))

        tk.Label(
            body,
            text="Now shorten the whole prompt with the local AI, then review it before applying.",
            font=(UI_FONT, self._fs(9)),
            bg=POPUP_BG,
            fg=POPUP_SUBTEXT,
            anchor="w",
            wraplength=POPUP_WIDTH - S(32),
            justify="left",
        ).pack(fill="x", padx=S(16), pady=(S(0), S(12)))

        footer = tk.Frame(body, bg=POPUP_BG)
        footer.pack(fill="x", padx=S(16), pady=(S(0), S(13)))
        self._muted_button(footer, "Dismiss", self.dismiss).pack(side="right")
        if enough_text:
            self._primary_button(footer, "Compress with AI", on_compress).pack(
                side="right", padx=(S(0), S(8))
            )
        else:
            tk.Label(
                footer,
                text="nothing to compress",
                font=(UI_FONT, self._fs(8)),
                fg=POPUP_SUBTEXT,
                bg=POPUP_BG,
            ).pack(side="right", padx=(S(0), S(8)))
        self._footer_bar(body)
        self._finalize(win, x, y)

    def show_compress_result(self, x, y, before_text, after_text, on_apply):
        """Real ask 2026-07-20: the AI-compressed prompt must NOT auto-paste
        into the chat, it should show here first, previewed, with Apply /
        Dismiss, so the compression is reviewable, not instant. Apply pastes
        it; Dismiss leaves whatever's already in the box (the rules-cleaned
        text from step one, or the original)."""
        # Real ask 2026-07-21: same in-place behaviour as step one. If the
        # card is still open with a step-two slot, the result replaces that
        # slot rather than the whole window, so the flow never jumps.
        if self._swap_step2(
            lambda parent: self._render_compress_result(
                parent, before_text, after_text, on_apply, separator=True
            )
        ):
            return
        win = self._new_window(x, y)
        self._render_compress_result(self._body, before_text, after_text, on_apply, separator=False)
        self._footer_bar(self._body)
        self._finalize(win, x, y)

    def _render_compress_result(self, body, before_text, after_text, on_apply, separator):
        before = estimate_tokens(before_text)
        after = estimate_tokens(after_text)
        saved = before - after

        pct = round((saved / before) * 100) if before else 0
        if separator:
            tk.Frame(body, bg=POPUP_BORDER, height=S(1)).pack(
                fill="x", padx=S(18), pady=(S(12), S(0))
            )
        # Shorter title here than in the step list: the savings pill sits in
        # the same row and the long form got clipped (caught in a render check).
        self._step_header(
            body,
            "◎",
            ACCENT_VIOLET,
            "Step 2:",
            STEP2_TITLE,
            "Compare both sides. Apply only if nothing important was cut.",
        )
        if saved > 0:
            # Green is our reserved "savings" colour (matches the mockup),
            # not the violet accent.
            # Own line: beside the title it sat on top of the subtitle.
            tk.Label(
                body,
                text=f"↓ {saved} tokens · {pct}% shorter",
                font=(UI_FONT_SEMIBOLD, self._fs(9)),
                fg=ACCENT_GREEN,
                bg=POPUP_BG,
                anchor="w",
            ).pack(fill="x", padx=(S(52), S(18)), pady=(S(6), S(0)))

        # Side-by-side Original vs Optimized, per the 2026-07-21 mockup.
        cols = tk.Frame(
            body, bg=POPUP_CARD_BG, highlightbackground=POPUP_BORDER, highlightthickness=1
        )
        cols.pack(fill="x", padx=S(18), pady=(S(10), S(0)))
        half = (POPUP_WIDTH - S(40)) // 2

        def column(parent, heading, words, tokens, content, side):
            col = tk.Frame(parent, bg=POPUP_CARD_BG, width=half)
            col.pack(side=side, fill="both", expand=True, padx=S(12), pady=S(10))
            tk.Label(
                col,
                text=heading,
                font=(UI_FONT_SEMIBOLD, self._fs(9)),
                fg=POPUP_TEXT,
                bg=POPUP_CARD_BG,
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                col,
                text=f"{words} words • {tokens} tokens",
                font=(UI_FONT, self._fs(8)),
                fg=POPUP_SUBTEXT,
                bg=POPUP_CARD_BG,
                anchor="w",
            ).pack(fill="x", pady=(S(1), S(6)))

            # Real ask 2026-07-24 (Antonio, after pasting a long redundant test
            # prompt): a long "Original" side just grew this Label (and the
            # whole card, since _finalize sizes off winfo_reqheight()) taller
            # with no ceiling, until it ran off-screen. CAP_H mirrors
            # _build_fixlist's own cap (3 rows * ROW_H) on purpose -- same
            # scrollable-area feel in both places, not two different behaviors
            # in one card. Shrinks to fit short text exactly like the fixes
            # list does; the canvas+scrollbar only gets built past the cap.
            CAP_H = S(58) * 5
            SB_W = S(8)
            wrap_w = half - S(24) - SB_W - S(4)
            holder = tk.Frame(col, bg=POPUP_CARD_BG)
            holder.pack(fill="x")

            probe = tk.Label(
                holder,
                text=content,
                font=(UI_FONT, self._fs(9)),
                fg=POPUP_TEXT,
                bg=POPUP_CARD_BG,
                anchor="nw",
                justify="left",
                wraplength=wrap_w,
            )
            probe.pack()
            probe.update_idletasks()
            natural_h = probe.winfo_reqheight()
            probe.destroy()

            if natural_h <= CAP_H:
                tk.Label(
                    holder,
                    text=content,
                    font=(UI_FONT, self._fs(9)),
                    fg=POPUP_TEXT,
                    bg=POPUP_CARD_BG,
                    anchor="nw",
                    justify="left",
                    wraplength=half - S(24),
                ).pack(fill="x")
                return

            h0 = CAP_H
            # width=wrap_w is required here (unlike _build_fixlist's canvas,
            # which has no side-by-side sibling to protect): a canvas with no
            # explicit width requests whatever its embedded window's natural
            # size is on the FIRST layout pass, before any <Configure> event
            # has fired to apply wraplength-constrained sizing. Left unset,
            # that first-pass width can exceed `half` and starve the sibling
            # "Optimized" column of the space it needs, collapsing the
            # two-column layout to one (real bug, caught live 2026-07-24).
            canvas = tk.Canvas(
                holder, bg=POPUP_CARD_BG, highlightthickness=0, bd=0, height=h0, width=wrap_w
            )
            sb = tk.Canvas(
                holder, width=SB_W, height=h0, bg=POPUP_CARD_BG, highlightthickness=0, bd=0
            )

            def paint(first, last):
                sb.delete("thumb")
                try:
                    first, last = float(first), float(last)
                except Exception:
                    return
                if first <= 0.0 and last >= 1.0:
                    return
                track = int(canvas.cget("height")) or h0
                r = (SB_W - S(2)) / 2
                pad = S(2)
                usable = track - 2 * pad
                y0 = pad + first * usable
                y1 = pad + last * usable
                if y1 - y0 < 2 * r + S(10):
                    y1 = y0 + 2 * r + S(10)
                cx = SB_W / 2
                sb.create_line(
                    cx,
                    y0 + r,
                    cx,
                    y1 - r,
                    fill=_blend(POPUP_SUBTEXT, POPUP_BG, 0.45),
                    width=SB_W - S(4),
                    capstyle="round",
                    tags="thumb",
                )

            canvas.configure(yscrollcommand=paint)
            inner = tk.Frame(canvas, bg=POPUP_CARD_BG)
            cw = canvas.create_window((0, 0), window=inner, anchor="nw")
            tk.Label(
                inner,
                text=content,
                font=(UI_FONT, self._fs(9)),
                fg=POPUP_TEXT,
                bg=POPUP_CARD_BG,
                anchor="nw",
                justify="left",
                wraplength=wrap_w,
            ).pack(fill="x")
            inner.bind(
                "<Configure>",
                lambda _e: (
                    canvas.configure(scrollregion=canvas.bbox("all")),
                    paint(*canvas.yview()),
                ),
            )
            canvas.bind(
                "<Configure>",
                lambda e: (canvas.itemconfigure(cw, width=e.width), paint(*canvas.yview())),
            )
            sb.bind("<Configure>", lambda _e: paint(*canvas.yview()))
            sb.pack(side="right", padx=(S(4), 0))
            canvas.pack(side="left", fill="x", expand=True)
            sb.after(60, lambda: paint(*canvas.yview()))

            def sb_jump(e):
                frac = max(0.0, min(1.0, e.y / max(int(canvas.cget("height")), 1)))
                canvas.yview_moveto(frac)

            sb.bind("<Button-1>", sb_jump)
            sb.bind("<B1-Motion>", sb_jump)

            def wheel(e):
                canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

            canvas.bind("<Enter>", lambda _e: canvas.bind_all("<MouseWheel>", wheel))
            canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))

        column(cols, "Original", len(before_text.split()), before, before_text.strip(), "left")
        tk.Frame(cols, bg=POPUP_BORDER, width=S(1)).pack(side="left", fill="y", pady=S(10))
        column(cols, "Optimized", len(after_text.split()), after, after_text.strip(), "left")

        footer = tk.Frame(body, bg=POPUP_BG)
        footer.pack(fill="x", padx=S(18), pady=(S(12), S(0)))
        self._muted_button(footer, "Dismiss", self.dismiss).pack(side="right")
        self._busy_button(footer, "Apply", on_apply, "Applying...").pack(
            side="right", padx=(S(0), S(8))
        )
