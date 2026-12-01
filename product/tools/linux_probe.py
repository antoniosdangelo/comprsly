"""Can Linux do the two things Comprsly needs. Nothing else.

No product code exists for Linux yet and none is written here on purpose.
Before anyone writes a badge, a window layer or an AppImage, two questions
have to be answered on a real machine, because every answer to them so far is
a guess:

    1. Can we read the text box the user is typing in, and where it is on
       screen, through AT-SPI?
    2. Can we put our own window exactly where we want it, and does it really
       land there?

If the first is no, Comprsly cannot see anything to correct. If the second is
no, it has nothing to point at. Either one makes the rest pointless, so this
asks both and stops.

How it checks, and why it is believable
---------------------------------------
It launches a small GTK window of its own, in another process, at a position
it chose, with text it wrote. So the truth is known before AT-SPI is asked,
and every answer is compared against it rather than merely printed. A probe
that prints a rectangle proves nothing; a probe that says "I put it at 300,200
and AT-SPI said 300,200" proves something.

What it cannot answer
---------------------
**Wayland.** A GitHub runner has no GNOME session, so everything here runs on
X11 under Xvfb. That is not a gap in the probe, it is the shape of the
problem: on Wayland a client cannot place its own window at screen
coordinates at all, by design, and one of the reasons given is that a
borderless window positioned over a password prompt is an attack. Comprsly's
badge is a borderless window positioned over someone else's text box. So the
Wayland answer is already known and it is no; what this run decides is
whether X11 works, which is the half that can be shipped.

**Real applications.** The window here is GTK 3. Electron, Qt and Java apps
each publish their accessibility tree differently, and VS Code is an Electron
app that needs a flag before it publishes one at all. That is a separate
question and a later one.

    python3 linux_probe.py --out <directory>

Run with the system python3, not a pip one: python3-gi is a distribution
package and a virtualenv will not see it.
"""

import argparse
import io
import os
import subprocess
import sys
import time

PASS, BLOCKED, FAILED, UNKNOWN = "PASS", "BLOCKED", "FAILED", "UNKNOWN"

# Where the GTK window is told to go, and what is typed into it. Both are
# arbitrary; what matters is that they are known here before anything is
# asked of AT-SPI.
WINDOW_AT = (300, 200)
WINDOW_SIZE = (520, 240)
TYPED = "i think we should fix teh readme and and move on"

# How far out an answer may be before it is wrong rather than imprecise. A
# window manager adds a title bar, so the text box inside the window is
# legitimately lower than the window's own top left; 120 pixels is generous
# enough to allow decoration and tight enough that a window-relative answer
# (which would be near 0,0) cannot pass.
SLACK = 120


class Report(object):
    """Verdicts and notes, printed as they happen and saved at the end."""

    def __init__(self):
        self.lines = []
        self.worst = PASS

    def note(self, text=""):
        print(text, flush=True)
        self.lines.append(text)

    def section(self, title):
        self.note()
        self.note("=" * 70)
        self.note(title)
        self.note("=" * 70)

    def verdict(self, what, state, why):
        order = [PASS, UNKNOWN, BLOCKED, FAILED]
        if order.index(state) > order.index(self.worst):
            self.worst = state
        self.note("  [%s] %s: %s" % (state, what, why))

    def save(self, path):
        # The verdict goes IN the file, not only in the log: the artifact is
        # what somebody reads a week later, and a report that does not say
        # how it ended makes them go looking.
        self.note()
        self.note("worst verdict: %s" % self.worst)
        io.open(path, "w", encoding="utf-8", newline="\n").write(
            "\n".join(self.lines) + "\n")
        print("wrote %s" % path, flush=True)


def run(command, timeout=20):
    """A shell command's output, or None. Never raises: this is a probe."""
    try:
        out = subprocess.run(command, shell=True, capture_output=True,
                             text=True, timeout=timeout)
        return (out.stdout or out.stderr or "").strip()
    except Exception as exc:
        return "could not run: %s" % exc


# --- the window we will ask about ------------------------------------------
# A separate process on purpose. Reading a text box inside our own process
# would answer an easier question than the product has to answer.

GTK_APP = r'''
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

TYPED = %(typed)r

window = Gtk.Window(title="Comprsly probe target")
window.set_default_size(%(w)d, %(h)d)
window.get_accessible().set_name("Comprsly probe target")
view = Gtk.TextView()
view.get_buffer().set_text(TYPED)
view.get_accessible().set_name("probe text box")
window.add(view)
window.connect("destroy", Gtk.main_quit)
window.show_all()
window.move(%(x)d, %(y)d)      # X11 honours this; Wayland would not
view.grab_focus()
# Moving before the window is mapped is advisory, so ask again once it is.
GLib.timeout_add(400, lambda: (window.move(%(x)d, %(y)d), view.grab_focus(),
                               print("ready", flush=True), False)[-1])
Gtk.main()
'''


def start_target(report):
    """Launch the GTK window and wait for it to say it is up."""
    source = GTK_APP % {"typed": TYPED, "x": WINDOW_AT[0], "y": WINDOW_AT[1],
                        "w": WINDOW_SIZE[0], "h": WINDOW_SIZE[1]}
    proc = subprocess.Popen([sys.executable, "-c", source],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)
    deadline = time.time() + 20
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line:
            break
        report.note("    target says: %s" % line.rstrip())
        if line.startswith("ready"):
            time.sleep(1.0)        # let the window manager finish with it
            return proc
    return None


# --- what AT-SPI says about it ---------------------------------------------

def atspi():
    """The Atspi module, or None with the reason."""
    try:
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
        Atspi.init()
        return Atspi, None
    except Exception as exc:
        return None, str(exc)


# Every interface call below names its interface class: Atspi.Text.get_text(
# box, ...) rather than box.get_text(...). Run 1 died on exactly that, with
# "Atspi.Accessible.get_text() takes exactly 1 argument (3 given)". The object
# get_text_iface() hands back is still an Atspi.Accessible, so an unqualified
# method name resolves on Accessible, where get_text is the old accessor for
# the interface itself and takes nothing. Naming the class is not style here,
# it is the difference between reading someone's text and a TypeError.


def interfaces_of(Atspi, node):
    """What this thing can do, for the report. If Text is missing from this
    list the approach is wrong, not the call."""
    try:
        return sorted(Atspi.Accessible.get_interfaces(node))
    except Exception as exc:
        return ["could not ask: %s" % exc]


def focused_text_box(Atspi):
    """The focused thing with text in it, found the way the product would.

    Walks the desktop rather than listening for a focus event, because the
    product asks "what is focused now" at a moment of its choosing (every
    0.7 seconds on the other two platforms) rather than waiting to be told.
    """
    desktop = Atspi.get_desktop(0)
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        if app is None:
            continue
        found = _walk(Atspi, app, 0)
        if found is not None:
            return found, app.get_name()
    return None, None


def _walk(Atspi, node, depth):
    if depth > 12:                 # a tree this deep is a loop, not a window
        return None
    try:
        states = node.get_state_set()
        has_text = node.get_text_iface() is not None
        if has_text and states.contains(Atspi.StateType.FOCUSED):
            return node
        for i in range(node.get_child_count()):
            child = node.get_child_at_index(i)
            if child is None:
                continue
            found = _walk(Atspi, child, depth + 1)
            if found is not None:
                return found
    except Exception:
        return None
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    r = Report()
    try:
        return probe(r, args)
    except Exception:
        # Run 1 died on a TypeError and took the report with it, so
        # everything it had already measured was lost and the artifact held
        # nothing. A probe whose job is to report has to report even when it
        # is the thing that broke.
        import traceback
        r.verdict("the probe itself ran", FAILED,
                  "it crashed partway, traceback below")
        for line in traceback.format_exc().splitlines():
            r.note("    %s" % line)
        return 1
    finally:
        r.save(os.path.join(args.out, "linux-probe.txt"))


def probe(r, args):
    r.section("1. The machine this ran on")
    r.note("  " + (run("lsb_release -ds") or "unknown distribution"))
    r.note("  kernel: %s" % run("uname -r"))
    r.note("  python: %s" % sys.version.split()[0])
    r.note("  DISPLAY=%r  WAYLAND_DISPLAY=%r  XDG_SESSION_TYPE=%r"
           % (os.environ.get("DISPLAY"), os.environ.get("WAYLAND_DISPLAY"),
              os.environ.get("XDG_SESSION_TYPE")))
    r.note("  session bus: %r" % os.environ.get("DBUS_SESSION_BUS_ADDRESS"))
    r.note("  screen: %s" % run("xdpyinfo | grep dimensions"))
    r.note()
    r.note("  This is X11 under Xvfb. A runner has no GNOME session, so")
    r.note("  Wayland is not what is being measured here, and cannot be.")

    r.section("2. AT-SPI is reachable at all")
    Atspi, why = atspi()
    if Atspi is None:
        r.verdict("the accessibility bus answers", FAILED,
                  "Atspi would not load: %s" % why)
        return 1
    r.verdict("the accessibility bus answers", PASS,
              "Atspi loaded and the desktop has %d application(s)"
              % Atspi.get_desktop(0).get_child_count())

    r.section("3. A real window, in another process, at a known place")
    r.note("  put at %s, sized %s, holding %d characters"
           % (WINDOW_AT, WINDOW_SIZE, len(TYPED)))
    target = start_target(r)
    if target is None:
        r.verdict("the target window opens", FAILED,
                  "the GTK window never reported itself ready")
        return 1
    r.verdict("the target window opens", PASS, "GTK 3, in its own process")

    try:
        r.section("4. Can Comprsly see what is being typed")
        box, app_name = focused_text_box(Atspi)
        if box is None:
            r.verdict("the focused text box is found", FAILED,
                      "nothing in the tree is both focused and has text; "
                      "either accessibility is off in the toolkit or the "
                      "window never took focus")
            return 1
        role = box.get_role_name()
        r.verdict("the focused text box is found", PASS,
                  "a %s in %r" % (role, app_name))

        r.note("  it offers: %s" % ", ".join(interfaces_of(Atspi, box)))
        read = Atspi.Text.get_text(box, 0, -1)      # -1 is "to the end"
        r.note("  it reads: %r" % read)
        r.verdict("its text is readable",
                  PASS if read == TYPED else FAILED,
                  "character for character what was typed into it" if read == TYPED
                  else "expected %r" % TYPED)

        r.section("5. Does it know where it is on screen")
        extents = Atspi.Component.get_extents(box, Atspi.CoordType.SCREEN)
        got = (extents.x, extents.y, extents.width, extents.height)
        r.note("  AT-SPI says the box is at %s" % (got,))
        r.note("  the window was put at %s" % (WINDOW_AT,))
        off_by = (abs(got[0] - WINDOW_AT[0]), abs(got[1] - WINDOW_AT[1]))
        r.note("  out by %s, allowed %d for window decoration" % (off_by, SLACK))
        if got[2] <= 0 or got[3] <= 0:
            r.verdict("the box has a real rectangle", FAILED,
                      "it reports no size, so there is nowhere to draw")
        elif got[0] == 0 and got[1] == 0:
            r.verdict("the box has a real rectangle", FAILED,
                      "it reports 0,0, which is what a toolkit answers when "
                      "it knows its own window but not the screen")
        elif max(off_by) > SLACK:
            r.verdict("the box has a real rectangle", FAILED,
                      "out by %s, too far to be decoration: these are not "
                      "screen coordinates" % (off_by,))
        else:
            r.verdict("the box has a real rectangle", PASS,
                      "%dx%d at %d,%d, which is where the window was put"
                      % (got[2], got[3], got[0], got[1]))

        r.section("6. Can Comprsly write the correction back")
        editable = Atspi.Accessible.get_editable_text_iface(box)
        if editable is None:
            r.verdict("the text can be replaced", FAILED,
                      "no editable text interface, so Apply would have "
                      "nothing to write through")
        else:
            fixed = "I think we should fix the readme and move on"
            ok = Atspi.EditableText.set_text_contents(box, fixed)
            back = Atspi.Text.get_text(box, 0, -1)
            r.verdict("the text can be replaced",
                      PASS if back == fixed else FAILED,
                      "the box now holds what was written to it"
                      if back == fixed
                      else "set_text_contents returned %s and the box holds "
                           "%r" % (ok, back))
    finally:
        target.terminate()

    r.section("7. Can we put our own window where we want it")
    r.note("  The other half of the question. A badge that cannot be placed")
    r.note("  on the text box is not a badge. Measured in a screenshot")
    r.note("  rather than asked of the toolkit, because a window can report")
    r.note("  itself at a position it is not drawn at: that exact thing")
    r.note("  happened twice on the Mac.")
    r.note()
    placed = place_a_window(r, args.out)
    r.verdict("our own window lands where we ask", *placed)

    r.section("8. What this run does not cover")
    r.note("  [NOT COVERED] Wayland: a runner has no GNOME session, and a")
    r.note("                client cannot place a window there anyway")
    r.note("  [NOT COVERED] Electron, Qt and Java apps: each publishes its")
    r.note("                tree differently, and VS Code needs a flag")
    r.note("  [NOT COVERED] a real desktop, a real user, and a window")
    r.note("                manager anyone actually runs")

    return 0 if r.worst in (PASS, UNKNOWN) else 1


def place_a_window(report, out):
    """Draw a Tk window at a chosen spot and look for it in a screenshot."""
    at, size = (640, 420), (120, 60)
    before = os.path.join(out, "before.png")
    after = os.path.join(out, "after.png")
    shot = "import -window root %s"
    report.note("  asking for a %dx%d window at %s" % (size + (at,)))
    if "could not run" in (run(shot % before) or ""):
        return BLOCKED, "imagemagick could not take a screenshot"

    code = ("import tkinter as tk\n"
            "w = tk.Tk()\n"
            "w.overrideredirect(True)\n"
            "w.geometry('%dx%d+%d+%d')\n"
            "w.configure(bg='#6471db')\n"
            "w.update()\n"
            "print(w.winfo_rootx(), w.winfo_rooty(), flush=True)\n"
            "w.after(6000, w.destroy)\n"
            "w.mainloop()\n" % (size[0], size[1], at[0], at[1]))
    proc = subprocess.Popen([sys.executable, "-c", code],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)
    said = (proc.stdout.readline() or "").strip()
    report.note("    tk says it is at: %s" % (said or "nothing"))
    time.sleep(1.5)
    run(shot % after)
    proc.terminate()

    try:
        from PIL import Image, ImageChops
    except Exception as exc:
        return BLOCKED, "no Pillow to compare the screenshots: %s" % exc
    try:
        with Image.open(before) as a, Image.open(after) as b:
            box = (at[0], at[1], at[0] + size[0], at[1] + size[1])
            gap = ImageChops.difference(a.crop(box).convert("RGB"),
                                        b.crop(box).convert("RGB"))
            changed = sum(1 for p in gap.getdata() if max(p) > 24)
            share = 100.0 * changed / float(size[0] * size[1])
            whole = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
            where = whole.getbbox()
    except Exception as exc:
        return BLOCKED, "could not compare the screenshots: %s" % exc

    report.note("    %.1f%% of that rectangle changed" % share)
    report.note("    everything that changed on screen sits inside %s" % (where,))
    if share < 50:
        return FAILED, ("only %.1f%% of where we asked for a window actually "
                        "changed, so it was drawn somewhere else or not at "
                        "all" % share)
    return PASS, ("%.1f%% of the rectangle we asked for is now our window"
                  % share)


if __name__ == "__main__":
    sys.exit(main())
