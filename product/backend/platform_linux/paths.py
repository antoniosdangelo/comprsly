r"""Where Comprsly keeps its files on Linux.

Windows uses %LOCALAPPDATA%\Comprsly and macOS ~/Library/Application Support.
Linux has a written convention for this, the XDG Base Directory spec, and it
is worth following exactly rather than dropping a dotfile in the home
directory: a user who has set XDG_DATA_HOME has usually done so because they
back that directory up or sync it, and ignoring it breaks a promise the rest
of their desktop keeps.

engine/storage.py takes these through configure(), so nothing in the shared
engine ever learns an operating system's folder layout.
"""

import os

APP_NAME = "Comprsly"


def support_dir():
    """$XDG_DATA_HOME/Comprsly, or ~/.local/share/Comprsly. Does not create it.

    Not created merely by asking, for the reason the Mac one records: the
    Windows test run asks this question too, and a function that creates a
    directory as a side effect of being asked leaves litter in the home
    folder of whoever runs the tests.
    """
    base = os.environ.get("XDG_DATA_HOME")
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, APP_NAME)


def ensure_support_dir():
    """Create the support directory and return it. Called once at startup."""
    base = support_dir()
    os.makedirs(base, exist_ok=True)
    return base


def asset_path(name):
    """A file from frontend/assets, wherever it ended up.

    An AppImage unpacks its payload to a temporary mount and PyInstaller
    points sys._MEIPASS at it; a source tree keeps the assets in
    product/frontend/assets. badge_art.configure() takes this so the shared
    drawing code never learns either layout.
    """
    import sys

    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        base = os.path.join(os.path.dirname(backend), "frontend")
    return os.path.join(base, "assets", name)


def log_path():
    return os.path.join(support_dir(), "debug.log")


def storage_paths():
    """The four values engine.storage.configure wants, Linux flavoured."""
    d = support_dir()
    return {
        "log_dir": d,
        "settings_path": os.path.join(d, "settings.json"),
        "history_path": os.path.join(d, "history.json"),
        "badge_position_path": os.path.join(d, "badge_position.json"),
    }
