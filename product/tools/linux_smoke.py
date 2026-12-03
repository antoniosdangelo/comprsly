"""Drive Comprsly on a Linux machine and measure what happened.

The Linux twin of mac_smoke.py, and the same discipline: what the app says
about itself is evidence, never the verdict. The badge is measured in a
screenshot, because a window that reports itself mapped at the right
rectangle while drawing nothing at all is not a hypothetical, it happened
twice on the Mac.

    python3 linux_smoke.py --out <directory>

What it does, in order:

    1. writes down the machine: distribution, session, screen
    2. opens a GTK window with a sentence full of mistakes in it, in another
       process, at a position this script chose
    3. runs main_linux.py --check against that window and reads the answer
    4. runs main_linux.py --badge-once, which draws the REAL badge, and
       measures the badge in a screenshot
    5. asks whether the badge is round or square, by looking at its corners
    6. measures the other rung of the transparency ladder on purpose, so one
       run says what both look like
    7. writes linux-smoke.txt with a verdict per capability

Self contained, like mac_smoke.py beside it. It would be tidier to share the
target window and the verdict machinery with linux_probe.py, but the probe
answers one question once and can be deleted the day it stops being
interesting, while this runs on every pull request. A standing tool should
not import a disposable one.

What it does not cover: Wayland, which cannot run here and could not place a
badge if it did; and real applications, which each publish their
accessibility tree differently.
"""

import argparse
import io
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "backend"))

PASS, BLOCKED, FAILED, UNKNOWN = "PASS", "BLOCKED", "FAILED", "UNKNOWN"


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
        # The verdict goes in the file, not only in the log: the artifact is
        # what somebody reads a week later.
        self.note()
        self.note("worst verdict: %s" % self.worst)
        io.open(path, "w", encoding="utf-8", newline="\n").write(
            "\n".join(self.lines) + "\n")
        print("wrote %s" % path, flush=True)


def run(command, timeout=20):
    """A shell command's output, or the reason there is none."""
    try:
        out = subprocess.run(command, shell=True, capture_output=True,
                             text=True, timeout=timeout)
        return (out.stdout or out.stderr or "").strip()
    except Exception as exc:
        return "could not run: %s" % exc


# The window this run measures against: another process, a position we chose
# and text we wrote, so every answer is checked against a known truth rather
# than against itself.
GTK_APP = r'''
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

window = Gtk.Window(title="Comprsly smoke target")
window.set_default_size(%(w)d, %(h)d)
view = Gtk.TextView()
view.get_buffer().set_text(%(typed)r)
view.get_accessible().set_name("smoke text box")
window.add(view)
window.connect("destroy", Gtk.main_quit)
window.show_all()
window.move(%(x)d, %(y)d)
view.grab_focus()
GLib.timeout_add(400, lambda: (window.move(%(x)d, %(y)d), view.grab_focus(),
                               print("ready", flush=True), False)[-1])
Gtk.main()
'''


def start_target(report):
    """Launch the GTK window and wait for it to say it is up."""
    source = GTK_APP % {"typed": TYPED, "x": WINDOW_AT[0], "y": WINDOW_AT[1],
                        "w": WINDOW_SIZE[0], "h": WINDOW_SIZE[1]}
    proc = subprocess.Popen(["/usr/bin/python3", "-c", source],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)
    deadline = time.time() + 20
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line:
            break
        report.note("    target says: %s" % line.rstrip())
        if line.startswith("ready"):
            time.sleep(1.0)          # let the window manager finish with it
            return proc
    return None

# A sentence with mistakes a dictionary is not needed for, since Linux has no
# spell checker yet: a doubled word and a typo the engine's own override
# table knows. If this ever stops producing fixes the badge has nothing to
# count and the run is vacuous, so section 3 checks it.
TYPED = "i think we should fix teh readme and and move on, if that makes sense"

# Where the target window goes. Chosen, not discovered, so the badge's own
# position can be checked against arithmetic rather than against itself.
WINDOW_AT = (260, 180)
WINDOW_SIZE = (620, 300)


def shot(path):
    """A screenshot of the whole screen. True when there is one."""
    run("import -window root %s" % path)
    return os.path.exists(path)


def changed(before, after, box, threshold=24):
    """What share of one rectangle really changed between two screenshots.

    A share, not an average: the Mac taught that averaging a mostly pale
    thing against a mostly pale background hides it completely. Measured
    there, a card that was plainly on screen moved the average 5.5 against a
    noise line of 6 and the run called it undrawn.
    """
    from PIL import Image, ImageChops
    with Image.open(before) as a, Image.open(after) as b:
        pa, pb = a.crop(box).convert("RGB"), b.crop(box).convert("RGB")
        if not pa.width or not pa.height:
            return 0.0
        gap = ImageChops.difference(pa, pb).convert("L")
        hit = sum(1 for v in gap.getdata() if v > threshold)
        return 100.0 * hit / float(pa.width * pa.height)


def classify_badge_drawn(share, floor=40.0):
    """Is the badge really on screen, or did only the app think so."""
    if share is None:
        return BLOCKED, "no screenshot to measure the badge in"
    if share < floor:
        return FAILED, ("only %.1f%% of where the app said it drew the badge "
                        "actually changed, so it is somewhere else or "
                        "nowhere" % share)
    return PASS, "%.1f%% of the badge's own rectangle is now the badge" % share


def classify_shape(corner, centre, rung):
    """Round or square, asked of the pixels rather than of the window.

    A shaped window leaves its corners alone, because they are not part of
    the window at all: not drawn, not clickable, not there. A square badge
    changes them along with everything else. That difference is the whole
    point of the X SHAPE extension, so it is what gets measured.
    """
    if corner is None or centre is None:
        return BLOCKED, "nothing to measure the corners in"
    if centre < 40.0:
        return FAILED, ("the middle of the badge barely changed (%.1f%%), so "
                        "there is no badge to call round or square" % centre)
    if rung == "shaped" and corner > 10.0:
        return FAILED, ("the window says it was cut to shape but its corners "
                        "changed %.1f%%, so it is drawing a square" % corner)
    if rung == "shaped":
        return PASS, ("round: the middle changed %.1f%% and the corners "
                      "%.1f%%, which is the mark without its box"
                      % (centre, corner))
    return BLOCKED, ("square, as the %r rung means: the middle changed %.1f%% "
                     "and so did the corners, %.1f%%. Visible and usable, "
                     "but not the badge Antonio approved"
                     % (rung, centre, corner))


# How far the badge on screen may sit from the artwork the product draws,
# averaged over the pixels the artwork makes solid. Measured 2026-12-01 on a
# run where Pillow's Tk bridge was missing and the badge quietly drew the
# letter C instead of the mark: 71.7. A badge that really is the artwork is
# near zero, differing only where antialiasing met a different background.
BADGE_IS_THE_MARK = 30.0


def classify_mark(out, box, count):
    """Is the badge the product's own artwork, or the fallback letter.

    The badge falls back to drawing a C in text when Pillow's Tk bridge is
    missing, which on Debian is a separate package. That fallback is the
    right behaviour and the wrong picture, and every other measurement in
    this run passes while it is happening: the shape is cut from the
    artwork's alpha either way, so a fallback badge is still round, still
    the right size, still in the right place. Only the picture differs, so
    only the picture can catch it.
    """
    try:
        from PIL import Image, ImageChops, ImageStat
        import badge_art, linux_badge
        linux_badge.configure_art()
        art = badge_art.make_heat_badge_image(box[2] - box[0], count,
                                              checked=True)
        if art is None:
            return BLOCKED, "the artwork is missing from this checkout"
        with Image.open(os.path.join(out, "badge-drawn.png")) as shot:
            drawn = shot.convert("RGB").crop(box)
        solid = art.convert("RGBA").split()[3].point(
            lambda v: 255 if v > 200 else 0)
        gap = ImageChops.difference(art.convert("RGB"), drawn)
        off = sum(ImageStat.Stat(gap, solid).mean) / 3.0
    except Exception as exc:
        return BLOCKED, "could not compare the badge with the artwork: %s" % exc
    if off > BADGE_IS_THE_MARK:
        return FAILED, ("the badge on screen is %.1f away from the artwork, "
                        "so it is drawing the fallback letter rather than "
                        "the mark. Pillow's Tk bridge is probably missing: "
                        "python3-pil.imagetk" % off)
    return PASS, ("it is the product's own artwork, %.1f away from the "
                  "picture badge_art draws" % off)


# How much of the card's own rectangle has to change before the card is
# really there. Far lower than the badge's floor, and for a reason worth
# writing down: the badge is a solid mark that fills its rectangle, while the
# card is mostly pale background drawn over a mostly pale text box, so most
# of its pixels are the same colour as what they replaced. Only its text,
# borders and buttons differ.
#
# Measured: 30.1% for a card that was photographed, read and clicked, and
# 0.0% for nothing at all. The Mac's card measures 3.2% over a TextEdit
# window, which is why a floor near the badge's would be wrong on both.
CARD_IS_DRAWN = 5.0


def classify_card(share, anywhere=None, floor=CARD_IS_DRAWN):
    """Is the card really on screen, or did only the app think so.

    `anywhere` is how much of the WHOLE screen changed, and it separates two
    failures that look identical in the rectangle alone. A card drawn in the
    wrong place leaves the rest of the screen busy; a run that photographed
    the wrong moment leaves the screen byte for byte the same, and that is
    this run's fault rather than the product's. Measured 2026-12-01, when
    the app's output sat in a pipe buffer until it had already exited and
    the report blamed the card for it.
    """
    if share is None:
        return BLOCKED, "no screenshot to measure the card in"
    if anywhere is not None and anywhere <= 0.0:
        return BLOCKED, ("nothing anywhere on the screen changed between the "
                         "two photographs, so this run caught the wrong "
                         "moment rather than the card failing to draw")
    if share < floor:
        return FAILED, ("only %.1f%% of the card's own rectangle changed, so "
                        "it is somewhere else or nowhere" % share)
    return PASS, "the card is on screen: %.1f%% of its rectangle changed" % share


def classify_button(geometry, point):
    """Is the Apply button the app reported actually on the card it drew.

    Measured on Windows before any of this: with idle tasks alone, Tk
    answers 1x1 at +0+0 for a button inside a fixed width holder, so a
    position printed too early sends the click to the corner of the screen.
    Clicking somewhere nobody asked for is also the one thing in here that
    could do something unrelated, so an impossible position stops the click
    rather than being clicked anyway.
    """
    if point is None:
        return FAILED, "the app never printed an Apply button position"
    if geometry is None:
        return FAILED, "no card geometry to check the button against"
    x, y = point
    left, top, width, height = geometry
    if not (left <= x <= left + width and top <= y <= top + height):
        return FAILED, ("the Apply button is at (%d, %d), outside the card "
                        "at %s" % (x, y, geometry))
    return PASS, "the Apply button is at (%d, %d), inside the card" % (x, y)


def parse_geometry(text):
    """Tk's WxH+X+Y into (left, top, width, height), or None."""
    try:
        size, x, y = text.split("+")
        w, h = size.split("x")
        return (int(x), int(y), int(w), int(h))
    except Exception:
        return None


def said(lines, prefix):
    """The value the app printed after `prefix`, or None."""
    for line in lines:
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return None


def run_badge(out, label, prefer=None):
    """Run --badge-once over the target window and measure the screen."""
    before = os.path.join(out, "%s-before.png" % label)
    after = os.path.join(out, "%s-drawn.png" % label)
    shot(before)
    env = dict(os.environ)
    if prefer:
        env["COMPRSLY_BADGE_TRANSPARENCY"] = prefer
    proc = subprocess.Popen(APP + ["--badge-once", "--seconds", "5"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=env)
    time.sleep(3.0)          # it is up by now; the badge draws immediately
    shot(after)
    try:
        out_text = proc.communicate(timeout=30)[0] or ""
    except subprocess.TimeoutExpired:
        proc.kill()
        out_text = ""
    return [l.rstrip() for l in out_text.splitlines()], before, after


# What gets launched: the source by default, or the packaged download with
# --app, which is the only way to know the file users get really works.
APP = ["/usr/bin/python3", "-u", os.path.join(os.path.dirname(HERE), "backend", "main_linux.py")]


def main():
    global APP
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=".")
    parser.add_argument("--app", help="run this packaged binary instead of the source")
    args = parser.parse_args()
    if args.app:
        APP = [os.path.abspath(args.app)]
    os.makedirs(args.out, exist_ok=True)
    r = Report()
    try:
        return smoke(r, args)
    except Exception:
        import traceback
        r.verdict("the smoke run itself ran", FAILED, "it crashed partway")
        for line in traceback.format_exc().splitlines():
            r.note("    %s" % line)
        return 1
    finally:
        r.save(os.path.join(args.out, "linux-smoke.txt"))


def smoke(r, args):
    out = args.out
    r.section("1. The machine this ran on")
    r.note("  " + (run("lsb_release -ds") or "unknown distribution"))
    r.note("  python: %s" % sys.version.split()[0])
    r.note("  DISPLAY=%r  WAYLAND_DISPLAY=%r"
           % (os.environ.get("DISPLAY"), os.environ.get("WAYLAND_DISPLAY")))
    r.note("  screen: %s" % run("xdpyinfo | grep dimensions"))
    # Printed because "the badge came out square" has two causes and only
    # one of them is a bug. Asked of the X server twice, once through the
    # product's own code and once through a tool that knows nothing about
    # it, so a disagreement between them is visible rather than assumed
    # away.
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "backend"))
    from platform_linux import window as linux_window
    r.note("  SHAPE, asked by the product: %s" % linux_window.shape_available())
    r.note("  SHAPE, asked by xdpyinfo   : %s"
           % ("yes" if "SHAPE" in (run("xdpyinfo -queryExtensions | grep -i shape")
                                   or "") else "no"))

    r.section("2. A text box with mistakes in it")
    target = start_target(r)
    if target is None:
        r.verdict("the target window opens", FAILED, "it never came up")
        return 1
    r.verdict("the target window opens", PASS,
              "GTK 3 at %s, holding %d characters" % (WINDOW_AT, len(TYPED)))

    try:
        r.section("3. What the rules make of it")
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "backend"))
        import suggestion_engine
        found = suggestion_engine.analyze_in_its_own_language(
            TYPED)["suggestions"]
        for s in found:
            r.note("    %-26s %r -> %r"
                   % (s["label"], s["original"], s["replacement"]))
        r.verdict("the rules find the mistakes",
                  PASS if found else FAILED,
                  "%d fix(es), so the badge has something to count"
                  % len(found))

        r.section("4. What Comprsly says about this machine")
        checked = run(" ".join(APP + ["--check"]), timeout=60)
        for line in (checked or "").splitlines():
            r.note("    %s" % line)
        r.verdict("--check finds the focused box",
                  PASS if "Accessibility works" in (checked or "") else FAILED,
                  "it read the box and found somewhere to put the badge"
                  if "Accessibility works" in (checked or "")
                  else "it could not, see above")

        r.section("5. The real badge, drawn by the app and then measured")
        lines, before, after = run_badge(out, "badge")
        r.note()
        for line in lines:
            r.note("    %s" % line)
        drawn = said(lines, "badge drawn at:")
        rung = said(lines, "transparency:")
        if drawn is None:
            r.verdict("the badge is drawn", FAILED,
                      "the app never said where it put the badge")
            return 1
        at, size = drawn.split()
        left, top = (int(n) for n in at.split(","))
        width, height = (int(n) for n in size.split("x"))
        box = (left, top, left + width, top + height)
        share = changed(before, after, box)
        r.verdict("the badge is drawn", *classify_badge_drawn(share))

        r.section("6. Round, or a square with a mark on it")
        edge = max(4, width // 5)
        corner = changed(before, after, (left, top, left + edge, top + edge))
        middle = changed(before, after,
                         (left + edge, top + edge,
                          left + width - edge, top + height - edge))
        r.note("  the top left corner changed %.1f%%" % corner)
        r.note("  the middle changed %.1f%%" % middle)
        r.verdict("the badge is the mark, not a box",
                  *classify_shape(corner, middle, rung))
        r.verdict("the badge is the real artwork",
                  *classify_mark(out, box, len(found)))

        r.section("7. The other rung, measured on purpose")
        r.note("  Forced, so one run says what both look like. A machine")
        r.note("  whose X server has no SHAPE extension gets this one.")
        lines, before2, after2 = run_badge(out, "opaque", prefer="opaque")
        rung2 = said(lines, "transparency:")
        drawn2 = said(lines, "badge drawn at:")
        if drawn2 is None:
            r.verdict("the fallback rung still draws a badge", FAILED,
                      "forcing the fallback stopped the badge entirely")
        else:
            at2, size2 = drawn2.split()
            l2, t2 = (int(n) for n in at2.split(","))
            w2, h2 = (int(n) for n in size2.split("x"))
            share2 = changed(before2, after2, (l2, t2, l2 + w2, t2 + h2))
            r.note("  rung: %s, %.1f%% of its rectangle changed" % (rung2, share2))
            r.verdict("the fallback rung still draws a badge",
                      PASS if share2 >= 40.0 else FAILED,
                      "a square badge is still a badge somebody can click"
                      if share2 >= 40.0
                      else "forcing the fallback drew %.1f%%" % share2)
        r.section("8. The real review card, and a click on its own Apply button")
        r.note("  The card is review_card.py, the same class Windows has shown")
        r.note("  since July. Linux answers a handful of questions for it and")
        r.note("  draws none of it, so what is in the screenshot is the")
        r.note("  product's card rather than something written to look like it.")
        # The target has to still be there. The first run of this section
        # was placed after the window was torn down, and the report said
        # "no focused text box to open a card on", which reads as the
        # product failing rather than as the run shooting its own foot.
        if target.poll() is not None:
            r.verdict("the target window is still open", FAILED,
                      "it exited before the card could be opened, so this "
                      "section measured nothing about the card")
            return 1
        before = os.path.join(out, "card-before.png")
        after = os.path.join(out, "card-open.png")
        shot(before)
        # -u, and the reason is worth a sentence. Python block buffers
        # stdout when it is a pipe rather than a terminal, so the app's
        # lines sat in its buffer until it exited thirty seconds later.
        # This section waits to READ the card's position before
        # photographing the screen, so it was photographing a card that had
        # already gone: two byte identical screenshots and a verdict of
        # "0.0% of the card's rectangle changed", which reads as the card
        # never being drawn. Measured 2026-12-01.
        proc = subprocess.Popen(APP + ["--card-once", "--seconds", "30"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True)
        lines, geometry, button = [], None, None
        deadline = time.time() + 40
        while time.time() < deadline:
            line = proc.stdout.readline()
            if not line:
                break
            lines.append(line.rstrip())
            if line.startswith("tk says the card is at:"):
                geometry = parse_geometry(line.split(":", 1)[1].strip())
            if line.startswith("apply button centre:"):
                button = line.split(":", 1)[1].strip()
                break
        time.sleep(1.5)
        shot(after)
        r.note()
        for line in lines:
            r.note("    %s" % line)

        share = anywhere = None
        if geometry:
            left, top, width, height = geometry
            share = changed(before, after,
                            (left, top, left + width, top + height))
            from PIL import Image
            with Image.open(before) as whole:
                anywhere = changed(before, after,
                                   (0, 0, whole.width, whole.height))
            r.note("  %.1f%% of the card's rectangle changed, and %.1f%% of "
                   "the whole screen" % (share, anywhere))
        r.verdict("the review card draws", *classify_card(share, anywhere))

        point = None
        if button:
            try:
                point = tuple(int(n) for n in button.split(","))
            except ValueError:
                point = None
        state, why = classify_button(geometry, point)
        r.verdict("the card reports where its Apply button is", state, why)

        if state == PASS:
            r.note()
            r.note("  clicking Apply at (%d, %d), as a real pointer event rather"
                   % point)
            r.note("  than by calling anything inside the app.")
            run("xdotool mousemove %d %d click 1" % point)
        try:
            tail = proc.communicate(timeout=45)[0] or ""
        except subprocess.TimeoutExpired:
            proc.kill()
            tail = ""
        tail_lines = [l.rstrip() for l in tail.splitlines()]
        if tail_lines:
            r.note()
            r.note("  and after the click:")
            for line in tail_lines:
                r.note("    %s" % line)
        lines += tail_lines
        applied = said(lines, "applied:")
        r.verdict("the card's Apply button works",
                  PASS if applied and applied != "None" else FAILED,
                  "Apply ran and wrote the text back by %s" % applied
                  if applied and applied != "None"
                  else "the card never reported applying anything")

    finally:
        target.terminate()

    r.section("9. What this run does not cover")
    r.note("  [NOT COVERED] Wayland: it cannot run here, and a client")
    r.note("                cannot place its own window there anyway")
    r.note("  [NOT COVERED] Electron, Qt and Java applications")
    r.note("  [NOT COVERED] spelling: Linux has no checker yet, so only the")
    r.note("                built-in list of common typos is in play")
    return 0 if r.worst in (PASS, UNKNOWN, BLOCKED) else 1


if __name__ == "__main__":
    sys.exit(main())
