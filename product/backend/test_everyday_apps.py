"""Everyday apps: which ones turn on, and which boxes are never touched."""

import unittest

import everyday_apps as ea


class Box:
    def __init__(
        self, cls="", password=False, broken=False, value=True, read_only=False, kind=50004
    ):
        self.ClassName = cls
        self.ControlType = kind
        self._props = {30019: password, 30040: True, 30043: value, 30046: read_only}
        self._broken = broken

    def GetPropertyValue(self, prop):
        if self._broken:
            raise OSError("gone")
        return self._props[prop]


class WhichApps(unittest.TestCase):
    def test_listed_apps_are_on_by_default(self):
        self.assertEqual("slack", ea.app_for("slack.exe", {}))
        self.assertEqual("teams", ea.app_for("ms-teams.exe", {}))
        self.assertEqual("web", ea.app_for("msedge.exe", {}))

    def test_switch_off_means_off(self):
        self.assertIsNone(ea.app_for("slack.exe", {"cat_slack": False}))

    def test_unlisted_apps_stay_off(self):
        for exe in (
            "winword.exe",
            "outlook.exe",
            "notion.exe",
            "excel.exe",
            "code.exe",
            "notepad.exe",
            None,
        ):
            self.assertIsNone(ea.app_for(exe, {}))

    def test_every_listed_app_has_a_switch(self):
        self.assertEqual(set(ea.APPS), set(ea._PROCESSES.values()))


class OffLimits(unittest.TestCase):
    def test_normal_box_is_fine(self):
        self.assertFalse(ea.is_off_limits(Box(), "web"))

    def test_password_box(self):
        self.assertTrue(ea.is_off_limits(Box(password=True), "web"))

    def test_address_bar(self):
        self.assertTrue(ea.is_off_limits(Box(cls="OmniboxViewViews"), "web"))

    def test_text_you_can_only_read(self):
        self.assertTrue(ea.is_off_limits(Box(read_only=True), "web"))
        self.assertTrue(ea.is_off_limits(Box(value=False), "web"))

    def test_rich_message_box_only_in_chat_apps(self):
        composer = Box(cls="", value=False, kind=50026)
        self.assertFalse(ea.is_off_limits(composer, "slack"))
        self.assertTrue(ea.is_off_limits(composer, "web"))
        page = Box(value=False, kind=50030)
        self.assertTrue(ea.is_off_limits(page, "slack"))

    def test_unknown_fails_closed(self):
        self.assertTrue(ea.is_off_limits(None, "web"))
        self.assertTrue(ea.is_off_limits(Box(broken=True), "web"))


class CompressOnlyForPromptsOnMacAndLinux(unittest.TestCase):
    def test_ai_apps_tabs_and_terminals(self):
        import card_steps as cs

        self.assertTrue(cs.compress_here("Claude", ""))
        self.assertTrue(cs.compress_here("Firefox", "New chat - Claude"))
        self.assertTrue(cs.compress_here("Terminal", "zsh", in_ai_terminal=True))

    def test_everyday_apps_get_fixes_only(self):
        import card_steps as cs

        self.assertFalse(cs.compress_here("Mail", "Re: lunch"))
        self.assertFalse(cs.compress_here("Slack", "general - Acme"))
        self.assertFalse(cs.compress_here("Firefox", "Grok vs Claude benchmarks : r/LocalLLaMA"))
        self.assertFalse(cs.compress_here("Terminal", "zsh"))


if __name__ == "__main__":
    unittest.main()
