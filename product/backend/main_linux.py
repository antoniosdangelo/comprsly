"""Comprsly on Linux: watch the focused text box, draw the badge on it.

The Linux twin of main_mac.py. It watches the focused text box, draws the
badge on it, and opens the review card when the badge is clicked.

    python3 main_linux.py --check          say what works and what does not
    python3 main_linux.py --badge-once     draw the badge, report, exit
    python3 main_linux.py --card-once      open the review card, report, exit
    python3 main_linux.py                  watch, which is the product

Why there is no Wayland path
----------------------------
A Wayland client cannot place its own window at screen coordinates. That is
the protocol's decision, taken partly because a borderless window positioned
over a password prompt is an attack, and the badge is a borderless window
positioned over someone else's text box. So on Wayland this says so and
stops, rather than drawing the badge in a place of the compositor's choosing
and leaving the user to wonder why it is in the corner.
"""

import argparse
import sys

import linux_badge
import linux_card
import suggestion_engine
import platform_linux
from platform_linux import accessibility, paths, window

POLL_SECONDS = 0.7          # the cadence Windows and macOS both use
MIN_TEXT_LENGTH_TO_ANALYZE = 20


def configure_storage():
    """Tell the shared engine where this platform keeps its files.

    The same two defaults main_mac.py passes, so a user with both machines
    gets the same product rather than two settings regimes.
    """
    import engine.storage as storage
    paths.ensure_support_dir()      # the one place that may create it
    storage.configure(
        default_settings={"cat_ai_chat": True, "ai_enabled": True,
                          "theme": "light"},
        history_max_entries=500,
        **paths.storage_paths())


def suggestion_count(text):
    """How many fixes the rules found, and whether there was enough to judge.

    Below the threshold there is nothing to say yet, which is a different
    state from "checked, and it is clean" and draws a different badge. The
    same distinction main.py and main_mac.py make, at the same threshold.
    """
    if len(text.strip()) < MIN_TEXT_LENGTH_TO_ANALYZE:
        return 0, False
    found = suggestion_engine.analyze_in_its_own_language(text)
    return len(found["suggestions"]), True


def ai_status():
    """One line on the AI step: whether its engine loads, and the model."""
    if not linux_card.ai_available():
        return ("the AI engine: missing, so only spelling and grammar (%s)"
                % linux_card.AI_ERROR)
    import local_model
    return "the AI engine loads; model %s" % (
        "downloaded" if local_model.is_model_downloaded()
        else "not downloaded yet, fetched on the first Compress")


def check():
    """Say exactly what works here and what does not, in plain words."""
    session = platform_linux.session_type()
    print("session: %s" % (session or "none, this is not a desktop"))
    if session == "wayland":
        print("Comprsly cannot place its badge on Wayland: a client is not")
        print("allowed to position its own window. Log in with an X11 or")
        print("Xorg session and it will work.")
        return 3
    if not platform_linux.available():
        print("The accessibility bindings are missing. On Debian and Ubuntu")
        print("that is: sudo apt install python3-gi gir1.2-atspi-2.0")
        return 4

    element = accessibility.focused_element()
    if element is None:
        print("No text box has the keyboard. Click into one and try again.")
        print("If you were in one, the application may not publish its")
        print("accessibility tree: GTK and Qt do by default, Electron apps")
        print("need to be started with --force-renderer-accessibility.")
        return 4
    role = accessibility.element_role(element)
    rect = accessibility.element_rect(element)
    text = accessibility.read_text(element) or ""
    print("focused: a %s" % role)
    print("it offers: %s" % ", ".join(accessibility.interfaces(element)))
    print("where: %s" % (rect,))
    print("holding: %d character(s)" % len(text))
    if rect is None:
        print("It will not say where it is, so the badge has nowhere to go.")
        return 4
    print(ai_status())
    count, judged = suggestion_count(text)
    print("the rules find: %d fix(es)%s"
          % (count, "" if judged else ", too short to judge yet"))
    print("Accessibility works and the badge has somewhere to go.")
    return 0


def _focused_box():
    """(element, rect, text) for the focused text box, or None."""
    element = accessibility.focused_element()
    if element is None:
        return None
    rect = accessibility.element_rect(element)
    if rect is None:
        return None
    return element, rect, (accessibility.read_text(element) or "")


def badge_once(seconds=6.0):
    """Draw the badge on whatever is focused, report it, and exit.

    What the smoke run drives. It prints what it did in lines the run can
    read back, the same arrangement main_mac.py's --card-once uses.
    """
    import tkinter as tk

    found = _focused_box()
    if found is None:
        print("no focused text box to put a badge on")
        return 4
    _element, rect, text = found
    count, checked = suggestion_count(text)
    print("text box at: %s holding %d character(s)" % (rect, len(text)))
    print("the rules find: %d fix(es)" % count)

    root = tk.Tk()
    root.withdraw()
    linux_badge.configure_art()
    clicks = []
    badge = linux_badge.LinuxBadge(root, on_click=lambda: clicks.append(1))
    where = badge.show(rect, count, checked)
    root.update()
    print("badge drawn at: %d,%d %dx%d"
          % (where.left, where.top, where.right - where.left,
             where.bottom - where.top))
    print("transparency: %s" % badge.transparency)
    print("topmost: %s" % badge.topmost)
    print("x says: %s" % badge.native)

    def stop():
        print("clicked: %d" % len(clicks))
        root.quit()

    root.after(int(seconds * 1000), stop)
    root.mainloop()
    badge.destroy()
    return 0


def card_once(seconds=None):
    """Open the review card on whatever is focused, report, and exit.

    What the smoke run drives. Prints lines the run reads back, the same
    arrangement main_mac.py uses, and exits 5 when the card was shown but
    never clicked so a run that quietly did nothing is not a pass.
    """
    import tkinter as tk

    found = _focused_box()
    if found is None:
        print("no focused text box to open a card on")
        return 4
    element, rect, text = found
    analysis = suggestion_engine.analyze_in_its_own_language(text)
    if not analysis["suggestions"]:
        print("nothing to fix in %d character(s), so there is no card"
              % len(text))
        return 4
    print("text box at: %s holding %d character(s)" % (rect, len(text)))
    print("the rules find: %d fix(es)" % len(analysis["suggestions"]))

    root = tk.Tk()
    root.withdraw()
    linux_badge.configure_art()
    linux_card.configure(root)
    applied = []

    def done(text_after, how):
        applied.append(how)
        print("applied: %s" % how)
        print("the text is now: %s" % text_after)
        root.after(300, root.quit)

    card = linux_card.LinuxCard(root, on_applied=done)
    card.open_on(element, rect, text, analysis)
    report_card(card)
    root.after(int((seconds or 20) * 1000), root.quit)
    root.mainloop()
    card.dismiss()
    return 0 if applied else 5


def report_card(card):
    """Print where the card is and where its Apply button is.

    A full update(), not update_idletasks(). Measured on Windows before any
    of this reached a Mac: with idle tasks alone a button inside a fixed
    width holder answers 1x1 at +0+0, so a position printed too early sends
    the smoke run's click to the corner of the screen.
    """
    win = card.window
    if win is None:
        print("the card did not open")
        return
    win.update()
    print("tk says the card is at: %s" % win.winfo_geometry())
    print("x says: %s" % window.describe_native(win))
    button = getattr(card.popup, "_apply_btn", None)
    if button is None:
        print("there is no apply button")
        return
    print("apply button says: %s" % button.cget("text"))
    print("apply button centre: %d,%d"
          % (button.winfo_rootx() + button.winfo_width() // 2,
             button.winfo_rooty() + button.winfo_height() // 2))


def watch(seconds=None):
    """The product: follow the focused text box and keep the badge on it."""
    import tkinter as tk

    root = tk.Tk()
    root.withdraw()
    linux_badge.configure_art()
    linux_card.configure(root)
    card = linux_card.LinuxCard(root)
    state = {"where": None, "box": None}

    def open_card():
        box = state["box"]
        if box is not None:
            card.open_on(box[0], box[1], box[2])

    badge = linux_badge.LinuxBadge(root, on_click=open_card)

    def tick():
        # While the card is up, leave everything alone: re-reading the
        # focused element would find our own card and the badge would go
        # out from under the user mid-click. The Mac learned this one the
        # hard way on 2026-11-28.
        if card.window is None:
            found = _focused_box()
            if found is None:
                badge.hide()
                state["where"] = state["box"] = None
            else:
                element, rect, text = found
                count, checked = suggestion_count(text)
                state["box"] = (element, rect, text)
                if (rect, count, checked) != state["where"]:
                    badge.show(rect, count, checked)
                    state["where"] = (rect, count, checked)
        root.after(int(POLL_SECONDS * 1000), tick)

    root.after(0, tick)
    if seconds:
        root.after(int(seconds * 1000), root.quit)
    root.mainloop()
    badge.destroy()
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    # The AI runs in a second copy of this program so a compress never
    # freezes the badge; local_model starts it with this flag.
    if "--inference-worker" in argv:
        import local_model
        local_model.run_inference_worker()
        return 0
    if "--download-model" in argv:
        import local_model
        ok, err = local_model.download_model()
        print("AI model downloaded" if ok else "download failed: %s" % err)
        return 0 if ok else 1
    parser = argparse.ArgumentParser(description="Comprsly for Linux")
    parser.add_argument("--check", action="store_true",
                        help="say what works here and what does not")
    parser.add_argument("--badge-once", action="store_true",
                        help="draw the badge once, report, and exit")
    parser.add_argument("--card-once", action="store_true",
                        help="open the review card once, report, and exit")
    parser.add_argument("--seconds", type=float, default=0.0,
                        help="how long to stay up; 0 means until you quit")
    args = parser.parse_args(argv)

    if platform_linux.session_type() == "wayland" and not args.check:
        print("Comprsly cannot place its badge on Wayland. Run --check for "
              "the detail.")
        return 3

    if args.check:
        # Before configure_storage on purpose: --check is what somebody runs
        # when Comprsly is not working, and a command that answers "this
        # cannot run here" should not leave a data directory behind as it
        # says so.
        return check()
    configure_storage()
    if args.badge_once:
        return badge_once(args.seconds or 6.0)
    if args.card_once:
        return card_once(args.seconds or 20.0)
    # Zero means forever, which is what the product does. Only the smoke run
    # asks for a number, and it would be a poor product that stopped watching
    # after six seconds because that was a convenient default for a test.
    return watch(args.seconds or None)


if __name__ == "__main__":
    sys.exit(main())
