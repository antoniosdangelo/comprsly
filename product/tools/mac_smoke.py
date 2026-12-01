"""Drive the Mac build on a machine nobody owns, and measure what happened.

Antonio wants to see the Mac app behave before paying to rent a Mac. A GitHub
macos runner is the only Mac available, so this drives the built .app there,
puts a sentence with mistakes into a real TextEdit window, and watches the
product do its job.

    python mac_smoke.py --app <path to Comprsly.app> --out <directory>

What it does, in order:

    1. writes down the machine: macOS version, SIP state, display, user
    2. runs the .app's own --check, which is also the Accessibility answer
    3. opens TextEdit on an empty file and waits for the caret to land
    4. types a sentence with three mistakes in it, through the product's own
       pasteboard and Command+V path, and reads it back to prove it arrived
    5. asks the real rules engine what it makes of that sentence
    6. launches the built .app, which draws the REAL badge on the text box,
       MEASURES the badge in a screenshot, and clicks it to prove the badge
       still opens the review card now that AppKit draws the mark
    7. runs the .app's --fix-once, which corrects the sentence in place, and
       reads the box back to prove the correction really landed
    8. types the sentence again, opens the REAL review card on it, clicks the
       card's own Apply button with a posted mouse event, and reads the box
       back again
    9. writes smoke-report.txt with a verdict per capability

## Three things this version does differently, each for a reason the last run
## gave us

**No Apple Events.** The previous version drove TextEdit with
`tell application "TextEdit"`, which needs Automation permission. The first
real run hung for thirty seconds on the permission prompt and then left a
"Don't Allow" dialog sitting on top of the screen, in every later screenshot.
Everything here is either a shell command (`open`) or a synthetic event posted
through Quartz, which needs Accessibility, and Accessibility the runner image
already grants.

**It does not trust what the window says about itself.** The first run
reported `transparency: keyed` and the screenshot showed a dark rectangle.
Both were true: the attribute was accepted, and the widget inside the window
was still opaque and drawn straight over it. So the badge is measured now, by
screenshotting its exact rectangle before and after it appears. Corners
unchanged means the square really is invisible; a window that claims "keyed"
while its corners change is a FAILED, not a pass.

**A BLOCKED verdict fails the run.** It used to exit 0, because the
expectation was a page of refused permissions. The runner turned out to grant
both Accessibility and Screen Recording, so every verdict here can genuinely
pass, and anything less is worth stopping for. Pass --allow-blocked on a real
Mac where the human has not ticked the Accessibility box.

## The card, and what clicking it proves

The card is driven the same way the badge is: the app prints where it put the
window and where its Apply button landed, the script screenshots that exact
rectangle before and after, and the click is a real mouse event posted at the
real button. Nothing here calls the apply path directly, because that is what
`--fix-once` already does in step 7 and it would prove nothing about the card.

One macOS fact the report states rather than hides: clicking a background
application's window activates that application. The card cannot prevent it,
so it writes to the text box it captured when it opened and hands the user
their application back afterwards. The run therefore measures focus three
times: before the card, while it is open, and after Apply. The middle one is
the one that must never move.

## What is NOT covered

**Step two, the AI compression.** The local model is not on macOS yet, so the
card shows step one alone, exactly as Windows does with the AI toggle off.
"""

import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.normpath(os.path.join(HERE, "..", "backend"))
sys.path.insert(0, BACKEND)

try:
    from PIL import Image, ImageChops, ImageFilter, ImageStat
except Exception:          # pragma: no cover - checked below, not assumed
    Image = ImageChops = ImageFilter = ImageStat = None

# Three mistakes the rules engine definitely catches: a lowercase "i", a
# repeated word, and a misspelling. Deliberately not a filler phrase, because
# which fillers are worth removing is a judgement that changes, and this
# sentence is here to prove the loop runs rather than to pin the rules.
# "teh" is in the engine's own 75 entry override table, so it is fixed on a
# machine with no spell checker at all and proves nothing about one.
# "accomodate" is not in that table: only a real dictionary catches it, which
# is how this run can tell whether macOS is really answering.
TYPED_TEXT = ("i think we should basically just go ahead and and update teh "
              "readme file to accomodate this, if that makes sense.")
DICTIONARY_ONLY = "accomodate"

PASS, BLOCKED, FAILED, UNKNOWN = "PASS", "BLOCKED", "FAILED", "UNKNOWN"

# How different two crops of the same rectangle have to be before the
# difference is the badge rather than the screen's own noise. Mean absolute
# channel difference, 0..255. Antialiasing and PNG rounding sit near zero; a
# badge drawn over the area moves it by tens.
PIXEL_NOISE = 6

# A badge is 38 points of solid colour, so an average over it says plenty. A
# card is 373x311 of near white over a near white text box, and averaging that
# buries the card in its own background: measured on the run of 2026-11-28,
# a card that was fully drawn and whose Apply button then worked moved the
# average only 5.5, under the line above, and the run called it undrawn.
#
# So the card is measured by how MUCH of its rectangle changed rather than by
# how much it changed on average. From the same three runs, over the same
# rectangle:
#
#     the card opening           3.2%   every run, to one decimal
#     nothing happening          0.0%   every run, two quiet shots apart
#
# A pixel counts as changed at 24 of 255 on any channel, which is well past
# JPEG-style mush and well under text on a background.
CARD_PIXEL_CHANGE = 24
CARD_DRAWN_SHARE = 0.5         # per cent of the rectangle, against 3.2 and 0.0

# And how much the pixels that are SUPPOSED to be invisible may move before
# the square is really being drawn. Measured on the three rungs of one CI run,
# over the pixels the badge's own artwork leaves fully transparent:
#
#     clear    10.2     the badge as it should look
#     alpha   214.7     a faint square
#     opaque  232.9     a solid one
#
# A factor of twenty, so this sits far above a correct badge and far below a
# wrong one. The 10.2 is not noise: it is the mark's own soft edge bleeding
# one pixel past where the reference image says it ends, which is exactly the
# anti-aliasing macOS is NOT asked to flatten away, and is why the old method
# of sampling the box corners read a perfectly good badge as a square.
SQUARE_VISIBLE = 40


def run(args, timeout=60, stdin_text=None):
    """A subprocess that can never hang the job. Returns (code, output)."""
    try:
        done = subprocess.run(
            args,
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        return 127, "%s is not on this machine" % args[0]
    except subprocess.TimeoutExpired:
        return 124, "timed out after %ss" % timeout
    return done.returncode, (done.stdout or "") + (done.stderr or "")


# ---------------------------------------------------------------- verdicts
# These are the only decisions this script makes, so they are pure functions
# of their inputs and they are unit tested on Windows. Everything else is
# plumbing that only a Mac can run.

def classify_check(code, text):
    """What the app's own --check actually told us.

    main_mac.py exits 0 when the Accessibility half works, 2 when macOS is
    withholding permission, 3 when pyobjc is missing, and 1 on anything
    unexpected. The text is consulted as well so a wrapper that loses the exit
    code cannot turn a block into a pass.
    """
    lowered = (text or "").lower()
    if "traceback (most recent call last)" in lowered:
        return FAILED, "the check crashed"
    if code == 3 or "pyobjc is not installed" in lowered:
        return FAILED, "pyobjc missing from the build, so nothing could run"
    if code == 2 or "accessibility permission: not granted" in lowered:
        return BLOCKED, "macOS withheld Accessibility; no text box is visible"
    if code == 124:
        return FAILED, "the check never finished"
    if code == 127:
        return FAILED, "the binary could not be executed"
    if code == 0 and "accessibility permission: granted" in lowered:
        return PASS, "Accessibility works and the check read the screen"
    return FAILED, "unexpected exit code %s" % code


def classify_screenshot(code, path):
    """Whether we really got a picture of the screen.

    Screen Recording refused gives a black frame. That used to be judged by
    file size, because the Mac dependencies had no image library; Pillow is in
    them now, since the badge is a PIL image, so the pixels are counted and
    the guess is gone.
    """
    if code == 127:
        return FAILED, "screencapture is not on this machine"
    if code != 0 or not os.path.isfile(path):
        return BLOCKED, "screencapture refused; Screen Recording is not granted"
    if os.path.getsize(path) == 0:
        return BLOCKED, "wrote an empty file"
    if Image is None:
        return UNKNOWN, "%d bytes, and no Pillow here to look inside it" % (
            os.path.getsize(path))
    try:
        with Image.open(path) as img:
            colors = img.convert("RGB").getcolors(maxcolors=64)
    except Exception as exc:
        return FAILED, "the file is not a readable image: %s" % exc
    if colors is not None and len(colors) < 4:
        return BLOCKED, (
            "only %d distinct colours, so this is a flat frame rather than "
            "the screen" % len(colors))
    return PASS, "a real picture of the screen"


def classify_typed(expected, actual):
    """Whether the sentence we sent is the sentence that arrived."""
    if actual is None:
        return FAILED, "the text box could not be read back"
    if actual == expected:
        return PASS, "all %d characters arrived" % len(expected)
    if expected in actual:
        return PASS, "arrived, alongside %d characters already in the box" % (
            len(actual) - len(expected))
    return FAILED, "the box holds %d characters and not the sentence: %r" % (
        len(actual), actual[:80])


def classify_badge(mode, invisible_delta, mark_delta, noise=PIXEL_NOISE,
                   limit=SQUARE_VISIBLE):
    """Did the badge draw, and is everything around it really invisible.

    The two numbers come from the badge's own artwork rather than from a guess
    at its shape: every pixel the picture leaves fully transparent has to look
    the same as it did a moment earlier, and the pixels the mark fills have to
    look different. The first version of this sampled the four corners of the
    38x38 box, which read a perfectly good badge as a square, because the heat
    dot sits IN the bottom right corner and the mark's anti-aliased edge
    reaches the others.

    `mode` is what platform_mac/window.py's ladder reported it achieved, and
    it tells two different wrongs apart: falling back to `alpha` is a known,
    documented rung and shows a faint square, while claiming to be clear and
    still painting the square is the bug that shipped the first time and must
    never read as a pass again.
    """
    if mark_delta <= noise:
        return FAILED, "nothing was drawn there: the badge never appeared"
    if invisible_delta <= limit:
        return PASS, ("drawn, and everything around the mark is invisible "
                      "(it moved %.1f, the mark moved %.1f)"
                      % (invisible_delta, mark_delta))
    if mode in ("keyed", "clear", "clear-but-painted-over", "clear-but-undrawn"):
        return FAILED, ("the window reported '%s' and the pixels around the "
                        "mark still changed by %.1f, so the square is being "
                        "drawn" % (mode, invisible_delta))
    return BLOCKED, ("the transparency ladder fell back to '%s', so the square "
                     "around the badge is visible (it moved %.1f)"
                     % (mode, invisible_delta))


def classify_focus(frontmost_before, frontmost_after):
    """The badge must never take the caret from what you are typing in."""
    if frontmost_after is None:
        return FAILED, "could not read which app is in front"
    if frontmost_after == frontmost_before:
        return PASS, "%s still has focus with the badge on screen" % frontmost_after
    return FAILED, "focus moved from %s to %s when the badge appeared" % (
        frontmost_before, frontmost_after)


def classify_dictionary(found, available):
    """Is the Mac's own dictionary answering, or only the override table.

    macspell.py is new and the thing most likely to be wrong about it is not
    the code here but whether NSSpellChecker answers at all in a process with
    no user session. So this asks the question directly rather than letting a
    quiet "no checker" look like a pass: a word only a dictionary knows is
    typed, and either the dictionary catches it or this run says it could
    not ask.
    """
    caught = [s for s in found if s["original"] == DICTIONARY_ONLY]
    if caught:
        return PASS, ("the Mac's own dictionary is answering: %r -> %r"
                      % (DICTIONARY_ONLY, caught[0]["replacement"]))
    if not available:
        return BLOCKED, ("this Mac reports no spell checker, so only the "
                         "override table ran and the dictionary half of "
                         "spelling is untested here")
    return FAILED, ("the Mac reports a spell checker and it did not catch "
                    "%r, which every English dictionary does" % DICTIONARY_ONLY)


def classify_card(rect, share, floor=CARD_DRAWN_SHARE):
    """Is the card really on screen, or did only the app think so.

    The badge taught the question: a window can report itself mapped, viewable
    and at exactly the right rectangle while drawing nothing at all. The card
    taught that the badge's own answer does not carry over, because averaging
    a mostly white card over a mostly white text box hid a card that was
    plainly there. `rect` is what the app said, `share` is the percentage of
    that rectangle that really changed.
    """
    if rect is None:
        return FAILED, "the app never said where it put the card"
    if share is None:
        return BLOCKED, "no screenshot to measure the card in"
    if share < floor:
        return FAILED, ("only %.1f%% of the card's own rectangle %s changed, "
                        "so nothing was drawn there" % (share, rect))
    return PASS, ("the card is on screen: %.1f%% of its rectangle %s changed"
                  % (share, rect))


def classify_badge_click(said):
    """Did clicking the badge open the review card.

    The badge exists to open the card, and on the clear rung an NSImageView is
    drawing the mark. An ordinary one answers hitTest: with itself, so AppKit
    keeps the click and Tk never hears it: a badge that looks right and does
    nothing. platform_mac/window.py returns None from hitTest_ for exactly
    this, and this is the measurement of whether that works.
    """
    for line in said:
        if "card opened on the" in line:
            return PASS, "the click reached the badge and the card opened"
    return FAILED, ("the badge was clicked and no card opened; the app never "
                    "printed that it had one")


def classify_button(geometry, point):
    """Is the Apply button the app reported actually on the card it drew.

    Measured on Windows before any of this reached a Mac: with idle tasks
    alone, Tk answers 1x1 at +0+0 for a button inside a fixed width holder, so
    a position printed too early sends the click to the corner of the screen
    and the run reads as "the click missed". Clicking somewhere nobody asked
    for is also the one thing in here that could do something unrelated, so an
    impossible position stops the click rather than being clicked anyway.
    """
    if point is None:
        return FAILED, "the app never printed an Apply button position"
    if geometry is None:
        return FAILED, "no card geometry to check the button against"
    x, y = point
    left, top, right, bottom = geometry
    if left <= x <= right and top <= y <= bottom:
        return PASS, "the Apply button is at (%d, %d), inside the card" % (x, y)
    return FAILED, ("the app put its Apply button at (%d, %d), which is not "
                    "inside the card it drew at %s" % (x, y, geometry))


def classify_click(applied, exit_code):
    """Did the click reach the card's Apply button."""
    if applied:
        return PASS, "Apply ran, and wrote the text back by %s" % applied
    if exit_code == 5:
        return FAILED, ("the card was shown but the posted click never reached "
                        "its Apply button")
    return FAILED, "--card-once exited %s without applying" % exit_code


def classify_focus_returned(expected, after):
    """And was the user given back the app they were typing in."""
    if after is None:
        return FAILED, "could not read which app is in front"
    if after == expected:
        return PASS, "%s is in front again after Apply" % after
    return FAILED, ("the card left %s in front instead of %s"
                    % (after, expected))


def classify_correction(before, after, expected):
    """Whether the corrected sentence is really in the box now."""
    if after is None:
        return FAILED, "the text box could not be read back"
    if after == before:
        return FAILED, "the text is unchanged, so nothing was written back"
    if after == expected:
        return PASS, "the box holds exactly what the rules produced"
    return FAILED, "the box changed but not into the corrected sentence: %r" % (
        after[:80],)


# ---------------------------------------------------------------- measuring

def changed_share(before_png, after_png, box, threshold=CARD_PIXEL_CHANGE):
    """What share of one rectangle really changed, 0..100.

    Not a mean: see CARD_DRAWN_SHARE. A card drawn over a text box changes a
    few per cent of its own area hard (its border, its text, its buttons) and
    leaves the rest near white on near white, which is the opposite of what an
    average rewards.
    """
    with Image.open(before_png) as before, Image.open(after_png) as after:
        pa = before.crop(box).convert("RGB")
        pb = after.crop(box).convert("RGB")
        if not pa.width or not pa.height:
            return 0.0
        gap = ImageChops.difference(pa, pb).convert("L")
        hit = gap.point(lambda v: 255 if v > threshold else 0)
        changed = sum(hit.histogram()[255:])
        return 100.0 * changed / float(pa.width * pa.height)


def badge_masks(art, scale):
    """Which pixels of the badge must stay invisible, and which must not.

    Built from the picture the app actually draws, so no assumption about the
    badge being a circle, or about where the heat dot sits, is baked in here.
    Eroded by a pixel so that the soft edge between the two, which belongs to
    neither, cannot be counted as either.
    """
    alpha = art.convert("RGBA").split()[3]
    size = (max(1, int(round(art.width * scale))),
            max(1, int(round(art.height * scale))))
    invisible = alpha.point(lambda v: 255 if v == 0 else 0)
    mark = alpha.point(lambda v: 255 if v >= 250 else 0)
    return (invisible.filter(ImageFilter.MinFilter(3)).resize(size, Image.NEAREST),
            mark.filter(ImageFilter.MinFilter(3)).resize(size, Image.NEAREST))


def badge_deltas(before_png, after_png, rect, scale, art):
    """How much the invisible part and the mark changed. (invisible, mark).

    `art` is the badge image the app draws, which is where both masks come
    from. Nothing here knows or cares what shape the badge is.
    """
    with Image.open(before_png) as before_img, Image.open(after_png) as after_img:
        box = (int(rect.left * scale), int(rect.top * scale),
               int(rect.left * scale) + int((rect.right - rect.left) * scale),
               int(rect.top * scale) + int((rect.bottom - rect.top) * scale))
        before = before_img.convert("RGB").crop(box)
        after = after_img.convert("RGB").crop(box)
        diff = ImageChops.difference(after, before).convert("L")
        invisible, mark = badge_masks(art, scale)
        if invisible.size != diff.size:
            invisible = invisible.resize(diff.size, Image.NEAREST)
            mark = mark.resize(diff.size, Image.NEAREST)
        return (ImageStat.Stat(diff, invisible).mean[0],
                ImageStat.Stat(diff, mark).mean[0])


def changed_box(before_png, after_png, ignore_top=0, ignore_bottom=0,
                threshold=24):
    """The bounding box of everything that changed on screen, or None.

    The per-rectangle measurement answers "is the badge where it belongs".
    This answers the question that comes next when the answer is no: is it
    somewhere else, or is it nowhere? Those need different fixes and look
    identical from a single cropped measurement.

    The menu bar and the Dock are excluded, because the clock ticks and the
    Dock animates when an application launches, and either would swamp a
    38 point badge.
    """
    with Image.open(before_png) as before_img, Image.open(after_png) as after_img:
        diff = ImageChops.difference(before_img.convert("RGB"),
                                     after_img.convert("RGB")).convert("L")
        mask = diff.point(lambda v: 255 if v >= threshold else 0)
        if ignore_top or ignore_bottom:
            if ignore_top:
                mask.paste(Image.new("L", (mask.width, ignore_top), 0), (0, 0))
            if ignore_bottom:
                mask.paste(Image.new("L", (mask.width, ignore_bottom), 0),
                           (0, mask.height - ignore_bottom))
        return mask.getbbox()


def describe_box(box, scale):
    """A changed-pixel bounding box, in the points the rest of this talks in."""
    if box is None:
        return "nothing changed anywhere"
    left, top, right, bottom = (int(v / scale) for v in box)
    return "(%d, %d) to (%d, %d), %dx%d points" % (
        left, top, right, bottom, right - left, bottom - top)


def crop_badge(png, rect, scale, out_path, margin=3):
    """A zoomed cut of the badge for human eyes, saved beside the report."""
    with Image.open(png) as shot:
        cut = shot.crop((int((rect.left - margin) * scale),
                         int((rect.top - margin) * scale),
                         int((rect.right + margin) * scale),
                         int((rect.bottom + margin) * scale)))
        cut = cut.resize((cut.width * 4, cut.height * 4), Image.NEAREST)
        cut.save(out_path)


# ---------------------------------------------------------------- the run

class Report:
    def __init__(self):
        self.lines = []
        self.verdicts = []
        self.missing = []

    def note(self, text=""):
        self.lines.append(text)
        print(text, flush=True)

    def section(self, title):
        self.note()
        self.note("=" * 70)
        self.note(title)
        self.note("=" * 70)

    def verdict(self, what, state, why):
        self.verdicts.append((what, state, why))
        self.note("  [%s] %s: %s" % (state, what, why))

    def not_covered(self, what, why):
        self.missing.append((what, why))
        self.note("  [NOT COVERED] %s: %s" % (what, why))

    def command(self, title, args, timeout=60):
        code, text = run(args, timeout=timeout)
        self.note()
        self.note("$ %s" % " ".join(args))
        for line in (text or "").rstrip().splitlines():
            self.note("    %s" % line)
        return code, text

    def worst(self):
        states = [s for _, s, _ in self.verdicts]
        for bad in (FAILED, BLOCKED, UNKNOWN):
            if bad in states:
                return bad
        return PASS if states else UNKNOWN

    def write(self, path):
        worst = self.worst()
        header = [
            "Comprsly macOS smoke run",
            "",
            "Every verdict below is measured, not taken from the thing being",
            "measured. FAILED means something is wrong with the build. BLOCKED",
            "means macOS refused a permission, which on this runner should not",
            "happen and is worth stopping for.",
            "",
            "Worst verdict in this run: %s" % worst,
            "",
        ]
        for what, state, why in self.verdicts:
            header.append("  %-8s %-36s %s" % (state, what, why))
        if self.missing:
            header.append("")
            header.append("Not covered by this run:")
            for what, why in self.missing:
                header.append("  %-36s %s" % (what, why))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(header + [""] + self.lines) + "\n")
        return worst


def click_at(x, y, settle=0.3):
    """Post a real left click at a screen point. True when Quartz took it.

    The product never moves the mouse, so this lives here rather than in
    platform_mac/input.py. The move before the click is not decoration: Tk
    tracks enter and leave to decide which widget a press belongs to, and a
    press arriving with the pointer still somewhere else has been reported to
    land on nothing.
    """
    try:
        import Quartz
    except Exception:
        return False
    try:
        point = Quartz.CGPointMake(float(x), float(y))
        events = ((Quartz.kCGEventMouseMoved, 0.05),
                  (Quartz.kCGEventLeftMouseDown, 0.08),
                  (Quartz.kCGEventLeftMouseUp, settle))
        for kind, wait in events:
            event = Quartz.CGEventCreateMouseEvent(
                None, kind, point, Quartz.kCGMouseButtonLeft)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
            time.sleep(wait)
        return True
    except Exception:
        return False


def parse_geometry(line):
    """Tk's "560x595+120+40" as (left, top, right, bottom), or None."""
    try:
        size, x, y = line.replace("+", " +").replace("-", " -").split()[:3]
        width, height = (int(n) for n in size.split("x"))
        left, top = int(x), int(y)
        return (left, top, left + width, top + height)
    except Exception:
        return None


def display_width_points():
    """How wide the main display is, in points.

    The Accessibility API reports points and screencapture writes pixels, so
    one has to be converted before a rectangle from the first can be cropped
    out of the second. Dividing the screenshot's own width by this gives the
    scale, which is 2 on a Retina display and 1 everywhere else, without
    hardcoding either.
    """
    try:
        import Quartz
        return float(Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size.width)
    except Exception:
        return None


def wait_for_text_box(accessibility, roles, seconds=20):
    """Poll until the caret is in a text box.

    Returns (element, role, rect, trace). The trace is from the LAST attempt
    and says which route to the focused application answered, or what each
    one said when none did. Without it a failure here is unreadable: the
    screenshot shows TextEdit in front with a caret in it and the script
    says it found nothing, and the gap between those two is the whole bug.
    """
    deadline = time.time() + seconds
    last_role = None
    trace = []
    while time.time() < deadline:
        trace = []
        element = accessibility.focused_element(trace)
        role = accessibility.element_role(element) if element else None
        last_role = role or last_role
        if role in roles:
            rect = accessibility.element_rect(element)
            if rect:
                return element, role, rect, trace
        time.sleep(0.5)
    return None, last_role, None, trace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True, help="path to the built Comprsly.app")
    parser.add_argument("--out", default="smoke-out", help="where to write results")
    parser.add_argument("--allow-blocked", action="store_true",
                        help="exit 0 even when macOS refused a permission, for "
                             "a real Mac where it has not been granted")
    args = parser.parse_args()

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    r = Report()
    shots = [0]

    def capture(path):
        """A full screen capture, with no verdict. Returns (state, why)."""
        code, text = run(["screencapture", "-x", "-t", "png", path], timeout=60)
        state, why = classify_screenshot(code, path)
        if text.strip():
            r.note("    screencapture said: %s" % text.strip())
        return state, why

    def shot(label):
        """A full screen capture. Returns its path, or None if it was refused."""
        shots[0] += 1
        path = os.path.join(out, "%02d-%s.png" % (shots[0], label))
        state, why = capture(path)
        r.verdict("screenshot %s" % label, state, why)
        return path if state == PASS else None

    def finish(code):
        path = os.path.join(out, "smoke-report.txt")
        worst = r.write(path)
        print("\nwrote %s (worst verdict: %s)" % (path, worst), flush=True)
        print(run(["ls", "-la", out])[1], flush=True)
        if code is not None:
            return code
        if worst == PASS:
            return 0
        if worst == BLOCKED and args.allow_blocked:
            print("exiting 0: --allow-blocked was passed", flush=True)
            return 0
        return 1

    inner = os.path.join(args.app, "Contents", "MacOS", "Comprsly")

    # ---- 1. the machine
    r.section("1. The machine this ran on")
    r.command("", ["sw_vers"])
    r.command("", ["uname", "-m"])
    r.command("", ["whoami"])
    # SIP decides whether the TCC database can be written at all, which is the
    # single fact that explains every permission result below.
    r.command("", ["csrutil", "status"])
    r.command("", ["system_profiler", "SPDisplaysDataType"], timeout=120)

    if Image is None:
        r.verdict("Pillow is installed", FAILED,
                  "no image library, so nothing below could be measured")
        return finish(1)
    r.verdict("Pillow is installed", PASS, "the badge can be measured")

    if not os.path.isfile(inner):
        r.verdict("the .app exists", FAILED, "no executable at %s" % inner)
        return finish(1)
    r.verdict("the .app exists", PASS, inner)

    # ---- 2. what the app says about this machine
    r.section("2. Comprsly's own --check, from the built bundle")
    r.note()
    r.note("  Running the binary inside the bundle rather than `open`, because")
    r.note("  the bundle is LSUIElement with console=False and `open` throws")
    r.note("  its output away. One consequence worth knowing: launched this")
    r.note("  way the responsible process for permissions is the shell, not")
    r.note("  Comprsly.app, so this says whether the CODE works, not what a")
    r.note("  user sees before they grant anything.")
    code, text = r.command("", [inner, "--check"], timeout=120)
    r.verdict("the built .app can see a text box", *classify_check(code, text))

    import platform_mac
    from platform_mac import accessibility, input as mac_input
    import badge_art
    import mac_badge
    import suggestion_engine
    from main_mac import TEXT_ROLES

    mac_badge.configure_art()

    if not platform_mac.available():
        r.verdict("pyobjc for this script", FAILED,
                  "the smoke run's own Python cannot reach the Mac APIs")
        return finish(1)

    # ---- 3. a real text box
    r.section("3. A TextEdit window with the caret in it")
    r.note()
    r.note("  `open` goes through Launch Services, not Apple Events, so it")
    r.note("  cannot raise the Automation prompt that hung the last run. An")
    r.note("  empty file is passed so TextEdit opens a document rather than")
    r.note("  its file chooser.")
    scratch = os.path.join(out, "comprsly-smoke.txt")
    with open(scratch, "w", encoding="utf-8") as handle:
        handle.write("")
    code, text = r.command("", ["open", "-a", "TextEdit", scratch], timeout=60)
    r.verdict("TextEdit opens",
              PASS if code == 0 else FAILED,
              "opened %s" % os.path.basename(scratch) if code == 0
              else (text or "").strip()[:200])
    element, role, text_rect, trace = wait_for_text_box(accessibility, TEXT_ROLES)
    r.note()
    r.note("  finding the focused application, on the last attempt:")
    for rung, note in trace:
        r.note("    %-36s %s" % (rung, note))
    if text_rect is None:
        r.verdict("the caret lands in a text box", FAILED,
                  "after 20s the focused control was %s" % role)
        shot("no-text-box")
        return finish(1)
    r.verdict("the caret lands in a text box", PASS,
              "%s at %s" % (role, (text_rect,)))
    shot("textedit-open")

    front = accessibility.frontmost()
    front_before = front[2] if front else None

    # ---- 4. typing, through the product's own input path
    r.section("4. A sentence with three mistakes, typed in")
    r.note()
    r.note("  Sent with platform_mac/input.py: the text goes on the pasteboard")
    r.note("  and Command+A, Command+V are posted as real CGEvents. That is the")
    r.note("  product's own apply path, and it needs Accessibility rather than")
    r.note("  Automation, so nothing here can raise a permission prompt.")
    r.note()
    r.note("  typing: %s" % TYPED_TEXT)

    def type_sentence():
        """Put the sentence in the box. Returns what came back, or None.

        Used twice: here, and again before the review card, which needs
        mistakes in the box to have anything to review.
        """
        snapshot = mac_input.snapshot_clipboard()
        try:
            mac_input.set_clipboard_text(TYPED_TEXT)
            if not mac_input.send_select_all_and_paste():
                return None
            time.sleep(1.5)
            return accessibility.read_text(element)
        finally:
            mac_input.restore_clipboard(snapshot)

    arrived = type_sentence()
    if arrived is None:
        r.verdict("the sentence is typed in", FAILED,
                  "Quartz would not post the keystrokes")
    else:
        r.verdict("the sentence is typed in", *classify_typed(TYPED_TEXT, arrived))
    shot("typed")

    # ---- 5. what the rules make of it
    r.section("5. What the rules engine finds in it")
    # The same call the app makes, so the run cannot pass by asking an
    # easier question than the thing it is measuring.
    found = suggestion_engine.analyze_in_its_own_language(
        TYPED_TEXT)["suggestions"]
    corrected = suggestion_engine.apply_suggestions(TYPED_TEXT, found)
    r.note()
    for s in found:
        r.note("    %-28s %r -> %r" % (s["label"], s["original"], s["replacement"]))
    r.note()
    r.note("  corrected: %s" % corrected)
    r.verdict("the rules find the mistakes",
              PASS if found and corrected != TYPED_TEXT else FAILED,
              "%d suggestion(s), and they change the text" % len(found)
              if found and corrected != TYPED_TEXT
              else "%d suggestion(s), text unchanged" % len(found))

    try:
        import macspell
        available = macspell.is_available()
    except Exception as exc:
        available = False
        r.note("  macspell would not import: %s" % exc)
    r.note("  macOS says it has a spell checker: %s" % available)
    r.verdict("the Mac's own dictionary is used",
              *classify_dictionary(found, available))

    # ---- 6. the real badge
    r.section("6. The real badge, drawn by the built app and then measured")
    # Re-read the box rather than reusing the rectangle from before the text
    # went in: the app computes its own from live Accessibility data when it
    # draws, and measuring a different rectangle than the one it drew into
    # would report a working badge as missing.
    text_rect = accessibility.element_rect(element) or text_rect
    where = mac_badge.badge_rect(text_rect)
    r.note()
    r.note("  The badge belongs at (%d, %d) to (%d, %d): the shared geometry's"
           % (where.left, where.top, where.right, where.bottom))
    r.note("  answer for this text box, the bottom row docked right. That")
    r.note("  rectangle is screenshotted before and after the app draws, so")
    r.note("  what follows is a measurement rather than the window's own")
    r.note("  opinion of itself.")
    points = display_width_points()
    # The exact picture the app draws: same module, same size, same count.
    # Both masks come from its alpha, so nothing below assumes the badge is a
    # circle or knows where the heat dot sits.
    art = badge_art.make_heat_badge_image(
        mac_badge.BADGE_SIZE, len(found), checked=True)
    if art is None:
        r.note()
        r.note("  the badge artwork could not be built here, so the measurement")
        r.note("  below has nothing to compare against")

    def run_the_badge(prefer, label, click_badge=False):
        """Launch the app, let it draw, and measure. Returns a dict."""
        before_png = shot("%s-before" % label)
        env = dict(os.environ)
        if prefer:
            env["COMPRSLY_BADGE_TRANSPARENCY"] = prefer
        watcher = subprocess.Popen(
            [inner, "--seconds", "20"], env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        mode, said = None, []
        deadline = time.time() + 30
        while time.time() < deadline:
            line = watcher.stdout.readline()
            if not line:
                break
            said.append(line.rstrip())
            # The LAST line the badge prints, so waiting for it means the
            # window is up and whatever is going to draw has been attached.
            # Waiting for an earlier line is what made one run in three
            # photograph the moment before the badge appeared.
            if line.startswith("appkit says the badge is:"):
                break
            if line.startswith("transparency:"):
                mode = line.split(":", 1)[1].strip()
        after_png = None
        shots[0] += 1
        path = os.path.join(out, "%02d-%s-drawn.png" % (shots[0], label))
        state = why = None
        # Even after it says it has drawn, the window server has its own
        # frame to get through. Re-shot rather than slept at once, so a run
        # that is simply slow is not reported as a badge that never appeared.
        for attempt in range(5):
            time.sleep(0.5)
            state, why = capture(path)
            if state != PASS:
                break
            after_png = path
            if points and art is not None:
                with Image.open(path) as img:
                    scale = img.width / points
                if badge_deltas(before_png, path, where, scale, art)[1] > PIXEL_NOISE:
                    break
            else:
                break
        if attempt:
            r.note("    the badge took %.1fs to reach the screen after it said"
                   " it had drawn" % ((attempt + 1) * 0.5))
        r.verdict("screenshot %s-drawn" % label, state, why)
        front_now = accessibility.frontmost()
        # The badge is a button. Clicked here rather than in a run of its own,
        # because the window is up and measured at exactly this moment, and
        # the click cannot affect a measurement that has already been taken.
        clicked = False
        if click_badge:
            centre = ((where.left + where.right) // 2,
                      (where.top + where.bottom) // 2)
            r.note("    clicking the badge at (%d, %d)" % centre)
            clicked = click_at(*centre)
            if clicked:
                time.sleep(1.5)
                shot("%s-clicked" % label)
        try:
            watcher.wait(timeout=40)
        except subprocess.TimeoutExpired:
            watcher.kill()
        said += [l.rstrip() for l in (watcher.stdout.read() or "").splitlines()]
        found = {"mode": mode, "said": said, "before": before_png,
                 "after": after_png, "front": front_now[2] if front_now else None,
                 "clicked": clicked,
                 "invisible": None, "mark": None, "box": None, "scale": 1.0}
        if before_png and after_png and points and art is not None:
            with Image.open(after_png) as img:
                scale = img.width / points
            found["scale"] = scale
            found["invisible"], found["mark"] = badge_deltas(
                before_png, after_png, where, scale, art)
            # Everything that changed anywhere on screen, so "it drew in the
            # wrong place" cannot be mistaken for "it never drew". The menu
            # bar is excluded because its clock ticks, and the Dock because
            # it animates when an application launches.
            found["box"] = changed_box(before_png, after_png,
                                       ignore_top=int(26 * scale),
                                       ignore_bottom=int(90 * scale))
        return found

    first = run_the_badge(None, "badge", click_badge=True)
    r.note()
    r.note("  what the app printed while it ran:")
    for line in first["said"]:
        r.note("    %s" % line)
    r.verdict("the badge did not steal focus",
              *classify_focus(front_before, first["front"]))

    if first["before"] is None or first["after"] is None:
        r.verdict("the real badge draws as a circle", BLOCKED,
                  "no screenshot to measure")
    elif points is None:
        r.verdict("the real badge draws as a circle", UNKNOWN,
                  "could not read the display size, so the crop would be a guess")
    else:
        r.note()
        r.note("  display is %d points wide and the screenshot is %.0fx that"
               % (points, first["scale"]))
        r.note("  the pixels that should be invisible moved %.1f, and the"
               % first["invisible"])
        r.note("  mark itself moved %.1f. Anything over %d is a square being"
               % (first["mark"], SQUARE_VISIBLE))
        r.note("  drawn; a correct badge measured 10.2 and a faint square 215.")
        r.note("  anything at all changed on screen, outside the menu bar and")
        r.note("  the Dock: %s" % (describe_box(first["box"], first["scale"])))
        r.verdict("the real badge draws as a circle",
                  *classify_badge(first["mode"], first["invisible"], first["mark"]))
        zoom = os.path.join(out, "badge-zoom.png")
        try:
            crop_badge(first["after"], where, first["scale"], zoom)
            r.note("  a 4x cut of where it should be is in %s"
                   % os.path.basename(zoom))
        except Exception as exc:
            r.note("  could not cut the zoom: %s" % exc)

    if not first["clicked"]:
        r.verdict("the badge opens the review card", BLOCKED,
                  "Quartz would not post a click at the badge")
    else:
        r.verdict("the badge opens the review card",
                  *classify_badge_click(first["said"]))

    # ---- 6b. the other two rungs, for information rather than a verdict
    r.section("6b. The other rungs of the transparency ladder")
    r.note()
    r.note("  Measured every time rather than only when the top rung fails,")
    r.note("  because what the ladder should default to on a Mac is still")
    r.note("  an open question and one run that answers it beats three that")
    r.note("  each move it along. The top rung reported '%s'."
           % first["mode"])
    r.note("  No verdict here: this is evidence, and the verdict above is")
    r.note("  about what the product does on its own.")
    for prefer in ("alpha", "opaque"):
        result = run_the_badge(prefer, prefer)
        r.note()
        r.note("  forced '%s': it reported '%s'" % (prefer, result["mode"]))
        for line in result["said"]:
            if (line.startswith("tk says") or line.startswith("appkit says")
                    or line.startswith("transparency")
                    or line.startswith("kept on top")):
                r.note("    %s" % line)
        focus_state, focus_why = classify_focus(front_before, result["front"])
        r.note("    focus: [%s] %s" % (focus_state, focus_why))
        if result["mark"] is None:
            r.note("    nothing to measure")
            continue
        r.note("    invisible pixels moved %.1f, the mark moved %.1f"
               % (result["invisible"], result["mark"]))
        r.note("    changed on screen: %s"
               % describe_box(result["box"], result["scale"]))
        verdict, why = classify_badge(result["mode"], result["invisible"],
                                      result["mark"])
        r.note("    would have been: [%s] %s" % (verdict, why))
    # ---- 7. the corrected text, written back into the box
    r.section("7. The correction, applied in place")
    r.note()
    r.note("  --fix-once is the review card's Apply button without the card:")
    r.note("  read the focused box, run the rules, write the result back")
    r.note("  through the Accessibility API, falling back to a paste.")
    before_text = accessibility.read_text(element)
    code, text = r.command("", [inner, "--fix-once"], timeout=120)
    time.sleep(1.0)
    after_text = accessibility.read_text(element)
    if code not in (0, 4):
        r.verdict("the correction is applied", FAILED,
                  "--fix-once exited %s" % code)
    else:
        r.verdict("the correction is applied",
                  *classify_correction(before_text, after_text, corrected))
    shot("corrected")

    # ---- 8. the real review card
    r.section("8. The real review card, and a click on its own Apply button")
    r.note()
    r.note("  The card is review_card.py, the same class Windows has shown")
    r.note("  since July. macOS answers four questions for it and draws none")
    r.note("  of it, so what is in the screenshot below is the product's card")
    r.note("  rather than something written to look like it.")
    r.note()
    r.note("  The sentence is typed in again first, because step 7 just")
    r.note("  corrected it and a clean box gives the card nothing to review.")
    typed_again = type_sentence()
    r.verdict("the sentence is typed in again",
              *classify_typed(TYPED_TEXT, typed_again))

    front = accessibility.frontmost()
    front_before_card = front[2] if front else None
    before_png = shot("card-before")

    carder = subprocess.Popen(
        [inner, "--card-once", "--seconds", "45"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    said, geometry, button = [], None, None
    deadline = time.time() + 40
    while time.time() < deadline:
        line = carder.stdout.readline()
        if not line:
            break
        said.append(line.rstrip())
        if line.startswith("tk says the card is at:"):
            geometry = parse_geometry(line.split(":", 1)[1].strip())
        if line.startswith("apply button centre:"):
            button = line.split(":", 1)[1].strip()
            break

    # Same re-shot discipline as the badge: the window server gets a frame of
    # its own after the app says it has drawn.
    after_png, delta = None, None
    shots[0] += 1
    path = os.path.join(out, "%02d-card-open.png" % shots[0])
    state = why = None
    for attempt in range(5):
        time.sleep(0.5)
        state, why = capture(path)
        if state != PASS:
            break
        after_png = path
        if geometry and before_png:
            with Image.open(path) as img:
                scale = img.width / points if points else 1.0
            delta = changed_share(before_png, path,
                                  tuple(int(v * scale) for v in geometry))
            if delta >= CARD_DRAWN_SHARE:
                break
        else:
            break
    r.verdict("screenshot card-open", state, why)
    if attempt:
        r.note("    the card took %.1fs to reach the screen after it said it"
               " had drawn" % ((attempt + 1) * 0.5))

    r.note()
    r.note("  what the app printed while the card was open:")
    for line in said:
        r.note("    %s" % line)

    r.verdict("the review card draws", *classify_card(geometry, delta))
    front = accessibility.frontmost()
    r.verdict("the card did not steal focus",
              *classify_focus(front_before_card, front[2] if front else None))

    if geometry and after_png:
        crop = os.path.join(out, "card-zoom.png")
        try:
            with Image.open(after_png) as img:
                scale = img.width / points if points else 1.0
                img.crop(tuple(int(v * scale) for v in geometry)).save(crop)
            r.note("  the card on its own is in %s" % os.path.basename(crop))
        except Exception as exc:
            r.note("  could not cut the card out: %s" % exc)

    # ---- the click
    before_apply = accessibility.read_text(element)
    point = None
    if button:
        try:
            point = tuple(int(n) for n in button.split(","))
        except ValueError:
            point = None
    state, why = classify_button(geometry, point)
    r.verdict("the card reports where its Apply button is", state, why)
    clicked = False
    if state == PASS:
        r.note()
        r.note("  clicking the Apply button at (%d, %d), as a posted mouse"
               % point)
        r.note("  event rather than by calling anything in the app.")
        clicked = click_at(*point)
        if not clicked:
            r.note("  Quartz would not post the click")

    try:
        code = carder.wait(timeout=60)
    except subprocess.TimeoutExpired:
        carder.kill()
        code = None
    tail = [l.rstrip() for l in (carder.stdout.read() or "").splitlines()]
    said += tail
    if tail:
        r.note()
        r.note("  and after the click:")
        for line in tail:
            r.note("    %s" % line)

    applied = None
    for line in said:
        if line.startswith("applied:"):
            applied = line.split(":", 1)[1].strip()
    r.verdict("the card's Apply button works", *classify_click(applied, code))
    time.sleep(1.0)
    after_apply = accessibility.read_text(element)
    r.verdict("the card applies the correction",
              *classify_correction(before_apply, after_apply, corrected))
    front = accessibility.frontmost()
    r.verdict("the card gives focus back",
              *classify_focus_returned(front_before_card,
                                       front[2] if front else None))
    shot("card-applied")

    # ---- what nobody measured
    r.section("9. What this run does not cover")
    r.not_covered("the card's step two",
                  "the local model is not on macOS yet, so the card shows "
                  "step one alone, the same as Windows with the AI off")
    r.not_covered("the card's gear and close buttons",
                  "Apply is the one that changes the user's text; the other "
                  "two are a click on a Tk label either way")
    r.not_covered("a second display",
                  "the runner has one, and a display above or left of the "
                  "primary is where the shared geometry is most likely wrong")
    return finish(None)


if __name__ == "__main__":
    sys.exit(main())
