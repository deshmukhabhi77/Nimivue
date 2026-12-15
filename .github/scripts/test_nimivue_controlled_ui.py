#!/usr/bin/env python3
"""Offline regression checks for CI UI selectors and fail-closed gates."""
import pathlib
import runpy
import tempfile
import types
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

M = runpy.run_path(str(pathlib.Path(__file__).with_name("nimivue-controlled-ui.py")))
PKG, SYS, INSTALLER = M["PKG"], M["SYSTEM_UI"], "com.android.packageinstaller"


def node(text="", package=PKG, clickable=False, enabled=True, bounds="[10,20][50,60]"):
    return ET.Element("node", {"text": text, "package": package, "clickable": str(clickable).lower(),
                               "enabled": str(enabled).lower(), "bounds": bounds})


def tree(*nodes):
    root = ET.Element("hierarchy")
    root.extend(nodes)
    return root


def dialog(version="8164", package=PKG):
    button = node(package=package, clickable=True, bounds="[745,971][897,1097]")
    button.append(node("OK", package, bounds="[796,1007][846,1060]"))
    return tree(node("Updated to v1.0.0-beta." + version, package), node("What's new", package), button)


def report(number=31201, title=M["AVAILABLE"], body="Build 1025", package=PKG, active=True):
    heading = "Notification List:" if active else "Snoozed notifications:"
    return (f"  {heading}\n    NotificationRecord(0x1: pkg={package} user=UserHandle{{0}} id={number} tag=null)\n"
            f"      android.title=String ({title})\n      android.text=String ({body})\n  Ranking Config:\n")


class Selectors(unittest.TestCase):
    def test_observed_startup_dialog(self):
        self.assertEqual(M["startup_ok"](dialog()), (821, 1034))

    def test_after_upgrade_dialog(self):
        self.assertEqual(M["startup_ok"](dialog("8166")), (821, 1034))

    def test_other_app_dialog_not_dismissed(self):
        self.assertIsNone(M["startup_ok"](dialog(package=SYS)))

    def test_arbitrary_ok_not_dismissed(self):
        self.assertIsNone(M["startup_ok"](tree(node("OK", clickable=True))))

    def test_disabled_button_not_tapped(self):
        root = dialog()
        root[-1].set("enabled", "false")
        self.assertIsNone(M["startup_ok"](root))

    def test_requires_changelog_context(self):
        root = dialog()
        root.remove(root[1])
        self.assertIsNone(M["startup_ok"](root))

    def test_more_selector_rejects_non_app(self):
        self.assertIsNone(M["point"](tree(node("More", SYS, True)), "More", clickable=True))

    def test_non_clickable_text_not_tapped(self):
        self.assertIsNone(M["point"](tree(node("More")), "More", clickable=True))

    def test_zero_bounds_rejected(self):
        self.assertIsNone(M["point"](tree(node("More", clickable=True, bounds="[0,0][0,0]")), "More"))

    def test_exact_system_ui_notification_target(self):
        root = tree(node(M["READY"], clickable=True), node(M["READY"], SYS, True))
        self.assertEqual(M["point"](root, M["READY"], packages=(SYS,), clickable=True), (30, 40))

    def test_valid_active_notification(self):
        self.assertTrue(M["active_notification"](report(), 31201, M["AVAILABLE"], "Build 1025"))

    def test_wrong_build_rejected(self):
        self.assertFalse(M["active_notification"](report(), 31201, M["AVAILABLE"], "Build 1026"))

    def test_wrong_notification_id_rejected(self):
        self.assertFalse(M["active_notification"](report(), 31203, M["AVAILABLE"]))

    def test_foreign_app_notification_rejected(self):
        self.assertFalse(M["active_notification"](report(package="other.app"), 31201, M["AVAILABLE"]))

    def test_archived_notification_rejected(self):
        value = "  Notification List:\n  Ranking Config:\n" + report(active=False)
        self.assertFalse(M["active_notification"](value, 31201, M["AVAILABLE"]))

    def test_install_button_requires_exact_app_label_and_system_package(self):
        root = tree(node("Nimivue Beta", INSTALLER), node("Update", INSTALLER, True))
        self.assertEqual(M["installer_confirmation"](root), (30, 40))
        self.assertIsNone(M["installer_confirmation"](tree(node("Other App", INSTALLER), node("Update", INSTALLER, True))))
        self.assertIsNone(M["installer_confirmation"](tree(node("Nimivue Beta"), node("Update", clickable=True))))

    def test_startup_dismisses_before_accessing_more(self):
        with tempfile.TemporaryDirectory() as directory:
            driver = M["Driver"](types.SimpleNamespace(evidence=pathlib.Path(directory)))
            driver.hierarchy = Mock(side_effect=[dialog(), tree(node("More", clickable=True))])
            driver.press = Mock()
            def wait(predicate, *args):
                self.assertFalse(predicate())
                return predicate()
            driver.wait = wait
            driver.startup()
            driver.press.assert_called_once_with((821, 1034))


if __name__ == "__main__":
    unittest.main(verbosity=2)
