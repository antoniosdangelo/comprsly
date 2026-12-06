"""Everyday apps: which ones turn on, and which boxes are never touched."""

import unittest

import everyday_apps as ea


class Box:
    def __init__(self, cls="Chrome_RenderWidgetHostHWND", password=False, broken=False):
        self.ClassName = cls
        self._password = password
        self._broken = broken

    def GetPropertyValue(self, prop):
        if self._broken:
            raise OSError("gone")
        return self._password if prop == 30019 else None


class WhichApps(unittest.TestCase):
    def test_listed_apps_are_on_by_default(self):
        self.assertEqual("slack", ea.app_for("slack.exe", {}))
        self.assertEqual("outlook", ea.app_for("olk.exe", {}))
        self.assertEqual("web", ea.app_for("msedge.exe", {}))

    def test_switch_off_means_off(self):
        self.assertIsNone(ea.app_for("slack.exe", {"cat_slack": False}))

    def test_unlisted_apps_stay_off(self):
        for exe in ("winword.exe", "excel.exe", "code.exe", "notepad.exe", None):
            self.assertIsNone(ea.app_for(exe, {}))

    def test_every_listed_app_has_a_switch(self):
        self.assertEqual(set(ea.APPS), set(ea._PROCESSES.values()))


class OffLimits(unittest.TestCase):
    def test_normal_box_is_fine(self):
        self.assertFalse(ea.is_off_limits(Box()))

    def test_password_box(self):
        self.assertTrue(ea.is_off_limits(Box(password=True)))

    def test_address_bar(self):
        self.assertTrue(ea.is_off_limits(Box(cls="OmniboxViewViews")))

    def test_unknown_fails_closed(self):
        self.assertTrue(ea.is_off_limits(None))
        self.assertTrue(ea.is_off_limits(Box(broken=True)))


if __name__ == "__main__":
    unittest.main()
