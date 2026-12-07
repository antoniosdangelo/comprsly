"""Everyday apps: spelling and grammar only, never Compress.

AI apps and AI terminals are recognised in main.py (app_label_for). This is
the second, smaller list: the apps people write ordinary messages in. Each
one is its own Settings switch, on by default.

Email bodies, Notion pages and Word wait for a later release: they hold
formatting and quoted replies that writing plain text back would flatten.
"""

# Settings id -> (label, blurb). Order is the order Settings shows them.
APPS = {
    "slack": ("Slack", "Messages in the Slack app."),
    "teams": ("Microsoft Teams", "Chats and posts in the Teams app."),
    "discord": ("Discord", "Messages in the Discord app."),
    "web": (
        "Web pages in Chrome and Edge",
        "Plain text boxes: forms, comments, email subject lines. Never the address bar.",
    ),
}

_PROCESSES = {
    "slack.exe": "slack",
    "ms-teams.exe": "teams",
    "teams.exe": "teams",
    "discord.exe": "discord",
    "chrome.exe": "web",
    "msedge.exe": "web",
}

# Chat composers are rich text boxes, the same kind as Claude's and ChatGPT's,
# so Apply writes into them the way it already does there.
CHAT_APPS = {"slack", "teams", "discord"}

# Chromium's address bar. Typing a search there is not writing.
_ADDRESS_BAR_CLASSES = {"OmniboxViewViews"}

# UIA ids
_IS_PASSWORD = 30019
_HAS_TEXT = 30040  # IsTextPatternAvailable
_HAS_VALUE = 30043  # IsValuePatternAvailable
_READ_ONLY = 30046  # ValueIsReadOnly
_DOCUMENT = 50030  # a whole page or document, which is read, not typed into


def setting_key(app_id):
    return "cat_" + app_id


def app_for(process_name, settings):
    """The everyday app this process is, if its switch is on, else None."""
    app_id = _PROCESSES.get(process_name or "")
    if app_id is None or not settings.get(setting_key(app_id), True):
        return None
    return app_id


def label(app_id):
    return APPS[app_id][0]


def is_off_limits(control, app_id):
    """Never a password box, the address bar, a box scrolled out of view, or
    anything that is not a text box (a page, a dropdown, a date picker).
    On web pages only a plain box: one with nothing nested inside it. A rich
    editor (a Gmail body) reports the same writable value, but writing to it
    replaces its formatting, links and quoted reply with plain text.
    Fails closed: if the box can't be asked, it is treated as off limits."""
    if control is None:
        return True
    try:
        if (
            control.ClassName in _ADDRESS_BAR_CLASSES
            or control.GetPropertyValue(_IS_PASSWORD)
            or control.IsOffscreen
            or control.ControlType == _DOCUMENT
            or not control.GetPropertyValue(_HAS_TEXT)
        ):
            return True
        if app_id in CHAT_APPS:
            return False
        return not (
            control.GetPropertyValue(_HAS_VALUE)
            and not control.GetPropertyValue(_READ_ONLY)
            and control.GetFirstChildControl() is None
        )
    except Exception:
        return True


def active_app(process_name, settings, control, text, min_web_length):
    """The everyday app to show the badge for right now, else None.
    Web boxes wait for a real sentence, so logins, searches and ZIP fields
    stay clear; chat boxes are big enough to show it from the first word."""
    app_id = app_for(process_name, settings)
    if app_id is None:
        return None
    needed = min_web_length if app_id == "web" else 1
    if len((text or "").strip()) < needed or is_off_limits(control, app_id):
        return None
    return app_id
