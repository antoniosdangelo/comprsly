# The Linux UI: what carries over, and what cannot

Written after `product/tools/linux_probe.py` ran on an Ubuntu 26.04 runner on
2026-12-01. Everything stated as measured here was measured there, not read
in a manual, and the report is kept as the build artifact of that run.

## The one thing that genuinely cannot work

**Wayland.** A Wayland client cannot place its own window at screen
coordinates. This is not missing yet, it is refused on purpose: `xdg-shell`
has no way to express it, and one of the stated reasons is that a borderless
window positioned over a password prompt is an attack. Comprsly's badge is a
borderless window positioned over someone else's text box, so the objection
describes the product exactly.

So Linux support means **X11 sessions**. GNOME has defaulted to Wayland since
22.04, which makes this a much smaller promise than "Linux" sounds like, and
it should be said that way on the site rather than discovered by a user.

`platform_linux.session_type()` answers this before anything is drawn, and
`main_linux.py --check` says it in plain words with the fix: log in with an
X11 session. The badge is never drawn in a place of the compositor's choosing
and left for the user to puzzle over.

## What was measured, and what it means

| Question | Answer |
|---|---|
| Does the accessibility bus answer | Yes, AT-SPI loads and the desktop is there |
| Can the focused text box be found | Yes, a GTK 3 TextView in another process |
| Is its text readable | Yes, character for character |
| **Is its rectangle in screen coordinates** | **Yes**: (301, 220) for a window put at (300, 200), the 20 being the title bar |
| Can the text be written back | Yes, through `EditableText` |
| Does our own window land where we ask | Yes, 100% of the pixels, and nothing else on screen moved |

The fourth row is the one the product stands on. A toolkit that answered in
window coordinates would have reported 0,0, which looks like a real number
and would have sent the badge to the corner of the screen. It answers in
screen coordinates, so the badge has somewhere to go.

## Three differences from the other two platforms

**Transparency.** Windows punches a hole with a colour key and macOS draws
into a clear window. X11 has neither. What it has is the SHAPE extension,
which takes a one bit mask and makes everything outside it not part of the
window at all: not drawn, not clickable, not there. That is better than both,
because it needs no compositing manager, and plenty of lightweight desktops
do not run one. `platform_linux/window.py` talks to libXext through ctypes
rather than adding python-xlib for one call, and builds the mask from the
badge artwork's own alpha, so nothing assumes the badge is a circle.

The ladder is two rungs, `shaped` then `opaque`, and the smoke run measures
both on purpose so one run says what each looks like. A square badge is
reported as BLOCKED rather than passing quietly: it is usable, and it is not
the badge Antonio approved.

**No spell checker.** Deliberate, and the same state the Mac was in for
months. The engine's own 75 entry override table still runs, so "teh" is
corrected on Linux today and "accomodate" is not. Hunspell through enchant is
the obvious answer when anybody asks for it.

**One way to write text back.** macOS needs a clipboard fallback because some
applications refuse an accessibility write. AT-SPI either accepts it or does
not, and the caller is told which, so there is no second path to maintain.

## Why the badge is its own file and the card is shared

`review_card.py` is shared between all platforms because it is 1,450 lines of
Antonio's design and four values of platform, so a second copy would be a
second design to keep in step. `linux_badge.py` is separate from
`mac_badge.py` because most of what the Mac badge does beyond making a Tk
window is sequencing AppKit: upgrading a window to a clear one after it maps,
handing the drawing to an NSImageView. None of that has a Linux counterpart,
so sharing would mean generalising machinery for one caller.

What is shared is everything a user can see: the artwork comes from
`badge_art.py` and the position from `engine/geometry.py`, the same two
modules Windows and macOS use, and a test pins that the Mac and Linux badges
land on the same rectangle for the same text box.

If a third badge ever appears, share it the way the card was shared. Two is
not yet a pattern.

## One bug this found in the badge, which macOS still has

Binding the click handler to both the window and the label makes Tk run two
bindings for one click: the widget's, then its toplevel's. Measured here on
2026-12-01, one click produced two calls. On Linux the handler is bound to
the window alone. `mac_badge.py` still binds both, where the second card
opens on top of the first; it is latent rather than harmless and belongs in
a macOS branch rather than this one.

## The review card

Shared, not rewritten: `review_card.py` is the same 1,450 lines Windows has
shown since July. `linux_card.py` answers the questions it asks and draws
none of it. Four of those answers differ from the other two platforms:

| | Windows | macOS | Linux |
|---|---|---|---|
| the ring around the badge | punched with a colour key | plain corner | plain corner |
| buttons | real, colour kept | painted by hand, Aqua eats the colour | real, colour kept |
| sizes | design pixels | points, 560 becomes 373 | design pixels |
| not taking the keyboard | WS_EX_NOACTIVATE | non-activating panel | overrideredirect |

The ring could in principle be cut with SHAPE, the way the badge is, but the
card is a rounded rectangle with a bite out of one corner rather than a mark
on a square, and that is not worth the complication until somebody misses it.

Apply writes to the element the card was opened on rather than to whatever
has the caret by then, which is the same decision macOS made for the same
reason: the user may have clicked elsewhere. Unlike macOS there is no
clipboard fallback to maintain, because AT-SPI either accepts the write or
says no.

## What is not covered yet

- The local model, so the card shows step one alone, as Windows does with
  the AI switched off.
- Electron, Qt and Java applications. Each publishes its accessibility tree
  differently and VS Code needs `--force-renderer-accessibility` before it
  publishes one at all. GTK is the easy case, so a pass there is a floor.
- A real desktop, a real user, and a window manager anybody actually runs.
  CI is Xvfb and openbox.
