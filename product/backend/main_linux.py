"""Comprsly on Linux: watch the focused text box, draw the badge on it.

The Linux twin of main_mac.py, and deliberately smaller than it. The review
card is not wired up here: that is the next pair. What this does is the half
that has to work first, which is seeing the box and putting the badge on it.

    python3 main_linux.py --check          say what works and what does not
    python3 main_linux.py --badge-once     draw the badge, report, exit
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
import suggestion_engine
import platform_linux
from platform_linux import accessibility, paths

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


def watch(seconds=None):
    """The product: follow the focused text box and keep the badge on it."""
    import tkinter as tk

    root = tk.Tk()
    root.withdraw()
    linux_badge.configure_art()
    badge = linux_badge.LinuxBadge(root)
    state = {"where": None}

    def tick():
        found = _focused_box()
        if found is None:
            badge.hide()
            state["where"] = None
        else:
            _element, rect, text = found
            count, checked = suggestion_count(text)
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
    parser = argparse.ArgumentParser(description="Comprsly for Linux")
    parser.add_argument("--check", action="store_true",
                        help="say what works here and what does not")
    parser.add_argument("--badge-once", action="store_true",
                        help="draw the badge once, report, and exit")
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
    # Zero means forever, which is what the product does. Only the smoke run
    # asks for a number, and it would be a poor product that stopped watching
    # after six seconds because that was a convenient default for a test.
    return watch(args.seconds or None)


if __name__ == "__main__":
    sys.exit(main())
