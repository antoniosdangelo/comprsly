"""Everyday apps: spelling and grammar only, never Compress.

AI apps and AI terminals are recognised in main.py (app_label_for). This is
the second, smaller list: the apps people write ordinary messages in. Each
one is its own Settings switch, on by default.
"""

# Settings id -> (label, blurb). Order is the order Settings shows them.
APPS = {
    "outlook": ("Outlook", "Emails in the Outlook app, new and classic."),
    "slack": ("Slack", "Messages in the Slack app."),
    "teams": ("Microsoft Teams", "Chats and posts in the Teams app."),
    "discord": ("Discord", "Messages in the Discord app."),
    "notion": ("Notion", "Pages and comments in the Notion app."),
    "web": (
        "Web pages in Chrome and Edge",
        "Gmail, Outlook on the web, forms and comment boxes. Never the address bar.",
    ),
}

_PROCESSES = {
    "outlook.exe": "outlook",
    "olk.exe": "outlook",  # the new Outlook
    "slack.exe": "slack",
    "ms-teams.exe": "teams",
    "teams.exe": "teams",
    "discord.exe": "discord",
    "notion.exe": "notion",
    "chrome.exe": "web",
    "msedge.exe": "web",
}

# Chromium's address bar. Typing a search there is not writing.
_ADDRESS_BAR_CLASSES = {"OmniboxViewViews"}

# UIA_IsPasswordPropertyId
_IS_PASSWORD = 30019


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


def is_off_limits(control):
    """Password boxes and the address bar are never read or written.
    Fails closed: if the box can't be asked, it is treated as off limits."""
    if control is None:
        return True
    try:
        if control.ClassName in _ADDRESS_BAR_CLASSES:
            return True
        return bool(control.GetPropertyValue(_IS_PASSWORD))
    except Exception:
        return True
