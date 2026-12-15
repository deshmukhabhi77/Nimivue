#!/usr/bin/env python3
"""Drive real signed APKs on the disposable CI emulator; importable for offline tests."""
import argparse
import pathlib
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PKG = "com.dhiyugata.nimivue.beta"
MAIN = PKG + "/eu.kanade.tachiyomi.ui.main.MainActivity"
SYSTEM_UI = "com.android.systemui"
INSTALLERS = {"com.android.packageinstaller", "com.google.android.packageinstaller",
              "com.android.permissioncontroller", "com.google.android.permissioncontroller"}
AVAILABLE = "Nimivue beta update available"
FAILED = "Update could not be downloaded or verified. Try again."
READY = "Update ready to install"
CURRENT = "No newer compatible beta is available on the official channel."
REMOTE_XML = "/sdcard/nimivue-ci-window.xml"


def normalized(value):
    return " ".join(value.split()).casefold()


def point(root, *names, packages=(PKG,), clickable=False):
    matches = {normalized(name) for name in names}
    parents = {child: node for node in root.iter() for child in node}
    for node in root.iter("node"):
        if node.get("package") not in packages or node.get("enabled") == "false":
            continue
        if not any(normalized(node.get(key, "")) in matches for key in ("text", "content-desc")):
            continue
        target = node
        if clickable:
            while target is not None and target.get("clickable") != "true":
                target = parents.get(target)
            if target is None or target.get("package") not in packages or target.get("enabled") == "false":
                continue
        bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", target.get("bounds", ""))
        if bounds:
            x1, y1, x2, y2 = map(int, bounds.groups())
            if x2 > x1 and y2 > y1:
                return ((x1 + x2) // 2, (y1 + y2) // 2)
    return None


def startup_ok(root):
    # Exact observed Nimivue changelog dialog, not arbitrary OK/permission prompts.
    title = any(n.get("package") == PKG and
                re.fullmatch(r"Updated to v1\.0\.0-beta\.\d+", n.get("text", ""))
                for n in root.iter("node"))
    if title and point(root, "What's new"):
        return point(root, "OK", clickable=True)
    return None


def active_notification(report, number, title, body=None):
    # Only the active list; ignore archived/snoozed notifications and other apps.
    lines = report.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == "Notification List:"), None)
    if start is None:
        return False
    indent = len(lines[start]) - len(lines[start].lstrip())
    active = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        active.append(line)
    for record in re.split(r"(?m)^\s*NotificationRecord\(", "\n".join(active))[1:]:
        header = record.splitlines()[0]
        if (re.search(r"\bpkg=" + re.escape(PKG) + r"\s", header) and
                re.search(r"\bid=" + str(number) + r"\s", header) and
                "android.title=String (" + title + ")" in record and
                (body is None or "android.text=String (" + body + ")" in record)):
            return True
    return False


def installer_confirmation(root):
    # No blind tap on an app's own 'Install update' row.
    if not point(root, "Nimivue Beta", packages=INSTALLERS):
        return None
    return point(root, "Update", "Install", packages=INSTALLERS, clickable=True)


class Driver:
    def __init__(self, args):
        self.args = args
        self.out = args.evidence
        self.out.mkdir(parents=True, exist_ok=True)

    def adb(self, *params, timeout=60, check=True):
        return subprocess.run(["adb", *params], check=check, capture_output=True,
                              text=True, timeout=timeout).stdout

    def shell(self, *params, **kwargs):
        return self.adb("shell", *params, **kwargs).strip()

    def wait(self, predicate, label, seconds=150):
        stop = time.monotonic() + seconds
        while time.monotonic() < stop:
            try:
                result = predicate()
                if result:
                    print("PASS:", label, flush=True)
                    return result
            except (subprocess.SubprocessError, ET.ParseError):
                pass
            time.sleep(2)
        raise RuntimeError("Timed out: " + label)

    def hierarchy(self):
        self.shell("rm", "-f", REMOTE_XML, timeout=10)
        self.shell("uiautomator", "dump", REMOTE_XML, timeout=20)
        return ET.fromstring(self.adb("exec-out", "cat", REMOTE_XML, timeout=10))

    def press(self, coords):
        self.shell("input", "tap", str(coords[0]), str(coords[1]))
        time.sleep(1)

    def locate(self, *names, packages=(PKG,), clickable=False):
        return point(self.hierarchy(), *names, packages=packages, clickable=clickable)

    def tap(self, *names, packages=(PKG,), seconds=120):
        self.press(self.wait(lambda: self.locate(*names, packages=packages, clickable=True),
                             "UI: " + " / ".join(names), seconds))

    def swipe(self):
        dimensions = re.findall(r"(\d+)x(\d+)", self.shell("wm", "size"))
        width, height = map(int, dimensions[-1])
        self.shell("input", "swipe", str(width // 2), str(height * 3 // 4),
                   str(width // 2), str(height // 3), "350")
        time.sleep(1)

    def tap_scroll(self, *names):
        for _ in range(8):
            try:
                coords = self.locate(*names, clickable=True)
                if coords:
                    self.press(coords)
                    return
            except (subprocess.SubprocessError, ET.ParseError):
                pass
            self.swipe()
        raise RuntimeError("UI not found after scrolling: " + str(names))

    def screenshot(self, name):
        with (self.out / (name + ".png")).open("wb") as stream:
            subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=stream,
                           check=True, timeout=20)
        (self.out / (name + ".xml")).write_text(ET.tostring(self.hierarchy(), encoding="unicode"))

    def notification(self, number, title, body=None):
        return active_notification(self.shell("dumpsys", "notification", "--noredact", timeout=20),
                                   number, title, body)

    def version(self):
        report = self.shell("dumpsys", "package", PKG)
        match = re.search(r"\bversionCode=(\d+)", report)
        return int(match.group(1)) if match else None

    def startup(self):
        def home_or_dialog():
            root = self.hierarchy()
            ok = startup_ok(root)
            if ok:
                self.press(ok)
                print("Dismissed verified Nimivue changelog dialog", flush=True)
                return False
            return point(root, "More", clickable=True)
        self.wait(home_or_dialog, "startup dialog cleared and More accessible", 150)

    def update_screen(self):
        self.startup()
        self.tap("More")
        self.tap_scroll("About")
        self.tap_scroll("Check for updates")
        self.wait(lambda: self.locate(AVAILABLE, CURRENT), "update screen loaded")

    def shade(self, number, title, body=None):
        assert self.notification(number, title, body), "Expected active notification missing"
        self.shell("cmd", "statusbar", "expand-notifications")
        # The title belongs to the verified active Nimivue notification; tap only SystemUI.
        self.wait(lambda: self.locate(title, packages=(SYSTEM_UI,), clickable=True),
                  "notification shade: " + title, 90)

    def fixture_complete(self, mode):
        return "FIXTURE APK " + mode + " complete" in (self.out / "fixture.log").read_text()

    def run(self):
        assert self.version() == 1023, "Not the exact Beta #23 baseline"
        sentinel = f"/data/user/0/{PKG}/files/nimivue-ci-sentinel.txt"
        original_uid = self.shell("stat", "-c", "%u", f"/data/user/0/{PKG}")
        assert self.shell("cat", sentinel) == "beta23-test-state"
        build = f"Build {self.args.version}"
        self.shell("am", "start", "-W", "-n", MAIN)
        self.wait(lambda: self.notification(31201, AVAILABLE, build), "real background update notification", 240)
        self.update_screen()
        self.wait(lambda: self.locate(AVAILABLE) and self.locate(build), "manual check detects expected candidate")
        self.screenshot("01-manual-check")
        self.tap("Download update")
        self.wait(lambda: self.fixture_complete("bad"), "bad-checksum APK fully transferred", 240)
        self.wait(lambda: self.notification(31204, FAILED), "wrong SHA-256 rejected", 180)
        self.wait(lambda: self.locate("Download update", clickable=True), "failed worker finished", 90)
        assert not self.notification(31203, READY), "Invalid update exposed for installation"
        assert self.version() == 1023, "Invalid download changed installed app"
        self.screenshot("02-bad-checksum")
        self.args.mode.write_text("good\n")
        self.shade(31204, FAILED)
        self.tap(FAILED, packages=(SYSTEM_UI,))
        self.wait(lambda: self.fixture_complete("good"), "verified APK fully transferred", 240)
        self.wait(lambda: self.notification(31203, READY, build), "notification retry produces verified installer", 240)
        self.shade(31203, READY, build)
        self.screenshot("03-ready-notification")
        self.tap(READY, packages=(SYSTEM_UI,))
        self.press(self.wait(lambda: installer_confirmation(self.hierarchy()),
                             "Android installer confirms Nimivue update", 120))
        self.wait(lambda: self.version() == self.args.version, "Android installed higher version without uninstall", 180)
        assert self.shell("cat", sentinel) == "beta23-test-state", "Private test state lost"
        assert self.shell("stat", "-c", "%u", f"/data/user/0/{PKG}") == original_uid, "App UID changed"
        print("PASS: app-private sentinel and UID preserved", flush=True)
        self.shell("input", "keyevent", "KEYCODE_HOME")
        self.shell("am", "force-stop", PKG)
        self.shell("am", "start", "-W", "-n", MAIN)
        self.update_screen()
        self.wait(lambda: self.locate(CURRENT), "same version not offered again")
        self.screenshot("04-current-version")
        print("PASS: controlled update completed via actual Android installer", flush=True)

    def evidence(self):
        for name, capture in (
            ("package.txt", lambda: self.shell("dumpsys", "package", PKG, check=False)),
            ("notification.txt", lambda: self.shell("dumpsys", "notification", "--noredact", check=False)),
            ("logcat.txt", lambda: self.adb("logcat", "-d", "-t", "1200", check=False)),
        ):
            try:
                (self.out / name).write_text(capture())
            except (OSError, subprocess.SubprocessError) as exc:
                print("Evidence capture failed:", name, str(exc), flush=True)
        try:
            self.screenshot("final")
        except (OSError, subprocess.SubprocessError, ET.ParseError) as exc:
            print("Final screenshot capture failed:", str(exc), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--mode", type=pathlib.Path, required=True)
    parser.add_argument("--evidence", type=pathlib.Path, required=True)
    driver = Driver(parser.parse_args())
    try:
        driver.run()
    finally:
        driver.evidence()


if __name__ == "__main__":
    main()
