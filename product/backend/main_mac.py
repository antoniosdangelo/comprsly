"""The macOS entry point.

It configures the shared engine with macOS paths, confirms Accessibility
permission, watches for the focused text box, and **draws the real badge on
it**. The badge is the product's own: the same PIL artwork Windows draws, at
the place the shared geometry puts it, through the transparency ladder in
platform_mac/window.py. See mac_badge.py.

    python main_mac.py                watch, draw the badge, open the card
    python main_mac.py --seconds 20   the same, then stop (for CI)
    python main_mac.py --check        print a one shot diagnosis and exit
    python main_mac.py --fix-once     correct the focused text box and exit
    python main_mac.py --card-once    open the real review card and wait

The review card is here now, and it is the product's own: `review_card.py`,
the same class Windows has shown since July, with macOS answering the four
questions it asks about a platform. See mac_card.py.

`--card-once` opens it on whatever text box has the caret and then waits for
a click on Apply, printing where the card and the button landed. That is what
the CI smoke run clicks, so the thing being proved is the real button on the
real card rather than the apply path called directly. `--fix-once` is still
the apply path on its own, with no window at all.

The exit code of --check says which of three different things happened, so
that a machine reading it cannot mistake one for another:

    0   the Accessibility half works
    2   macOS is withholding permission, which only a human at the Mac can give
    3   pyobjc is not installed, so the build itself is wrong
    1   something unexpected

--fix-once uses 0 for "the text was corrected" and 4 for "there was nothing
to correct", plus the same 2 and 3 above. --card-once adds 5, "the card was
shown and nobody clicked Apply".
"""

import argparse
import os
import sys

import engine.storage as storage
import platform_mac
import suggestion_engine
from platform_mac import accessibility, input, paths, processes

POLL_SECONDS = 0.7  # the same cadence the Windows watch loop uses
MIN_TEXT_LENGTH_TO_ANALYZE = 20  # main.py's value, same threshold

# Roles that hold typed text. The Windows layer asks UI Automation for an
# editable control; macOS names the roles directly.
TEXT_ROLES = {"AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"}


def configure_storage():
    """Point the shared engine at the macOS locations."""
    paths.ensure_support_dir()  # the one place that may create it
    p = paths.storage_paths()
    storage.configure(
        log_dir=p["log_dir"],
        settings_path=p["settings_path"],
        history_path=p["history_path"],
        badge_position_path=p["badge_position_path"],
        default_settings={"cat_ai_chat": True, "ai_enabled": True, "theme": "light"},
        history_max_entries=500,
    )
    return p


def suggestion_count(text):
    """How many fixes the rules found, and whether there was enough to judge.

    Below MIN_TEXT_LENGTH_TO_ANALYZE there is nothing to say yet, which is a
    different state from "checked, and it is clean" and draws a different
    badge. Same distinction main.py makes, same threshold.
    """
    if len(text.strip()) < MIN_TEXT_LENGTH_TO_ANALYZE:
        return 0, False
    return len(suggestion_engine.analyze_in_its_own_language(text)["suggestions"]), True


def diagnose():
    """One shot: say exactly what works and what does not, in plain words."""
    print("Comprsly macOS check\n")

    if not platform_mac.available():
        print("  pyobjc is not installed, so nothing below can work.")
        print("  Fix: pip install -r ../build/requirements-mac.txt")
        return 3
    print("  pyobjc: installed")
    import card_steps

    print("  " + card_steps.ai_status())

    if not accessibility.permission_granted():
        print("  Accessibility permission: NOT granted")
        print("  Comprsly cannot see any text box until this is on. Nothing")
        print("  here is broken; macOS simply returns nothing until you allow")
        print("  it, and there is no way to grant it from code.")
        print("  Fix: System Settings, Privacy and Security, Accessibility,")
        print("  then add whatever is running this (Terminal, or Comprsly.app).")
        return 2
    print("  Accessibility permission: granted")

    # The trace, printed whether it worked or not. Two CI rounds were spent
    # guessing which call was refusing and why; this is cheaper than a third.
    trace = []
    _pid, how = accessibility.focused_pid(trace)
    print("  finding the focused application:")
    for rung, note in trace:
        print("    %-36s %s" % (rung, note))
    print("  answered by: %s" % (how or "nothing, every route refused"))
    front = accessibility.frontmost()
    print("  frontmost app: %s" % (front[2] if front else "could not read it"))

    element = accessibility.focused_element()
    if element is None:
        print("  focused control: none, click into a text box and try again")
    else:
        role = accessibility.element_role(element)
        rect = accessibility.element_rect(element)
        text = accessibility.read_text(element)
        print("  focused control: %s" % role)
        print("  its rectangle: %s" % (rect,))
        print("  text length: %s" % (len(text) if text is not None else "unreadable"))
        if rect and role in TEXT_ROLES:
            import mac_badge

            badge = mac_badge.badge_rect(rect)
            print(
                "  the badge would sit at: (%d, %d) to (%d, %d)"
                % (badge.left, badge.top, badge.right, badge.bottom)
            )
            count, checked = suggestion_count(text or "")
            print(
                "  the rules found: %d suggestion(s)%s"
                % (count, "" if checked else ", too little text to judge yet")
            )

    table = processes.process_table()
    print("  processes visible: %d" % len(table))
    if front:
        cli = processes.ai_cli_under(front[0], table)
        print("  AI CLI under the front app: %s" % (cli or "none"))

    print("\n  Storage: %s" % paths.support_dir())
    return 0


def apply_to_focused():
    """Read the focused text box, run the rules, write the result back.

    The apply half of the review card, without the card. Both routes live in
    platform_mac/input.py, because the card needs the same two in the same
    order and had no business having its own copy.
    """
    element = accessibility.focused_element()
    role = accessibility.element_role(element) if element else None
    if role not in TEXT_ROLES:
        print("No text box has the caret. Click into one and try again.")
        return 4
    text = accessibility.read_text(element)
    if not text:
        print("The focused %s has no readable text." % role)
        return 4

    found = suggestion_engine.analyze_in_its_own_language(text)["suggestions"]
    fixed = suggestion_engine.apply_suggestions(text, found) if found else text
    if fixed == text:
        print("Nothing to correct in %d characters." % len(text))
        return 4

    print("  before: %s" % text)
    print("  after:  %s" % fixed)
    print("  %d suggestion(s): %s" % (len(found), ", ".join(sorted({s["label"] for s in found}))))

    how = input.write_into(element, fixed)
    if how is None:
        print("  the text could not be written back, by either route")
        return 1
    print("  written back: %s" % how)
    return 0


def card_app(seconds=None):
    """Open the real review card on the focused text box, and wait for Apply.

    The CI smoke run drives this: it prints where the card and its Apply
    button are, posts a click there, and checks the text box afterwards. What
    gets clicked is therefore the product's own button on the product's own
    card, which is the only version of this worth a screenshot.
    """
    if not accessibility.permission_granted():
        print("Accessibility permission is off; run with --check for how to fix it.")
        return 2

    element = accessibility.focused_element()
    role = accessibility.element_role(element) if element else None
    rect = accessibility.element_rect(element) if role in TEXT_ROLES else None
    if rect is None:
        print("No text box has the caret. Click into one and try again.")
        return 4
    text = accessibility.read_text(element) or ""
    analysis = suggestion_engine.analyze_in_its_own_language(text)
    if not analysis["suggestions"]:
        print("Nothing to fix in %d characters, so there is no card to show." % len(text))
        return 4

    import tkinter as tk
    import mac_card
    from platform_mac import window

    root = tk.Tk()
    root.withdraw()
    accessory = window.become_accessory_app()
    print("accessory app (no Dock icon, never activates): %s" % accessory, flush=True)
    mac_card.configure(root)

    done = {"applied": None, "text": None}

    def applied(new_text, how):
        done["applied"] = how
        done["text"] = new_text
        print("applied: %s" % how, flush=True)
        print("the text is now: %s" % new_text, flush=True)
        front = accessibility.frontmost()
        print(
            "frontmost after apply: %s" % (front[2] if front else "could not read it"), flush=True
        )
        # Done, so stop rather than sitting out the remaining timeout. Not
        # immediately: the card is mid teardown inside this very callback.
        root.after(300, stop)

    def stop():
        card.dismiss()
        root.destroy()

    card = mac_card.MacCard(root, on_applied=applied)
    card.open_on(element, rect, text, analysis)
    report_card(card, text, analysis)

    if seconds:
        root.after(int(seconds * 1000), stop)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        print("\nStopped.")
    if done["applied"] is None:
        print("nobody clicked Apply, so nothing was written", flush=True)
        return 5
    return 0


def report_card(card, text, analysis):
    """Say where the card and its Apply button really are.

    Printed rather than inferred, for the same reason the badge prints what
    the transparency ladder managed: the smoke run has to click a real button,
    and five CI rounds on the badge went to things that looked right from the
    inside.
    """
    popup, win = card.popup, card.popup.window
    print(
        "the card is reviewing %d character(s), %d suggestion(s): %s"
        % (
            len(text),
            len(analysis["suggestions"]),
            ", ".join(s["label"] for s in analysis["suggestions"]),
        ),
        flush=True,
    )
    try:
        # A full update, not update_idletasks. Measured on Windows before this
        # ever reached a Mac: with idle tasks alone the Apply button inside its
        # fixed width holder still answers 1x1 at +0+0, so the position printed
        # below would have sent the smoke run's click to the corner of the
        # screen. update() flushes the geometry pass as well.
        win.update()
        print(
            "tk says the card is at: %s mapped=%s" % (win.winfo_geometry(), win.winfo_ismapped()),
            flush=True,
        )
    except Exception as exc:
        print("tk could not place the card: %s" % exc, flush=True)
    from platform_mac import window

    print(
        "appkit says the card is: %s" % window.describe_native(win, window.tk_rect(win)), flush=True
    )
    button = getattr(popup, "_apply_btn", None)
    if button is None:
        print("there is no Apply button on this card", flush=True)
        return
    try:
        x = button.winfo_rootx() + button.winfo_width() // 2
        y = button.winfo_rooty() + button.winfo_height() // 2
        print("apply button says: %s" % button.cget("text"), flush=True)
        print("apply button is %dx%d" % (button.winfo_width(), button.winfo_height()), flush=True)
        print("apply button centre: %d,%d" % (x, y), flush=True)
    except Exception as exc:
        print("the Apply button could not be measured: %s" % exc, flush=True)


def watch(seconds=None):
    """Watch the focused text box, and draw the badge on it.

    Tk drives the clock rather than a sleep loop, because the badge is a Tk
    window and it has to keep drawing while we wait. Same 0.7s cadence.
    """
    if not accessibility.permission_granted():
        print("Accessibility permission is off; run with --check for how to fix it.")
        return 2

    import tkinter as tk
    import mac_badge
    from platform_mac import window

    import mac_card

    mac_badge.configure_art()
    root = tk.Tk()
    root.withdraw()  # the app has no window of its own
    # AFTER the root exists, because creating it is what Tk sets the policy
    # in. LSUIElement in Info.plist is not enough on its own; see
    # platform_mac/window.py.
    accessory = window.become_accessory_app()
    print("accessory app (no Dock icon, never activates): %s" % accessory, flush=True)
    mac_card.configure(root)
    card = mac_card.MacCard(
        root,
        on_applied=lambda new_text, how: print("  applied (%s): %s" % (how, new_text), flush=True),
    )
    # What the badge is for. On Windows this is PersistentBadge's own click
    # handler reaching open_suggestions; here the badge hands over whatever
    # text box it is currently drawn on.
    focused = {"element": None, "rect": None, "text": ""}

    def open_card():
        if focused["rect"] is None:
            return
        card.open_on(focused["element"], focused["rect"], focused["text"])
        print(
            "  card opened on the %s" % accessibility.element_role(focused["element"]), flush=True
        )

    badge = mac_badge.MacBadge(root, on_click=open_card)
    last = [None]
    announced = [False]
    stopping = [False]

    def tick():
        if stopping[0]:
            return
        element = accessibility.focused_element()
        role = accessibility.element_role(element) if element else None
        typing_box = role in TEXT_ROLES and not accessibility.is_password_box(element)
        rect = accessibility.element_rect(element) if typing_box else None
        if rect:
            text = accessibility.read_text(element) or ""
            focused.update(element=element, rect=rect, text=text)
            count, checked = suggestion_count(text)
            where = badge.show(rect, count, checked)
            if not announced[0]:
                # Printed the moment the window really exists, so a CI log
                # says what the ladder managed rather than what it tried.
                print("transparency: %s" % badge.transparency, flush=True)
                print("kept on top: %s" % badge.floated, flush=True)
                print("tk says the badge is at: %s" % badge.placed, flush=True)
                print("appkit says the badge is: %s" % badge.native, flush=True)
                announced[0] = True
            now = (role, rect, len(text), count, checked)
            if now != last[0]:
                print(
                    "  %-14s rect=%s  %d characters  %d suggestion(s)  "
                    "badge at (%d, %d) %dx%d"
                    % (
                        role,
                        rect,
                        len(text),
                        count,
                        where.left,
                        where.top,
                        where.right - where.left,
                        where.bottom - where.top,
                    ),
                    flush=True,
                )
                last[0] = now
        elif card.window is not None or accessibility.focused_pid()[0] == os.getpid():
            # The second half: pressing the badge activates us BEFORE the
            # release runs on_click and the card exists. A tick landing in
            # that gap used to see no text box, hide the badge and forget the
            # box, so the click opened nothing. One click in four on CI,
            # 2026-12-01; more for anyone who holds the button longer.
            #
            # The caret is ours, because clicking the badge activated us.
            # Hiding the badge and forgetting the text box here would take
            # the badge off screen the instant the card opened, and leave the
            # card applying to a box nobody remembers. Both stay until the
            # card is gone; see mac_card.py on why the click activates us.
            pass
        else:
            badge.hide()
            focused.update(element=None, rect=None, text="")
            if last[0] is not None:
                print("  (left the text box)", flush=True)
                last[0] = None
        root.after(int(POLL_SECONDS * 1000), tick)

    def stop():
        """Stop ticking BEFORE tearing the window down. A poll that fires
        into a half destroyed Tk interpreter raises, and a traceback at the
        end of a CI run reads as a failure however clean the run was."""
        stopping[0] = True
        root.destroy()

    print("Watching. Ctrl+C to stop.\n", flush=True)
    root.after(0, tick)
    if seconds:
        root.after(int(seconds * 1000), stop)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        print("\nStopped.")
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
    parser = argparse.ArgumentParser(description="Comprsly for macOS")
    parser.add_argument("--check", action="store_true", help="print a one shot diagnosis and exit")
    parser.add_argument(
        "--fix-once", action="store_true", help="correct the focused text box and exit"
    )
    parser.add_argument(
        "--card-once", action="store_true", help="open the review card and wait for Apply"
    )
    parser.add_argument(
        "--seconds", type=float, default=None, help="watch for this long, then stop"
    )
    args = parser.parse_args(argv)

    configure_storage()
    if args.check:
        return diagnose()
    if args.fix_once or args.card_once:
        if not platform_mac.available():
            print("pyobjc is not installed.")
            return 3
        if not accessibility.permission_granted():
            print("Accessibility permission is off; run with --check for how to fix it.")
            return 2
        if args.card_once:
            return card_app(args.seconds or 30)
        return apply_to_focused()
    return watch(args.seconds)


if __name__ == "__main__":
    sys.exit(main())
