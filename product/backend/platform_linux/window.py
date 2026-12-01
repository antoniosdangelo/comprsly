"""Putting our own window exactly where we want it, and cutting it to shape.

Two jobs, and the second is the one with teeth.

Placing it
----------
Measured on an Ubuntu runner 2026-12-01: an overrideredirect Tk window asked
for 120x60 at (640, 420) landed there to the pixel, and nothing else on the
screen changed. So on X11 this is simply true, which is not something that
could be assumed: it is false on Wayland by design.

Shaping it
----------
The badge is a round mark. A square window with a dark background behind it
would sit on someone's editor like a sticker. The three platforms each solve
this differently and none of the answers carry over:

    Windows   a colour key: -transparentcolor, one colour becomes a hole
    macOS     a clear NSWindow and AppKit draws the mark into it
    X11       neither of those exists

What X11 has instead is the SHAPE extension, which takes a one bit mask and
makes everything outside it not part of the window at all: not drawn, not
clickable, not there. It needs no compositing manager, which matters because
a lot of lightweight desktops do not run one, and it gives a genuinely round
badge rather than a translucent square.

This talks to libXext directly through ctypes rather than adding python-xlib
for one call. The mask comes from the badge artwork's own alpha channel, so
nothing here assumes the badge is a circle or knows where the heat ring sits:
the same discipline the Mac's measurement uses.

The ladder, in order, with what the product does when a rung fails:

    shaped    SHAPE accepted the mask            a round badge
    opaque    no SHAPE, or it refused            a dark square, honest and
                                                 visible, and the smoke run
                                                 says which one happened

Nothing here raises; a window that cannot be shaped is a worse badge, not a
crash.
"""

import ctypes
import ctypes.util

BADGE_WINDOW_TITLE = "Comprsly badge"

# What the badge sits on when it could not be cut to shape. The same dark the
# Windows colour key uses, so a square badge is at least the right colour.
OPAQUE_BACKGROUND = "#0b0b0d"

_SHAPE = None          # the loaded libXext, False once we know there is none


def _libs():
    """(libX11, libXext) or (None, None). Loaded once, never raises."""
    global _SHAPE
    if _SHAPE is False:
        return None, None
    if _SHAPE is None:
        try:
            x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
            ext = ctypes.CDLL(ctypes.util.find_library("Xext"))
            # XCreatePixmapFromBitmapData returns a Pixmap (an XID), which is
            # pointer sized on the wire but a long here. Saying so stops
            # ctypes truncating it to int on 64 bit.
            # Every one of these returns a pointer or an XID, which is 64 bit
            # here and which ctypes truncates to a C int unless told.
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XDefaultRootWindow.restype = ctypes.c_ulong
            x11.XCreatePixmapFromBitmapData.restype = ctypes.c_ulong
            _SHAPE = (x11, ext)
        except Exception:
            _SHAPE = False
            return None, None
    return _SHAPE


def _bitmap_from_alpha(image, threshold=128):
    """The image's alpha channel as X bitmap data: one bit per pixel, rows
    padded to whole bytes, least significant bit leftmost.

    That bit order is X's, not Python's, and getting it backwards gives a
    badge that is a mirror of itself in bands of eight pixels, which is the
    sort of thing that looks like a driver bug.
    """
    alpha = image.convert("RGBA").split()[3]
    width, height = alpha.size
    stride = (width + 7) // 8
    data = bytearray(stride * height)
    pixels = alpha.load()
    for y in range(height):
        row = y * stride
        for x in range(width):
            if pixels[x, y] >= threshold:
                data[row + (x >> 3)] |= 1 << (x & 7)
    return bytes(data), width, height


def cut_to_shape(win, image):
    """Cut `win` down to where `image` is opaque. True when X accepted it."""
    x11, ext = _libs()
    if x11 is None or image is None:
        return False
    try:
        window_id = ctypes.c_ulong(win.winfo_id())
    except Exception:
        return False
    # A second connection to the same server. Window ids live in the server,
    # not in a connection, so a shape set from here applies to Tk's window;
    # Tk hands out no pointer to its own display.
    display = x11.XOpenDisplay(None)
    if not display:
        return False
    try:
        data, width, height = _bitmap_from_alpha(image)
        buffer = ctypes.create_string_buffer(data, len(data))
        root = x11.XDefaultRootWindow(display)
        mask = x11.XCreatePixmapFromBitmapData(
            display, ctypes.c_ulong(root), buffer,
            ctypes.c_uint(width), ctypes.c_uint(height),
            ctypes.c_ulong(1), ctypes.c_ulong(0), ctypes.c_uint(1))
        if not mask:
            return False
        # ShapeBounding = 0, ShapeSet = 0.
        ext.XShapeCombineMask(display, window_id, ctypes.c_int(0),
                              ctypes.c_int(0), ctypes.c_int(0),
                              ctypes.c_ulong(mask), ctypes.c_int(0))
        x11.XFreePixmap(display, ctypes.c_ulong(mask))
        x11.XFlush(display)
        return True
    except Exception:
        return False
    finally:
        x11.XCloseDisplay(display)


def make_badge_window_transparent(win, image, prefer=None):
    """Cut the badge to the shape of its artwork. Returns the rung reached.

    `prefer` forces a rung so the smoke run can measure each one on purpose,
    the same lever the Mac badge has. None means take the best available,
    which is what the product does.
    """
    if prefer == "opaque":
        return "opaque"
    return "shaped" if cut_to_shape(win, image) else "opaque"


def badge_background(rung, key=OPAQUE_BACKGROUND):
    """What to paint behind the mark, given the rung that was reached.

    Both answers are the same colour today: where the window is shaped, the
    background outside the mark is not part of the window at all, so its
    colour is never seen. It stays a function because the Windows and macOS
    layers have one and main_linux should not have to know which.
    """
    return key


def keep_on_top(win):
    """Ask the window manager to keep the badge above the text box."""
    try:
        win.attributes("-topmost", True)
        return True
    except Exception:
        return False


def describe_native(win):
    """What X thinks of this window, for the smoke report."""
    try:
        return "id=0x%x mapped=%s viewable=%s geometry=%s" % (
            win.winfo_id(), win.winfo_ismapped(), win.winfo_viewable(),
            win.winfo_geometry())
    except Exception as exc:
        return "could not ask: %s" % exc


def screen_work_area(x=0, y=0):
    """(left, top, right, bottom) of the screen holding (x, y).

    The whole screen, not the area left over after panels and docks: X has
    no portable way to ask, _NET_WORKAREA is advisory and several desktops
    do not set it. A badge inside a text box is never near the edge anyway,
    and the card clamps itself to the window it belongs to first.

    shortcut: whole screen rather than the work area, upgrade when a card
    is reported opening underneath a dock.
    """
    x11, _ext = _libs()
    if x11 is None:
        return None
    try:
        display = x11.XOpenDisplay(None)
        if not display:
            return None
        width = x11.XDisplayWidth(display, 0)
        height = x11.XDisplayHeight(display, 0)
        x11.XCloseDisplay(display)
    except Exception:
        return None
    if width <= 0 or height <= 0:
        return None
    return (0, 0, int(width), int(height))
