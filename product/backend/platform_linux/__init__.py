"""The Linux half of the platform seam described in PLATFORM.md.

Unlike the macOS layer when it was written, this one starts from measurements
rather than from documentation. `product/tools/linux_probe.py` ran on an
Ubuntu runner on 2026-12-01 and established, before any of this existed:

    the accessibility bus answers          Atspi loads, the desktop is there
    the focused text box is findable       a GTK 3 TextView in another process
    its text is readable                   character for character
    its rectangle is in SCREEN coordinates  (301, 220) for a window put at
                                            (300, 200), the 20 being the
                                            title bar openbox drew
    the text can be written back            EditableText accepted it
    our own window lands where we ask       100% of the pixels we asked for,
                                            and nothing else on screen moved

So the questions this package answers are known to be answerable. What is not
known is how real applications behave, which is a different thing from
whether the API works.

Everything here is import safe on Windows: python3-gi is optional, and when
it is missing the module still imports and `available()` returns False. That
is what lets the logic be tested on the machine this was written on.

Wayland
-------
Not supported, and not a gap that can be closed. A Wayland client cannot
place its own window at screen coordinates: that is a decision of the
protocol, taken partly because a borderless window positioned over a password
prompt is an attack, and Comprsly's badge is a borderless window positioned
over someone else's text box. On a Wayland session this layer reports that it
cannot work rather than drawing the badge somewhere wrong.
"""

AVAILABLE = None


def available():
    """True when the accessibility bindings are importable."""
    global AVAILABLE
    if AVAILABLE is None:
        try:
            import gi

            gi.require_version("Atspi", "2.0")
            from gi.repository import Atspi  # noqa: F401

            AVAILABLE = True
        except Exception:
            AVAILABLE = False
    return AVAILABLE


def session_type():
    """'x11', 'wayland', or None when there is no graphical session.

    Read from the environment rather than asked of a library, because this
    has to be answerable before anything is loaded and because it is what
    decides whether the product can run at all.
    """
    import os

    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if os.environ.get("DISPLAY"):
        return "x11"
    kind = (os.environ.get("XDG_SESSION_TYPE") or "").lower()
    return kind or None
