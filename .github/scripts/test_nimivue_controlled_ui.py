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
        self.assertEqual(M["startup_ok"](dialog()), (821, 1033))

    def test_1_0_1_changelog_title(self):
        root = dialog()
        root[0].set("text", "Updated to v1.0.1")
        self.assertEqual(M["startup_ok"](root), (821, 1033))
        root[0].set("text", "Updated to v1.0.2")
        self.assertIsNone(M["startup_ok"](root))

    def test_after_upgrade_dialog(self):
        self.assertEqual(M["startup_ok"](dialog("8166")), (821, 1033))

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
        root = ET.parse(pathlib.Path(__file__).with_name("fixtures") / "nimivue-14.1.6-installer.xml").getroot()
        self.assertEqual(M["installer_confirmation"](root, M["safe_viewport"](1080, 1920)), (877, 1064))
        title = next(n for n in root.iter("node") if n.get("resource-id") == "android:id/alertTitle")
        title.set("text", "Nimivue Beta")
        self.assertEqual(M["installer_confirmation"](root), (877, 1064))
        title.set("text", "Other App")
        self.assertIsNone(M["installer_confirmation"](root))

    def test_installer_rejects_wrong_package_fresh_install_disabled_and_cancel(self):
        fixture = pathlib.Path(__file__).with_name("fixtures") / "nimivue-14.1.6-installer.xml"
        for resource, attr, value in (
            ("android:id/alertTitle", "package", PKG),
            (INSTALLER + ":id/install_confirm_question_update", "text", "Do you want to install this app?"),
            (INSTALLER + ":id/install_confirm_question_update", "resource-id", INSTALLER + ":id/install_confirm_question"),
            ("android:id/button1", "enabled", "false"),
            ("android:id/button1", "text", "CANCEL"),
            ("android:id/button1", "package", PKG),
        ):
            with self.subTest(resource=resource, attr=attr, value=value):
                root = ET.parse(fixture).getroot()
                target = next(n for n in root.iter("node") if n.get("resource-id") == resource)
                target.set(attr, value)
                self.assertIsNone(M["installer_confirmation"](root))

    def test_stable_candidate_changelog_title(self):
        root = dialog()
        root[0].set("text", "Updated to v1.0.0")
        self.assertEqual(M["startup_ok"](root), (821, 1033))

    def test_startup_dismisses_before_accessing_more(self):
        with tempfile.TemporaryDirectory() as directory:
            driver = M["Driver"](types.SimpleNamespace(evidence=pathlib.Path(directory)))
            driver.hierarchy = Mock(side_effect=[dialog(), tree(node("More", clickable=True))])
            driver.viewport = Mock(return_value=(0, 0, 1080, 1790))
            driver.guard = Mock()
            driver.action = Mock()
            def wait(predicate, *args):
                self.assertFalse(predicate())
                return predicate()
            driver.wait = wait
            driver.startup()
            driver.action.assert_called_once()
            self.assertEqual(driver.action.call_args.args[1:], ((821, 1033), "changelog OK"))


class NavigationGuards(unittest.TestCase):
    def test_label_not_ancestor_center(self):
        parent = node(clickable=True, bounds="[0,100][1080,1920]")
        parent.append(node("Check for updates", bounds="[100,300][600,350]"))
        self.assertEqual(M["point"](tree(parent), "Check for updates", clickable=True,
                         viewport=M["safe_viewport"](1080, 1920)), (350, 325))

    def test_bottom_navigation_rejected(self):
        root = tree(node("About", clickable=True, bounds="[200,1800][800,1910]"))
        self.assertIsNone(M["point"](root, "About", clickable=True,
                          viewport=M["safe_viewport"](1080, 1920)))

    def test_clipped_label_uses_safe_intersection(self):
        root = tree(node("About", clickable=True, bounds="[100,1740][900,1830]"))
        self.assertEqual(M["point"](root, "About", clickable=True,
                         viewport=M["safe_viewport"](1080, 1920)), (500, 1756))

    def test_disjoint_parent_rejected(self):
        parent = node(clickable=True, bounds="[0,0][100,100]")
        parent.append(node("About", bounds="[200,300][250,350]"))
        self.assertIsNone(M["point"](tree(parent), "About", clickable=True))

    def test_disabled_intermediate_rejected(self):
        parent = node(clickable=True)
        middle = node(enabled=False)
        middle.append(node("About"))
        parent.append(middle)
        self.assertIsNone(M["point"](tree(parent), "About", clickable=True))

    def test_read_only_status_remains_readable(self):
        root = tree(node(M["AVAILABLE"], enabled=False))
        self.assertIsNotNone(M["point"](root, M["AVAILABLE"]))
        self.assertIsNone(M["point"](root, M["AVAILABLE"], clickable=True))

    def test_giant_merged_clickable_rejected(self):
        self.assertIsNone(M["point"](tree(node("About", clickable=True, bounds="[0,0][1080,1920]")),
                          "About", clickable=True, viewport=M["safe_viewport"](1080, 1920)))

    def test_landscape_fails(self):
        with self.assertRaises(RuntimeError):
            M["safe_viewport"](1920, 1080)

    def test_activity_focus_and_launcher(self):
        main = M["MAIN"]
        for component in (main, "com.android.launcher3/.uioverrides.QuickstepLauncher"):
            window, resumed = M["foreground"](f"  mCurrentFocus=Window{{1 u0 {component}}}",
                f"  mResumedActivity: ActivityRecord{{2 u0 {component} t7}}")
            self.assertEqual(resumed, component)
            self.assertEqual(M["focus_allowed"](window, resumed, (PKG,)), component == main)

    def test_notification_shade_with_app_resumed(self):
        w, a = M["foreground"]("  mCurrentFocus=Window{1 u0 NotificationShade}",
                               f"  topResumedActivity=ActivityRecord{{2 u0 {M['MAIN']} t7}}")
        self.assertTrue(M["focus_allowed"](w, a, (SYS,)))
        self.assertFalse(M["focus_allowed"](w, a, (PKG,)))

    def test_wrong_resumed_activity_rejected(self):
        self.assertFalse(M["focus_allowed"](PKG, PKG + "/.WrongActivity", (PKG,)))
        self.assertFalse(M["focus_allowed"](PKG, None, (PKG,)))

    def test_installer_focus(self):
        self.assertTrue(M["focus_allowed"](INSTALLER, INSTALLER + "/.InstallStart", (INSTALLER,)))
        self.assertFalse(M["focus_allowed"](INSTALLER, M["MAIN"], (INSTALLER,)))

    def test_more_and_about_distinct(self):
        more = tree(node("Downloaded only"), node("Incognito mode"), node("About", clickable=True))
        about = tree(node("About"), node("Version"), node("Publisher"))
        self.assertTrue(M["more_screen"](more))
        self.assertFalse(M["about_screen"](more))
        self.assertTrue(M["about_screen"](about))
        self.assertFalse(M["more_screen"](about))

    def test_updater_requires_version_and_title(self):
        root = tree(node("Check for updates"), node("Installed version: beta (build 1023)"), node(M["AVAILABLE"]))
        self.assertTrue(M["updater_screen"](root, 1023))
        self.assertFalse(M["updater_screen"](root, 1025))
        self.assertFalse(M["updater_screen"](tree(node("Check for updates"), node(M["AVAILABLE"])), 1023))

    def test_action_checks_before_and_after_tap(self):
        with tempfile.TemporaryDirectory() as directory:
            driver = M["Driver"](types.SimpleNamespace(evidence=pathlib.Path(directory)))
            driver.guard = Mock()
            driver.snapshot = Mock()
            driver.press = Mock()
            root = tree(node("About", clickable=True))
            driver.action(root, (30, 40), "About")
            self.assertEqual([c.args[0] for c in driver.guard.call_args_list], ["About before", "About after"])
            driver.press.assert_called_once_with((30, 40))
            self.assertEqual(driver.snapshot.call_count, 2)

    def test_foreground_loss_stops_before_tap(self):
        with tempfile.TemporaryDirectory() as directory:
            driver = M["Driver"](types.SimpleNamespace(evidence=pathlib.Path(directory)))
            driver.guard = Mock(side_effect=RuntimeError("Unexpected foreground"))
            driver.press = Mock()
            with self.assertRaises(RuntimeError):
                driver.action(tree(node("About")), (30, 40), "About")
            driver.press.assert_not_called()

    def test_after_tap_foreground_loss_stops_navigation(self):
        with tempfile.TemporaryDirectory() as directory:
            driver = M["Driver"](types.SimpleNamespace(evidence=pathlib.Path(directory)))
            driver.guard = Mock(side_effect=[None, RuntimeError("Unexpected foreground")])
            driver.snapshot = Mock()
            driver.press = Mock()
            with self.assertRaises(RuntimeError):
                driver.action(tree(node("About")), (30, 40), "About")
            driver.press.assert_called_once()
            self.assertEqual(driver.snapshot.call_count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
