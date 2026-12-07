"""Reading the text box the user is typing in, through AT-SPI.

The same questions platform_mac/accessibility.py answers, in the same shapes,
so main_linux can be read beside main_mac and the differences are the real
ones rather than spelling.

Every call here names its interface class: Atspi.Text.get_text(box, ...)
rather than box.get_text(...). The object the interface accessors hand back
is still an Atspi.Accessible, so an unqualified name resolves on Accessible,
where get_text is the old accessor for the interface itself and takes no
arguments. The first probe run died on exactly that, with
"Atspi.Accessible.get_text() takes exactly 1 argument (3 given)". It is not
a style preference, it is the difference between reading someone's text and
a TypeError.

Nothing here raises. A desktop is a moving target: windows close between the
question and the answer, and an application that was focused a moment ago may
be gone. Every function answers None rather than throwing, which is how the
Windows and macOS layers behave too.
"""

import platform_linux

# ATSPI_STATE_FOCUSED, by name rather than by number.
_FOCUSED = None
_SCREEN = None

# Roles that hold text somebody might be writing a prompt into. AT-SPI role
# names, which are lowercase words with spaces, unlike the Mac's AX names.
TEXT_ROLES = {
    "text",
    "entry",
    "paragraph",
    "document text",
    "terminal",
    "document frame",
    "password text",
}

# How deep to walk before deciding the tree is a loop rather than a window.
MAX_DEPTH = 14


def _atspi():
    """The Atspi module with the bus started, or None."""
    if not platform_linux.available():
        return None
    global _FOCUSED, _SCREEN
    import gi

    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi

    if _FOCUSED is None:
        try:
            Atspi.init()
        except Exception:
            return None
        _FOCUSED = Atspi.StateType.FOCUSED
        _SCREEN = Atspi.CoordType.SCREEN
    return Atspi


def interfaces(element):
    """What this element can do, as a sorted list of names.

    Worth having beyond diagnosis: "Text" missing means we are looking at
    the wrong thing, which is a different problem from a call that failed.
    """
    Atspi = _atspi()
    if Atspi is None or element is None:
        return []
    try:
        return sorted(Atspi.Accessible.get_interfaces(element))
    except Exception:
        return []


def focused_element(trace=None):
    """The focused thing with text in it, anywhere on the desktop, or None.

    Asked rather than listened for, the same way Windows and macOS ask: the
    watch loop wants to know what is focused at a moment of its choosing,
    not to be told at a moment of the desktop's choosing.

    shortcut: this walks the tree. AT-SPI's Collection interface can ask the
    same question in one call and the probe saw it offered; walk first,
    measure, and upgrade if a real desktop is slow.
    """
    Atspi = _atspi()
    if Atspi is None:
        return None
    try:
        desktop = Atspi.get_desktop(0)
        count = desktop.get_child_count()
    except Exception:
        return None
    for i in range(count):
        try:
            app = desktop.get_child_at_index(i)
        except Exception:
            continue
        if app is None:
            continue
        found = _walk(Atspi, app, 0)
        if found is not None:
            if trace is not None:
                trace.append("focused in %r" % _name(app))
            return found
    if trace is not None:
        trace.append("nothing focused with text, across %d apps" % count)
    return None


def _walk(Atspi, node, depth):
    if depth > MAX_DEPTH:
        return None
    try:
        if Atspi.Accessible.get_text_iface(node) is not None:
            states = Atspi.Accessible.get_state_set(node)
            if states.contains(_FOCUSED):
                return node
        count = Atspi.Accessible.get_child_count(node)
    except Exception:
        return None
    for i in range(count):
        try:
            child = Atspi.Accessible.get_child_at_index(node, i)
        except Exception:
            continue
        if child is None:
            continue
        found = _walk(Atspi, child, depth + 1)
        if found is not None:
            return found
    return None


def _name(node):
    try:
        return node.get_name()
    except Exception:
        return None


def element_role(element):
    """The role name, e.g. 'text' or 'entry', or None."""
    Atspi = _atspi()
    if Atspi is None or element is None:
        return None
    try:
        return Atspi.Accessible.get_role_name(element)
    except Exception:
        return None


def element_rect(element):
    """(left, top, right, bottom) on screen, or None.

    Measured on the runner: a window placed at (300, 200) reported its text
    box at (301, 220), the difference being the title bar the window manager
    drew. These are real screen coordinates, which is the thing that had to
    be true for a badge to be placeable at all.
    """
    Atspi = _atspi()
    if Atspi is None or element is None:
        return None
    try:
        extents = Atspi.Component.get_extents(element, _SCREEN)
    except Exception:
        return None
    if extents is None or extents.width <= 0 or extents.height <= 0:
        return None
    return (extents.x, extents.y, extents.x + extents.width, extents.y + extents.height)


def read_text(element):
    """Everything in the box, or None."""
    Atspi = _atspi()
    if Atspi is None or element is None:
        return None
    try:
        return Atspi.Text.get_text(element, 0, -1)  # -1 is "to the end"
    except Exception:
        return None


def write_text(element, new_text):
    """Replace the box's contents. Returns how it was done, or None.

    One way, unlike macOS, which needs a clipboard fallback because its
    accessibility write is refused by some applications. AT-SPI either
    accepts the write or does not, and the caller is told which.
    """
    Atspi = _atspi()
    if Atspi is None or element is None or new_text is None:
        return None
    try:
        if Atspi.Accessible.get_editable_text_iface(element) is None:
            return None
        Atspi.EditableText.set_text_contents(element, new_text)
    except Exception:
        return None
    # Believe the box, not the return value: set_text_contents reports that
    # it was asked, not that it worked.
    return "accessibility" if read_text(element) == new_text else None


# What AT-SPI calls a top level window. The card stays inside the window it
# belongs to, not merely inside the screen, which is the side by side bug
# Windows hit on 2026-07-25.
WINDOW_ROLES = {"frame", "window", "dialog", "application"}


def window_rect_at(x, y):
    """(left, top, right, bottom) of the window under this point, or None.

    The Linux answer to main.py's _host_window_rect, which is WindowFromPoint
    plus GetAncestor on Windows and AXUIElementCopyElementAtPosition on a
    Mac. AT-SPI has no "what is at this point" that works across every
    application, so this asks each application for its own top level windows
    and takes the first whose rectangle contains the point.

    shortcut: first match rather than topmost. AT-SPI does not order
    applications by stacking, so two overlapping windows at the same point
    are a coin toss. Upgrade when a card is reported opening against the
    wrong window; it would need the X stacking order to do better.
    """
    Atspi = _atspi()
    if Atspi is None:
        return None
    try:
        desktop = Atspi.get_desktop(0)
        apps = desktop.get_child_count()
    except Exception:
        return None
    for i in range(apps):
        try:
            app = desktop.get_child_at_index(i)
            if app is None:
                continue
            for j in range(Atspi.Accessible.get_child_count(app)):
                frame = Atspi.Accessible.get_child_at_index(app, j)
                if frame is None:
                    continue
                if Atspi.Accessible.get_role_name(frame) not in WINDOW_ROLES:
                    continue
                rect = element_rect(frame)
                if rect and rect[0] <= x < rect[2] and rect[1] <= y < rect[3]:
                    return rect
        except Exception:
            continue
    return None


def element_window_rect(element):
    """The rectangle of the window `element` lives in, or None.

    Walks up rather than searching by point, so it cannot pick the wrong
    window when two overlap.
    """
    Atspi = _atspi()
    if Atspi is None or element is None:
        return None
    node = element
    for _ in range(MAX_DEPTH):
        try:
            if Atspi.Accessible.get_role_name(node) in WINDOW_ROLES:
                return element_rect(node)
            node = Atspi.Accessible.get_parent(node)
        except Exception:
            return None
        if node is None:
            return None
    return None


def is_editable(element):
    """True for a box you can type in. A page, a link or a terminal has text
    and can hold focus too, but nothing can be written back to it."""
    Atspi = _atspi()
    try:
        return Atspi.Accessible.get_state_set(element).contains(Atspi.StateType.EDITABLE)
    except Exception:
        return False


def window_title(element):
    """Title of the window `element` lives in, or ''."""
    Atspi = _atspi()
    node = element
    for _ in range(MAX_DEPTH):
        if Atspi is None or node is None:
            return ""
        try:
            if Atspi.Accessible.get_role_name(node) in WINDOW_ROLES:
                return _name(node) or ""
            node = Atspi.Accessible.get_parent(node)
        except Exception:
            return ""
    return ""


def focused_pid(trace=None):
    """The process id behind the focused element, or None."""
    Atspi = _atspi()
    element = focused_element(trace)
    if Atspi is None or element is None:
        return None
    try:
        return int(Atspi.Accessible.get_process_id(element))
    except Exception:
        return None


def frontmost(trace=None):
    """(pid, name, name) for the application holding the focused text box.

    The Mac returns (pid, bundle id, display name) and nothing on Linux
    corresponds to a bundle id, so the name is given twice rather than
    inventing a second identifier. Callers that want a window title should
    ask for one, not read it out of here.
    """
    Atspi = _atspi()
    element = focused_element(trace)
    if Atspi is None or element is None:
        return None
    try:
        app = Atspi.Accessible.get_application(element)
        name = _name(app) or "unknown"
        pid = int(Atspi.Accessible.get_process_id(element))
    except Exception:
        return None
    return (pid, name, name)
