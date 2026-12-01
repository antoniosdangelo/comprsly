"""The badge on Linux: the same mark, in the same place, cut to shape by X.

Deliberately a separate file from mac_badge.py rather than a shared badge
with a platform seam, which is what was done for the review card. The reason
is the balance of what would be shared against what would have to be
generalised: the card is 1,450 lines of Antonio's design and four values of
platform, so sharing it saved a second design to keep in step. The badge is
a Tk window, and most of what mac_badge.py does beyond that is sequencing
AppKit, upgrading a window to a clear one after it maps and handing the
drawing to an NSImageView. None of that has a Linux counterpart, so sharing
would mean generalising machinery for one caller.

What IS shared, and is the part that matters, is everything a user can see:
the artwork comes from badge_art.py and the position from engine/geometry.py,
the same two modules Windows and macOS use. So the badge looks the same and
sits in the same place on all three, and what differs is only how a window is
made see-through.

If a fourth platform ever arrives, share this the way the card was shared.
Two is not yet a pattern.
"""

import os
import tkinter as tk

import badge_art
from engine.geometry import _pane_bottom_row, dock_right
from platform_linux import window

try:
    from PIL import ImageTk
except Exception:          # pragma: no cover - a build without Pillow
    ImageTk = None

BRAND_DARK = window.OPAQUE_BACKGROUND
BRAND_PRIMARY = "#6471db"
BADGE_SIZE = 38            # pixels: X11 has no points, unlike macOS
BADGE_INSET = 11
BADGE_HEAT_MAX = 6


def badge_rect(text_box, size=BADGE_SIZE, inset=BADGE_INSET):
    """Where the badge goes for a text box at (left, top, right, bottom).

    The bottom row of the box, docked right. Antonio asked for that rule by
    name on 2026-11-25 after the badge was reported three times for moving
    around while he typed, and both halves of it are the shared engine's, so
    this is the same answer Windows and macOS give for the same rectangle.
    """
    left, _top, right, bottom = text_box
    row = _pane_bottom_row(left, right, bottom, size)
    return dock_right(row, size, inset)


def heat_color(count):
    from engine.geometry import _heat_color
    return _heat_color(count, BADGE_HEAT_MAX)


def configure_art():
    """Point badge_art at this platform's assets and heat scale.

    Once, at startup, the same call main.py and main_mac.py each make with
    their own two answers. Without it badge_art has no idea where the png
    lives and quietly returns None, and the badge falls back to drawing the
    letter C: a badge that looks broken rather than one that fails.
    """
    from platform_linux import paths
    badge_art.configure(asset_path=paths.asset_path, heat_color=heat_color)


class LinuxBadge:
    """The badge window. Built on first show, then kept, moved and hidden.

    Rebuilt rather than resized when the size changes, for the same reason
    the other two are: the image is baked at one size and the label would
    keep the old one.
    """

    def __init__(self, root, on_click=None, transparency=None):
        self.root = root
        self.on_click = on_click
        # Forced only by the smoke run, through COMPRSLY_BADGE_TRANSPARENCY,
        # so one CI run can measure both rungs. None means take the best,
        # which is what the product does.
        self.prefer = transparency or os.environ.get(
            "COMPRSLY_BADGE_TRANSPARENCY") or None
        self.transparency = None   # the rung actually reached
        self.topmost = None
        self.window = None
        self.native = None
        self._photo = None         # must stay referenced: Tk drops images it
        self._label = None         # cannot see a reference to
        self._size = None
        self._heat = None

    def _build(self, size, rect, count, checked):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        try:
            win.title(window.BADGE_WINDOW_TITLE)
        except Exception:
            pass
        # Placed before it is ever mapped rather than built and moved: a
        # badge that appears in the wrong place for one frame is a flicker
        # users notice, and X honours the geometry of an unmapped window.
        win.geometry("%dx%d+%d+%d" % (size, size, rect.left, rect.top))

        image = badge_art.make_heat_badge_image(size, count, checked=checked)
        self.transparency = window.make_badge_window_transparent(
            win, image, prefer=self.prefer)
        bg = window.badge_background(self.transparency, BRAND_DARK)
        win.configure(bg=bg)
        self.topmost = window.keep_on_top(win)

        if image is not None and ImageTk is not None:
            self._photo = ImageTk.PhotoImage(image)
            label = tk.Label(win, image=self._photo, bg=bg, borderwidth=0,
                             highlightthickness=0, cursor="hand2")
        else:
            # The same fallback the other two have: a glyph rather than no
            # badge, if Pillow or the asset is missing from the build.
            label = tk.Label(win, text="C", bg=bg, fg=BRAND_PRIMARY,
                             font=("DejaVu Sans", int(size * 0.5), "bold"),
                             borderwidth=0, highlightthickness=0,
                             cursor="hand2")
        label.pack()
        if self.on_click is not None:
            # Bound on the window alone, not on the window AND the label.
            # Tk runs a widget's bindings and then its toplevel's, so
            # binding both means one click on the mark calls back twice, and
            # the second call arrives while the card from the first is still
            # opening. Measured here on 2026-12-01: two calls, one click.
            # The window is the right one of the two because it catches a
            # click anywhere in the badge, label or not.
            win.bind("<ButtonRelease-1>", lambda _e: self.on_click())

        self.window = win
        self._label = label
        self._size = size
        self._heat = (count, checked)

    def show(self, text_box, count, checked=True):
        """Put the badge on this text box, building it the first time."""
        rect = badge_rect(text_box)
        size = rect.right - rect.left
        if self.window is not None and self._size != size:
            self.destroy()
        if self.window is None:
            self._build(size, rect, count, checked)
        else:
            self._repaint(size, count, checked)
            self.window.geometry("%dx%d+%d+%d" % (size, size, rect.left, rect.top))
            self.window.deiconify()
        self.native = window.describe_native(self.window)
        return rect

    def _repaint(self, size, count, checked):
        """Swap the artwork when the count changes, and nothing otherwise."""
        if self._heat == (count, checked):
            return
        image = badge_art.make_heat_badge_image(size, count, checked=checked)
        if image is not None and ImageTk is not None:
            self._photo = ImageTk.PhotoImage(image)
            self._label.configure(image=self._photo)
            # The hole in the window is cut from the artwork, so new artwork
            # means a new hole. Skipping this leaves the old shape over the
            # new mark, which reads as the badge being clipped.
            if self.transparency == "shaped":
                window.cut_to_shape(self.window, image)
        self._heat = (count, checked)

    def hide(self):
        if self.window is not None:
            try:
                self.window.withdraw()
            except Exception:
                pass

    def destroy(self):
        if self.window is not None:
            try:
                self.window.destroy()
            except Exception:
                pass
        self.window = self._label = self._photo = None
        self._size = self._heat = None
