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

_SHAPE = None  # the loaded libraries, False once we know there are none

# Xlib's default error handler calls exit(). Not raises, not returns: exits.
# So a protocol error in here takes Comprsly with it, which is what happened
# on 2026-12-01: the badge asked to be cut to shape, X answered BadWindow,
# and the app was gone before it could say where it had drawn anything. A
# worse badge is acceptable, a dead app is not.
#
# So the shape work runs with our own handler installed, which records the
# error instead of exiting, and puts the previous one back afterwards. The
# handler is process wide and Tk installs its own, which is why it is
# borrowed for as short a time as possible and always given back.
_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
_errors = []


def _record(_display, _event):
    _errors.append(1)
    return 0


_SWALLOW = _HANDLER(_record)  # kept referenced, or ctypes frees it


def _libs():
    """(libX11, libXext) or (None, None). Loaded once, never raises."""
    global _SHAPE
    if _SHAPE is False:
        return None, None
    if _SHAPE is None:
        try:
            x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
            ext = ctypes.CDLL(ctypes.util.find_library("Xext"))
            # Every argument and result spelled out. ctypes passes an
            # unspelled Python int as a C int, so a Display * is truncated
            # to 32 bits on the way in and the call lands on nothing: the
            # first Linux test job died with a segmentation fault rather
            # than an error, which is the signature of precisely that.
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
            x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            x11.XDefaultRootWindow.restype = ctypes.c_ulong
            x11.XCreatePixmapFromBitmapData.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_char_p,
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.c_uint,
            ]
            x11.XCreatePixmapFromBitmapData.restype = ctypes.c_ulong
            x11.XFreePixmap.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            # Taken and given back as a plain pointer, so the previous
            # handler can be restored whatever it was.
            x11.XSetErrorHandler.argtypes = [ctypes.c_void_p]
            x11.XSetErrorHandler.restype = ctypes.c_void_p
            x11.XDisplayWidth.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XDisplayHeight.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XQueryTree.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
                ctypes.POINTER(ctypes.c_uint),
            ]
            x11.XFree.argtypes = [ctypes.c_void_p]
            ext.XShapeQueryExtension.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
            ]
            ext.XShapeCombineMask.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_ulong,
                ctypes.c_int,
            ]
            _SHAPE = (x11, ext)
        except Exception:
            _SHAPE = False
            return None, None
    return _SHAPE


def _window_id(win):
    """The outermost X window Tk made for this toplevel, or 0.

    Two different corrections live here, both learned from a failed run.

    The flush: winfo_id() answers out of Tk's own bookkeeping, and Tk buffers
    its requests, so the window can exist for Tk and not yet for the server.
    Another connection asking about it then gets BadWindow, which is what the
    first Linux run died on. update_idletasks() makes Tk create the window
    and flush, and is the half of update() that does not process events, so
    it cannot reenter the application.

    The frame: Tk wraps each toplevel in a window of its own, and winfo_id()
    is the INNER one. Shaping the inner window is accepted by X, reports
    success and does nothing anybody can see, because the wrapper around it
    is still a full square and still paints. That is exactly what the second
    run measured: "transparency: shaped" and corners that changed 100%. The
    badge is always overrideredirect, so no window manager has reparented it
    and wm_frame() is Tk's own wrapper rather than somebody else's frame,
    which makes it ours to cut.
    """
    try:
        win.update_idletasks()
        inner = int(win.winfo_id())
    except Exception:
        return 0
    try:
        frame = win.wm_frame()
        outer = int(frame, 16) if frame else 0
    except Exception:
        outer = 0
    return outer or inner


def shape_available():
    """Does this X server offer the SHAPE extension at all.

    Asked for the report rather than for the product, which finds out by
    trying. Worth printing, because "the badge came out square" has two very
    different causes and only one of them is a bug: a server without SHAPE
    gives a square badge and there is nothing to fix, while a server with it
    giving a square badge means we cut the wrong window.
    """
    x11, ext = _libs()
    if x11 is None:
        return None
    display = x11.XOpenDisplay(None)
    if not display:
        return None
    previous = x11.XSetErrorHandler(ctypes.cast(_SWALLOW, ctypes.c_void_p))
    try:
        event, error = ctypes.c_int(0), ctypes.c_int(0)
        return bool(ext.XShapeQueryExtension(display, ctypes.byref(event), ctypes.byref(error)))
    except Exception:
        return None
    finally:
        if previous:
            x11.XSetErrorHandler(previous)
        x11.XCloseDisplay(display)


def _outermost(x11, display, window_id):
    """The window actually on screen, walking up from Tk's inner one.

    Tk puts a wrapper around a toplevel and does not admit to it: winfo_id
    is the inner window and wm_frame answers with the same id on X11, so
    neither names the thing a user sees. Measured on the runner 2026-12-01,
    after shaping what those two reported: the mark came out correctly cut,
    and behind it sat a 38x38 square of Tk's default grey, which is the
    wrapper painting its own background around a shaped child.

    So the question is asked of X instead of of Tk: climb parents until the
    next one up is the root, and cut that. A window's bounding shape clips
    its children, so cutting the outermost cuts everything inside it.
    """
    root = ctypes.c_ulong(0)
    parent = ctypes.c_ulong(0)
    children = ctypes.POINTER(ctypes.c_ulong)()
    count = ctypes.c_uint(0)
    current = window_id
    for _ in range(8):  # a desktop is not nested this deep
        if not x11.XQueryTree(
            display,
            current,
            ctypes.byref(root),
            ctypes.byref(parent),
            ctypes.byref(children),
            ctypes.byref(count),
        ):
            return current
        if children:
            x11.XFree(children)
        if not parent.value or parent.value == root.value:
            return current
        current = parent.value
    return current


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
    """Cut `win` down to where `image` is opaque. True when X accepted it.

    Never raises, and never lets X end the process.
    """
    x11, ext = _libs()
    if x11 is None or image is None:
        return False
    window_id = _window_id(win)
    if not window_id:
        return False
    try:
        data, width, height = _bitmap_from_alpha(image)
    except Exception:
        return False

    # A second connection to the same server. Window ids live in the server,
    # not in a connection, so a shape set from here applies to Tk's window;
    # Tk hands out no pointer to its own display.
    display = x11.XOpenDisplay(None)
    if not display:
        return False
    previous = x11.XSetErrorHandler(ctypes.cast(_SWALLOW, ctypes.c_void_p))
    del _errors[:]
    mask = 0
    try:
        event, error = ctypes.c_int(0), ctypes.c_int(0)
        if not ext.XShapeQueryExtension(display, ctypes.byref(event), ctypes.byref(error)):
            return False  # an X server without SHAPE
        buffer = ctypes.create_string_buffer(data, len(data))
        root = x11.XDefaultRootWindow(display)
        mask = x11.XCreatePixmapFromBitmapData(display, root, buffer, width, height, 1, 0, 1)
        if not mask:
            return False
        # ShapeBounding = 0, ShapeSet = 0. On the outermost window, because
        # a shape on an inner one is cut correctly and hidden behind the
        # wrapper's own background: see _outermost.
        ext.XShapeCombineMask(display, _outermost(x11, display, window_id), 0, 0, 0, mask, 0)
        # Synchronous on purpose. An asynchronous protocol error surfaces
        # later, in the middle of something else, and the caller would have
        # been told the badge was shaped when it was not.
        x11.XSync(display, 0)
        return not _errors
    except Exception:
        return False
    finally:
        if mask:
            try:
                x11.XFreePixmap(display, mask)
                x11.XSync(display, 0)
            except Exception:
                pass
        if previous:
            x11.XSetErrorHandler(previous)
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
    """What X thinks of this window, for the smoke report.

    Both ids, because the difference between them is a whole class of bug:
    a shape applied to the inner one is accepted and invisible.
    """
    try:
        frame = win.wm_frame()
    except Exception:
        frame = "?"
    try:
        return "inner=0x%x frame=%s mapped=%s viewable=%s geometry=%s" % (
            win.winfo_id(),
            frame,
            win.winfo_ismapped(),
            win.winfo_viewable(),
            win.winfo_geometry(),
        )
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
