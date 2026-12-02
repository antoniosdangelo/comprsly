"""Where things go on screen, and what colour the badge is.

Arithmetic on rectangles and numbers. No OS call, no window handle, no toolkit,
so this is identical on macOS and it is the easiest part of the app to test.

Two functions take values that used to be read from module constants in
main.py. That is deliberate: those constants are DPI scaled, and DPI is an
operating system concept, so the numbers belong to the platform layer and the
maths belongs here. The platform passes them in.

_pane_bottom_row carries the most history in this file. The terminal badge was
reported three times for moving around, and the first two attempts anchored it
to the caret's line, which moves. Read its docstring before changing it.
"""

import colorsys


class _SimpleRect:
    def __init__(self, left, top, right, bottom):
        self.left, self.top, self.right, self.bottom = left, top, right, bottom


# Terminal badge rule (2026-11-25, Antonio, by name): on every terminal the
# badge sits at the RIGHT END OF THE INPUT LINE, inside the pane, and never on
# top of typed text. Measured from the live log first: in VS Code the focused
# control is the 11 px wide caret, and _position_for treats anything under
# 100 px wide as "dock just LEFT of it", so the badge rode on top of the text
# the user had just typed. _vscode_terminal_pane_rect existed for exactly this
# and was never called.
#
# REWRITTEN 2026-11-26 after Antonio's screenshot. Putting the badge on the
# caret's own line and then checking whether text had reached it was the wrong
# shape of fix: the badge is 38 px and a terminal line is 17, so it bled a line
# up and a line down whatever column it was in, and it sat on a word on the
# line above. Both of that day's screenshots are that, not a column error.
#
# The row ONE LINE BELOW the caret is the input box's bottom border. In every
# CLI that draws a box you type on the last line, so that row is decoration and
# can never hold text. Aim there and the collision question stops existing:
# nothing to detect, nothing to dodge, nothing to get wrong by a few pixels. It
# is a fixed offset from the caret rather than a check that flips, so the badge
# also stops hopping, which is the other half of what he reported.
#
# The badge is drawn at the line's own height (see PersistentBadge._size) so it
# fits that row exactly.
def _pane_bottom_row(left, right, pane_bottom, line_h):
    """The last row of the terminal pane, docked right.

    REWRITTEN AGAIN 2026-11-26, third attempt, and this time against the only
    complaint Antonio has actually repeated: "why can't it just stay in one
    place", and "can it sit below the terminal lines".

    The first two attempts both tied the badge to the CARET's line, once
    directly and once one row below it. Both move, because the caret moves:
    every wrap, every newline, every time the input box grows, the badge jumps
    with it. Dropping a row made it collide less, it did not make it hold
    still, so it never addressed what he was asking for.

    The pane's own bottom row does not move while you type. The input box
    grows upward from it, the caret travels around above it, and this row
    stays exactly where it is for as long as the window is that size. It is
    also below every line of input, which is literally what he asked for, and
    the one row no typed text ever reaches, so the collision question stays
    closed.

    The only thing that lives on this row is the CLI's own status line, which
    is short and left aligned, so the right end of it is empty.
    """
    return _SimpleRect(left, pane_bottom - line_h, right, pane_bottom)


# Below this a badge stops reading as the logo and gets fiddly to click.
# The same floor main.py uses for a terminal row (MIN_SIZE there).
BADGE_MIN_SIZE = 13

# What is left above and below a badge that has had to shrink to fit a short
# box, so it never sits on either edge. See badge_in_box.
SHORT_BOX_MARGIN = 2


def badge_in_box(box, size, inset, min_size=BADGE_MIN_SIZE,
                 margin=SHORT_BOX_MARGIN):
    """Where a square badge goes inside a text box at (left, top, right, bottom).

    The rule, which is Antonio's from 2026-11-25: the bottom right corner of
    the box, `inset` in from the right and from the bottom. On a box tall
    enough for that, this is exactly the corner, as before.

    A box can be too short for it, and a one line field nearly always is: a
    38 point badge with an 11 point gap above and below needs 60, and a
    search field is about 34. The old rule placed the badge anyway, so it
    stuck out of the top of the box, 15 points on a 34 point field, and the
    vertical gap added on 2026-12-01 made that 11 points worse, because it
    lifted the badge. Measured, not argued: an audit of this file found it.

    So on a short box the badge is centred top to bottom and, if it still
    does not fit, it shrinks to the box less a small margin, never below
    `min_size`. Windows already shrinks its badge to fit a terminal row for
    the same reason (main.py, _size_for_rect).

    The two rules meet at the threshold: one point below it, the centred
    badge sits within a point of where the corner rule would put it, so a
    box growing as you type does not make the badge jump.

    shortcut: a box shorter than `min_size` plus the margin gets a badge that
    pokes out by a point or two rather than one too small to read or click.
    The same trade main.py makes for terminals. Upgrade only if someone
    reports a badge on a field that small.
    """
    left, top, right, bottom = box
    height = bottom - top
    if height >= size + 2 * inset:
        gap = inset
    else:
        size = max(min_size, min(size, height - 2 * margin))
        gap = (height - size) // 2
    right_edge = right - inset
    bottom_edge = bottom - gap
    return _SimpleRect(right_edge - size, bottom_edge - size,
                       right_edge, bottom_edge)


def _heat_color(count, heat_max):
    """Green (clean) -> red (lots to fix), through yellow/orange. Uses HSV
    hue 120deg->0deg so it passes through natural yellow/orange rather than
    the muddy brown a straight green->red RGB blend would give."""
    t = min(count / heat_max, 1.0) if heat_max > 0 else 0.0
    hue = (120.0 - 120.0 * t) / 360.0  # 120=green, 0=red
    r, g, b = colorsys.hsv_to_rgb(hue, 0.85, 0.88)
    return (int(r * 255), int(g * 255), int(b * 255), 255)


def _badge_inset_for(app_label, base_inset, overrides):
    """Distance from the box's right edge to the badge's right edge.

    One source of truth, because two places need the same number: _position_for
    puts the badge there, and _terminal_badge_rect has to know which column it
    landed in to keep typed text out from under it. Those two drifted apart on
    the first pass (the terminal one left the override out) and let Claude Code
    type about seven characters under its own badge.
    """
    return base_inset + overrides.get(app_label, 0)


# --- where a window fits ----------------------------------------------------
# These three moved out of main.py on 2026-11-28, when the review card did.
# They are the arithmetic half of three functions whose other half is a Windows
# API call: "which screen is this on" and "which window is at this point" are
# operating system questions, so the platform answers those and passes the
# rectangles in. Every rectangle here is (left, top, right, bottom) measured
# from the top left of the screen, which is what both the Win32 and the
# Accessibility APIs give, and may be None when the platform could not say.


def fit_on_one_screen(x, y, width, height, area):
    """Nudge a window rect so it sits entirely on ONE screen.

    Real bug Antonio screenshotted 2026-07-21: the review card opened across
    the seam between his two monitors, half on each. Besides looking broken,
    it makes "which screen is this on" genuinely undefined, which is what made
    the per-screen sizing look like it was picking sizes at random. Keeping the
    card wholly on one screen removes both problems at once.

    `area` is that screen's usable rect, which on Windows excludes the taskbar
    and on macOS the menu bar and the Dock.
    """
    if area is None:
        return x, y
    left, top, right, bottom = area
    if width <= right - left:
        x = max(left, min(x, right - width))
    else:
        x = left
    if height <= bottom - top:
        y = max(top, min(y, bottom - height))
    else:
        y = top
    return x, y


def fit_within_window_and_screen(x, y, width, height, area, host):
    """Like fit_on_one_screen, but also never past the host application window.

    Real bug found live 2026-07-25 (screenshot: the card floating dead centre,
    straddling two snapped windows side by side): the badge and card only ever
    clamped to the screen's full work area, never to the bounds of the app
    window they are meant to sit inside. In a half and half snapped layout the
    screen is much wider than either window, so a card anchored near the badge
    in a half width browser still had room by the screen's maths and spilled
    across the seam into a completely different app.

    Falls back to the screen only clamp when `host` is None, which is the same
    fallback discipline the rest of the positioning code uses.
    """
    mx, my = fit_on_one_screen(x, y, width, height, area)
    if host is None:
        return mx, my
    wleft, wtop, wright, wbottom = host
    if width <= wright - wleft:
        mx = max(wleft, min(mx, wright - width))
    else:
        mx = wleft
    if height <= wbottom - wtop:
        my = max(wtop, min(my, wbottom - height))
    else:
        my = wtop
    return mx, my


def card_corner(badge_left, badge_size, card_width, bounds):
    """Which corner of the review card the badge nests at: "left" or "right".

    "left" means the badge sits at the card's own left corner, so the card's
    body extends RIGHT from the badge. That is the default.

    Real bug found live 2026-07-25 (Antonio, screenshot: the card covering real
    message text): this used to default the other way, copied from the old
    outside left badge design without re-deriving it. With the badge docked
    INSIDE the box at its own right edge, the box's content, the text actually
    being read, sits to the badge's LEFT. Growing the card further left covers
    exactly that content every time, not just on an edge case. Growing right
    moves into whatever is to the right of the box, almost always empty margin.

    Measured from the badge's CENTRE, because that is the point the card is
    positioned from. Using the badge's edge instead over-estimated the room by
    half a badge, which put the card right at the margin where the clamp above
    then has to pull it away from the badge and visually detach it.
    """
    if bounds is None:
        return "left"
    left, _top, right, _bottom = bounds
    centre = badge_left + badge_size / 2
    room_left = centre - left
    room_right = right - centre
    if room_right >= card_width:
        return "left"
    if room_left >= card_width:
        return "right"
    return "left" if room_right >= room_left else "right"
