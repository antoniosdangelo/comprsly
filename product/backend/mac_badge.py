"""The floating badge, on macOS. The real one.

Until now nothing on a Mac drew a badge at all. `main_mac.py` printed where
one would go, and the CI smoke run drew a purple circle on a Tk window to
answer the two questions in MACOS_UI.md from a screenshot. That circle was
honest about being a stand in, and it was still the wrong thing to be looking
at: it shared no code with the product, so a screenshot of it could not tell
you anything about the badge users would actually see.

This draws the product's badge. The same PIL artwork Windows draws
(badge_art.py), at the same place the shared geometry puts it
(engine/geometry.py), through the same transparency ladder that was written
for this (platform_mac/window.py). What is new here is only the window: a Tk
toplevel, floated without taking focus.

## Sizes

macOS works in points and Windows in physical pixels, so the numbers cannot
simply be copied. Antonio approved the badge at 58 px on a 144 DPI laptop
panel, which is 58/1.5 = 38.7 points of the same physical size, so the badge
is 38 points here. BADGE_INSIDE_INSET is S(16) on that screen, so 11.

Both are a conversion of a number he approved on a screen he was looking at,
not a number anyone has seen on a Mac. They are the first thing to adjust
when he does.

## What this deliberately does not do

No per-site insets, no terminal pane detection, no review card anchoring.
Those live in main.py's _position_for, which is two hundred lines of special
cases for named websites on Windows, and none of them can be verified here.
The plain rule, bottom right of whatever text box has the caret, is the one
the Accessibility API can actually support today.

shortcut: no click handling beyond a callback, because there is no review
card on macOS to open. Wire on_click when there is one.
"""

import io
import os
import tkinter as tk

import badge_art
from engine.geometry import badge_in_box
from platform_mac import window

try:
    from PIL import ImageTk
except Exception:          # pragma: no cover - a build without Pillow
    ImageTk = None

BRAND_DARK = "#0b0b0d"     # the key colour, same shade as main.py's
BRAND_PRIMARY = "#6471db"
BADGE_SIZE = 38            # points, see the module docstring
BADGE_INSET = 11           # points, from the right edge of the text box
BADGE_MIN_SIZE = 13        # below this the mark stops reading as the logo
BADGE_HEAT_MAX = 6         # count at which the heat ring is fully red


def badge_rect(text_box, size=BADGE_SIZE, inset=BADGE_INSET):
    """Where the badge goes for a text box at (left, top, right, bottom).

    The bottom right corner, which is the rule Antonio asked for by name on
    2026-11-25 after the badge was reported three times for moving around
    while he typed, shrunk and centred when the box is too short to hold it.
    The arithmetic is the shared engine's badge_in_box, so the Mac and Linux
    give the same answer for the same rectangle. Windows places its badge
    with its own per site rules in main.py and does not call this.
    """
    return badge_in_box(text_box, size, inset, BADGE_MIN_SIZE)


def heat_color(count):
    from engine.geometry import _heat_color
    return _heat_color(count, BADGE_HEAT_MAX)


class MacBadge:
    """The badge window. Built on first show, kept, moved, hidden.

    Rebuilt rather than resized when the size changes, for the same reason
    the Windows one is: the image is baked at one size and the label keeps
    the old one otherwise.
    """

    def __init__(self, root, on_click=None, transparency=None):
        self.root = root
        self.on_click = on_click
        # Forced only by the smoke run, through COMPRSLY_BADGE_TRANSPARENCY,
        # so a real Mac can measure all three rungs of the ladder in one go.
        # None means the ladder picks, which is what the product does.
        self.prefer = transparency or os.environ.get(
            "COMPRSLY_BADGE_TRANSPARENCY") or None
        self.transparency = None   # what the ladder actually managed
        self.floated = None
        self.window = None
        self.placed = None         # where Tk says it ended up, after mapping
        self.native = None         # and what AppKit says about the same window
        self._view = None          # the NSImageView, once AppKit is drawing
        self._image = None         # the picture both of them are showing
        self._photo = None         # must stay referenced, Tk drops GC'd images
        self._label = None
        self._size = None
        self._heat = None

    # ---------------------------------------------------------------- window

    def _build(self, size, rect):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        # Set before anything can map the window: this is how AppKit is found
        # again afterwards, and Tk hands out no pointer to the NSWindow. The
        # title is never seen, since the window is borderless and an accessory
        # app has no Window menu.
        try:
            win.title(window.BADGE_WINDOW_TITLE)
        except Exception:
            pass
        # Positioned before it is ever mapped, rather than built hidden and
        # revealed. withdraw() followed by deiconify() on an overrideredirect
        # Aqua window is one more thing that could explain a badge that never
        # appeared, and the flash it was there to avoid is one frame in the
        # right place now instead of the wrong one.
        win.geometry("%dx%d+%d+%d" % (size, size, rect.left, rect.top))
        self.transparency = window.make_badge_window_transparent(
            win, BRAND_DARK, prefer=self.prefer)
        bg = window.badge_background(self.transparency, BRAND_DARK)
        win.configure(bg=bg)
        self.floated = window.keep_on_top(win)

        image = badge_art.make_heat_badge_image(size, 0, checked=False)
        if image is not None and ImageTk is not None:
            self._photo = ImageTk.PhotoImage(image)
            label = tk.Label(win, image=self._photo, bg=bg, borderwidth=0,
                             highlightthickness=0, cursor="hand2")
        else:
            # Same fallback as Windows: a text glyph rather than no badge, if
            # Pillow or the asset is ever missing from the bundle.
            label = tk.Label(win, text="C", font=("Helvetica", int(size * 0.5), "bold"),
                             fg=BRAND_PRIMARY, bg=bg, borderwidth=0,
                             highlightthickness=0, cursor="hand2")
        label.pack()
        if self.on_click is not None:
            # The window alone, not the window AND the label. Tk runs a
            # widget's own bindings and then its toplevel's, so binding both
            # means one click on the mark calls back twice and a second
            # review card opens on top of the first. Measured on Linux
            # 2026-12-01, where the same two lines were written; the Mac had
            # it from the start and nobody noticed, because the card it
            # opens twice looks like the card it opens once. The window is
            # the right one of the two because it catches a click anywhere
            # in the badge, label or not.
            win.bind("<ButtonRelease-1>", lambda _e: self.on_click())

        self.window = win
        self._label = label
        self._size = size
        self._heat = None

    def _destroy(self):
        if self.window is None:
            return
        try:
            self.window.destroy()
        except Exception:
            pass
        self.window = None
        self._label = self._photo = self._size = self._heat = None
        self._view = self._image = None

    # ------------------------------------------------------------------ use

    def show(self, text_box, count, checked=True, line_h=None):
        """Put the badge on this text box. Builds the window the first time.

        `line_h`, when the platform can measure one, makes the badge the
        height of a terminal row so it fits that row exactly, which is the
        2026-11-26 rule. Nothing on macOS measures one yet, so it is only
        ever passed by a caller that has one.
        """
        size = BADGE_SIZE if line_h is None else max(BADGE_MIN_SIZE,
                                                     min(int(line_h), BADGE_SIZE))
        rect = badge_rect(text_box, size=size)
        # The size the box allows, not the size asked for: a one line field
        # is too short for a full badge and badge_rect shrinks it. Building
        # the window at the size asked for would put a 38 point window on a
        # rectangle that is 30, and the badge would still stick out of the
        # box it was shrunk to fit.
        size = rect.right - rect.left
        if self.window is None or size != self._size:
            self._destroy()
            self._build(size, rect)
        self._update_heat(count, checked)
        self.window.geometry("%dx%d+%d+%d" % (size, size, rect.left, rect.top))
        self.window.deiconify()
        # Everything below needs the NSWindow, and Tk does not create one
        # until it maps. The first attempt at this ran during construction
        # and found nothing on every CI round, so the ladder reported its
        # fallback rung on runs where the clearing itself was never tried.
        self._upgrade(rect)
        self.floated = (window.float_without_activating(self.window, rect)
                        or self.floated)
        self.native = "%s drawn-by=%s" % (
            window.describe_native(self.window, rect),
            "appkit" if self._view is not None else "tk")
        # What Tk believes, as opposed to what is on screen. When the two
        # disagree, which one is wrong is the whole question, so both are
        # reported rather than only the one we can see from in here.
        try:
            self.window.update_idletasks()
            self.placed = "%s mapped=%s viewable=%s" % (
                self.window.winfo_geometry(),
                self.window.winfo_ismapped(),
                self.window.winfo_viewable())
        except Exception as exc:
            self.placed = "could not be read: %s" % exc
        return rect

    def _upgrade(self, rect):
        """Ask AppKit for per pixel transparency, now that there is a window.

        On success the backgrounds have to move with it: a transparent window
        with an opaque Label painted over it is an opaque badge, which is the
        2026-11-28 lesson written down in platform_mac/window.py.
        """
        if self.prefer in ("alpha", "opaque") or self.transparency == "clear":
            return
        if not window.upgrade_to_clear(self.window, rect):
            return
        self.transparency = "clear"
        bg = window.badge_background("clear", BRAND_DARK)
        for widget in (self.window, self._label):
            if widget is None:
                continue
            try:
                widget.configure(bg=bg)
            except Exception:
                # A toolkit that will not take systemTransparent leaves the
                # badge on the rung it was built on, which still draws.
                self.transparency = "clear-but-painted-over"
                return
        # Tk draws nothing at all on a clear Aqua window, so AppKit draws the
        # mark from here on. See platform_mac/window.py.
        self._view = window.attach_badge_image(self.window, rect,
                                               _png(self._image))
        if self._view is None:
            self.transparency = "clear-but-undrawn"

    def hide(self):
        if self.window is not None:
            self.window.withdraw()

    def _update_heat(self, count, checked):
        """Only regenerate the image when the count or `checked` moved.
        Redrawing a PIL image every poll otherwise would be waste."""
        key = (count, checked)
        if key == self._heat:
            return
        image = badge_art.make_heat_badge_image(self._size, count, checked=checked)
        if image is None:
            return
        self._image = image
        # Whichever of the two is drawing. The Tk label is what the alpha and
        # opaque rungs show; the image view is what a cleared window shows.
        if self._label is not None and ImageTk is not None:
            self._photo = ImageTk.PhotoImage(image)
            self._label.config(image=self._photo)
        if self._view is not None:
            window.set_badge_image(self._view, _png(image))
        self._heat = key


def _png(image):
    """The badge as PNG bytes, alpha intact. AppKit takes an NSImage and PIL
    gives an Image, and this is the shortest honest bridge between them."""
    if image is None:
        return b""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def configure_art():
    """Point badge_art at this platform's assets and heat scale. Once, at
    startup, the same call main.py makes with its own two answers."""
    from platform_mac import paths
    badge_art.configure(asset_path=paths.asset_path, heat_color=heat_color)
