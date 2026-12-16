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


def rectangle(node):
    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
    if not match:
        return None
    x1, y1, x2, y2 = map(int, match.groups())
    return (x1, y1, x2, y2) if x2 > x1 and y2 > y1 else None


def intersection(a, b):
    if a is None or b is None:
        return None
    box = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return box if box[2] > box[0] and box[3] > box[1] else None


def safe_viewport(width, height):
    # Pixel 2 AOSP portrait. Exclude edges, status bar and bottom system navigation.
    if width <= 0 or height <= width:
        raise RuntimeError("Expected a portrait emulator display")
    return width // 50, height // 25, width - width // 50, height - height // 13


def point(root, *names, packages=(PKG,), clickable=False, viewport=None):
    matches = {normalized(name) for name in names}
    parents = {child: node for node in root.iter() for child in node}
    for node in root.iter("node"):
        if node.get("package") not in packages or (clickable and node.get("enabled") == "false"):
            continue
        if not any(normalized(node.get(key, "")) in matches for key in ("text", "content-desc")):
            continue
        box = rectangle(node)
        if box is None:
            continue
        if clickable:
            target = node
            while target is not None and target.get("clickable") != "true":
                if target.get("package") not in packages or target.get("enabled") == "false":
                    target = None
                    break
                target = parents.get(target)
            if target is None or target.get("package") not in packages or target.get("enabled") == "false":
                continue
            # Prove the label is inside its nearest clickable ancestor, but tap
            # the LABEL, not the center of a potentially large clickable parent.
            box = intersection(box, rectangle(target))
            if box is None:
                continue
        if viewport is not None:
            box = intersection(box, viewport)
            if box is None or box[2] - box[0] < 6 or box[3] - box[1] < 6:
                continue
            if clickable and box[3] - box[1] > (viewport[3] - viewport[1]) // 2:
                continue
        x1, y1, x2, y2 = box
        return ((x1 + x2) // 2, (y1 + y2) // 2)
    return None


def foreground(window_dump, activity_dump):
    focus = re.search(r"(?m)^\s*mCurrentFocus=Window\{[^}\n]*\bu\d+\s+([^\s}]+)", window_dump)
    resumed = re.search(r"(?m)^\s*(?:topResumedActivity|mResumedActivity)\s*[:=]\s*ActivityRecord\{[^}\n]*\bu\d+\s+([^\s}]+)", activity_dump)
    window = focus.group(1) if focus else None
    if window in ("NotificationShade", "NotificationShadeWindow", "StatusBar"):
        window = SYSTEM_UI
    elif window:
        window = window.split("/", 1)[0]
    return window, resumed.group(1) if resumed else None


def focus_allowed(window, resumed, allowed):
    if not window or not resumed:
        return False
    if window not in allowed:
        return False
    if window == PKG:
        return resumed == MAIN
    if window == SYSTEM_UI:
        return resumed == MAIN or resumed.split("/", 1)[0] in INSTALLERS
    if window in INSTALLERS:
        return resumed.split("/", 1)[0] in INSTALLERS
    return False


def more_screen(root):
    return sum(point(root, label) is not None for label in
               ("Downloaded only", "Incognito mode", "Download queue", "Settings")) >= 2


def about_screen(root):
    return bool(point(root, "About") and point(root, "Version", "Publisher", "Developer / Maintainer"))


def updater_screen(root, version):
    installed = any(n.get("package") == PKG and
                    n.get("text", "").startswith("Installed version:") and
                    n.get("text", "").endswith(f"(build {version})") for n in root.iter("node"))
    return bool(installed and point(root, "Check for updates") and point(root, AVAILABLE, CURRENT))

def startup_ok(root, viewport=None):
    # Exact observed Nimivue changelog dialog, not arbitrary OK/permission prompts.
    title = any(n.get("package") == PKG and
                re.fullmatch(r"Updated to v1\.0\.[01](?:-beta\.\d+)?", n.get("text", ""))
                for n in root.iter("node"))
    if title and point(root, "What's new"):
        return point(root, "OK", clickable=True, viewport=viewport)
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


def installer_confirmation(root, viewport=None):
    # Accept only the real system updater dialog, not an app's own install row,
    # fresh-install prompt, another app, or a mixed-package hierarchy.
    if root.get("rotation", "0") != "0":
        return None
    for package in sorted(INSTALLERS):
        nodes = [n for n in root.iter("node") if n.get("package") == package]
        title = any(n.get("resource-id") == "android:id/alertTitle" and
                    normalized(n.get("text", "")) in ("nimivue", "nimivue beta") for n in nodes)
        question = any(n.get("resource-id") == package + ":id/install_confirm_question_update" and
                       normalized(n.get("text", "")) == "do you want to update this app?" for n in nodes)
        buttons = [n for n in nodes if n.get("resource-id") == "android:id/button1" and
                   normalized(n.get("text", "")) in ("update", "install") and
                   n.get("clickable") == "true" and n.get("enabled") == "true"]
        if not (title and question and len(buttons) == 1):
            continue
        box = rectangle(buttons[0])
        if viewport is not None:
            box = intersection(box, viewport)
        if box and box[2] - box[0] >= 6 and box[3] - box[1] >= 6:
            return ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
    return None


class Driver:
    def __init__(self, args):
        self.args = args
        self.out = args.evidence
        self.out.mkdir(parents=True, exist_ok=True)
        self._viewport = None
        self.sequence = 0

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
                if isinstance(result, ET.Element) or result:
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

    def viewport(self):
        if self._viewport is None:
            dimensions = re.findall(r"(\d+)x(\d+)", self.shell("wm", "size"))
            self._viewport = safe_viewport(*map(int, dimensions[-1]))
        return self._viewport

    def observe(self, label):
        window_dump = self.shell("dumpsys", "window", timeout=20)
        activity_dump = self.shell("dumpsys", "activity", "activities", timeout=20)
        window, resumed = foreground(window_dump, activity_dump)
        with (self.out / "navigation-trace.txt").open("a") as stream:
            print(label, "focus=", window, "resumed=", resumed, file=stream)
        return window, resumed

    def guard(self, label, allowed=(PKG,), transitional=()):
        def check():
            window, resumed = self.observe(label)
            if window and window not in allowed and window not in transitional:
                raise RuntimeError(f"Unexpected foreground at {label}: {window}, resumed={resumed}")
            return focus_allowed(window, resumed, allowed)
        self.wait(check, "foreground: " + label, 20)

    def snapshot(self, name, root=None):
        with (self.out / (name + ".png")).open("wb") as stream:
            subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=stream,
                           check=True, timeout=20)
        if root is None:
            root = self.hierarchy()
        (self.out / (name + ".xml")).write_text(ET.tostring(root, encoding="unicode"))

    def step_name(self, label):
        self.sequence += 1
        return f"nav-{self.sequence:02d}-" + re.sub(r"[^a-z0-9]+", "-", label.casefold()).strip("-")

    def press(self, coords):
        x1, y1, x2, y2 = self.viewport()
        if not (x1 <= coords[0] < x2 and y1 <= coords[1] < y2):
            raise RuntimeError("Refusing tap outside safe display area: " + str(coords))
        self.shell("input", "tap", str(coords[0]), str(coords[1]))
        time.sleep(1)

    def select(self, root, *names, packages=(PKG,)):
        if root.get("rotation", "0") != "0":
            raise RuntimeError("Unexpected UI rotation")
        return point(root, *names, packages=packages, clickable=True, viewport=self.viewport())

    def action(self, root, coords, label, before=(PKG,), after=(PKG,)):
        name = self.step_name(label)
        self.guard(label + " before", before)
        self.snapshot(name + "-before", root)
        with (self.out / "navigation-trace.txt").open("a") as stream:
            print(label, "tap", coords, file=stream)
        self.press(coords)
        if after is not None:
            self.guard(label + " after", after)
        else:
            # Package replacement can legitimately close the current activity.
            self.observe(label + " after installer confirmation")
        if after is not None:
            self.snapshot(name + "-after")
        else:
            try:
                self.snapshot(name + "-after")
            except (OSError, subprocess.SubprocessError, ET.ParseError) as exc:
                print("Installer transition snapshot unavailable:", str(exc), flush=True)

    def locate(self, *names, packages=(PKG,), clickable=False):
        root = self.hierarchy()
        return self.select(root, *names, packages=packages) if clickable else point(root, *names, packages=packages)

    def target(self, names, packages):
        self.guard("find " + " / ".join(names), packages)
        root = self.hierarchy()
        coords = self.select(root, *names, packages=packages)
        return (root, coords) if coords else None

    def tap(self, *names, packages=(PKG,), after=None, seconds=120):
        root, coords = self.wait(lambda: self.target(names, packages), "UI: " + " / ".join(names), seconds)
        self.action(root, coords, " / ".join(names), packages, packages if after is None else after)

    def swipe(self):
        self.guard("scroll before")
        root = self.hierarchy()
        viewport = self.viewport()
        areas = [intersection(rectangle(n), viewport) for n in root.iter("node")
                 if n.get("package") == PKG and n.get("scrollable") == "true"]
        areas = [area for area in areas if area and area[3] - area[1] > 100]
        x1, y1, x2, y2 = max(areas, key=lambda a: (a[2] - a[0]) * (a[3] - a[1])) if areas else viewport
        name = self.step_name("scroll")
        self.snapshot(name + "-before", root)
        x, height = (x1 + x2) // 2, y2 - y1
        self.shell("input", "swipe", str(x), str(y1 + height * 3 // 4),
                   str(x), str(y1 + height // 3), "350")
        time.sleep(1)
        self.guard("scroll after")
        self.snapshot(name + "-after")

    def tap_scroll(self, *names):
        for _ in range(8):
            self.guard("search " + " / ".join(names))
            try:
                root = self.hierarchy()
                coords = self.select(root, *names)
            except (subprocess.SubprocessError, ET.ParseError):
                continue
            if coords:
                self.action(root, coords, " / ".join(names))
                return
            self.swipe()
        raise RuntimeError("UI not found after scrolling: " + str(names))

    def screenshot(self, name):
        self.snapshot(name)

    def screen(self, label, predicate, seconds=120):
        def check():
            self.guard(label)
            root = self.hierarchy()
            return root if predicate(root) else None
        root = self.wait(check, "screen: " + label, seconds)
        self.snapshot(self.step_name(label), root)

    def notification(self, number, title, body=None):
        return active_notification(self.shell("dumpsys", "notification", "--noredact", timeout=20),
                                   number, title, body)

    def version(self):
        report = self.shell("dumpsys", "package", PKG)
        match = re.search(r"\bversionCode=(\d+)", report)
        return int(match.group(1)) if match else None

    def startup(self):
        def home_or_dialog():
            self.guard("startup")
            root = self.hierarchy()
            ok = startup_ok(root, self.viewport())
            if ok:
                self.action(root, ok, "changelog OK")
                print("Dismissed verified Nimivue changelog dialog", flush=True)
                return False
            return self.select(root, "More")
        self.wait(home_or_dialog, "startup dialog cleared and More accessible", 150)

    def update_screen(self, installed_version):
        self.startup()
        self.tap("More")
        self.screen("More menu", more_screen)
        if installed_version == self.args.version:
            self.tap("Check for updates")
            print("PASS: direct update shortcut from More menu", flush=True)
        else:
            self.tap_scroll("About")
            self.screen("About page", about_screen)
            self.tap_scroll("Check for updates")
        self.screen("update screen loaded", lambda root: updater_screen(root, installed_version), 150)

    def shade(self, number, title, body=None):
        assert self.notification(number, title, body), "Expected active notification missing"
        self.guard("notification shade before", (PKG, SYSTEM_UI))
        self.shell("cmd", "statusbar", "expand-notifications")
        self.guard("notification shade after", (SYSTEM_UI,), transitional=(PKG,))
        self.wait(lambda: self.locate(title, packages=(SYSTEM_UI,), clickable=True),
                  "notification shade: " + title, 90)
        self.snapshot(self.step_name("notification shade"))

    def fixture_complete(self, mode):
        return "FIXTURE APK " + mode + " complete" in (self.out / "fixture.log").read_text()

    def run(self):
        assert self.version() == self.args.baseline_version, "Not the pinned baseline build"
        sentinel = f"/data/user/0/{PKG}/files/nimivue-ci-sentinel.txt"
        original_uid = self.shell("stat", "-c", "%u", f"/data/user/0/{PKG}")
        prefs = f"/data/user/0/{PKG}/shared_prefs/{PKG}_preferences.xml"
        def retained_state():
            root = ET.fromstring(self.shell("cat", prefs))
            onboarding = root.find("boolean[@name='__APP_STATE_onboarding_complete']")
            marker = root.find("string[@name='nimivue_ci_preservation_marker']")
            return (onboarding is not None and onboarding.get("value") == "true" and
                    marker is not None and marker.text == "beta23-test-preferences")
        assert retained_state(), "Seeded shared preferences missing before update"
        assert self.shell("cat", sentinel) == "beta23-test-state"
        build = f"Build {self.args.version}"
        self.shell("am", "start", "-W", "-n", MAIN)
        self.wait(lambda: self.notification(31201, AVAILABLE, build), "real background update notification", 240)
        self.update_screen(self.args.baseline_version)
        self.screen("manual check detects expected candidate", lambda root: point(root, AVAILABLE) and point(root, build))
        self.screenshot("01-manual-check")
        self.tap("Download update")
        self.wait(lambda: self.fixture_complete("bad"), "bad-checksum APK fully transferred", 240)
        self.wait(lambda: self.notification(31204, FAILED), "wrong SHA-256 rejected", 180)
        self.screen("failed worker finished", lambda root: self.select(root, "Download update"), 90)
        assert not self.notification(31203, READY), "Invalid update exposed for installation"
        assert self.version() == self.args.baseline_version, "Invalid download changed installed app"
        self.screenshot("02-bad-checksum")
        self.args.mode.write_text("good\n")
        self.shade(31204, FAILED)
        self.tap(FAILED, packages=(SYSTEM_UI,), after=(PKG, SYSTEM_UI))
        self.wait(lambda: self.fixture_complete("good"), "verified APK fully transferred", 240)
        self.wait(lambda: self.notification(31203, READY, build), "notification retry produces verified installer", 240)
        self.shade(31203, READY, build)
        self.screenshot("03-ready-notification")
        self.tap(READY, packages=(SYSTEM_UI,), after=(PKG, SYSTEM_UI, *INSTALLERS))
        def installer_target():
            self.guard("installer transition", (PKG, SYSTEM_UI, *INSTALLERS))
            root = self.hierarchy()
            coords = installer_confirmation(root, self.viewport())
            return (root, coords) if coords else None
        root, coords = self.wait(installer_target, "Android installer confirms Nimivue update", 120)
        self.action(root, coords, "confirm Android update", INSTALLERS, None)
        self.wait(lambda: self.version() == self.args.version, "Android installed higher version without uninstall", 180)
        assert self.shell("cat", sentinel) == "beta23-test-state", "Private test state lost"
        assert self.shell("stat", "-c", "%u", f"/data/user/0/{PKG}") == original_uid, "App UID changed"
        assert retained_state(), "Shared preferences lost during update"
        print("PASS: app-private sentinel, shared preferences and UID preserved", flush=True)
        self.observe("installed version confirmed")
        self.shell("am", "force-stop", PKG)
        self.observe("force-stop after successful update")
        self.shell("am", "start", "-W", "-n", MAIN)
        self.update_screen(self.args.version)
        self.screen("same version not offered again", lambda root: point(root, CURRENT))
        self.screenshot("04-current-version")
        assert retained_state(), "Shared preferences lost after relaunch"
        assert self.shell("cat", sentinel) == "beta23-test-state", "Private test state lost after relaunch"
        print("PASS: seeded data preserved after candidate relaunch", flush=True)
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
    parser.add_argument("--baseline-version", type=int, default=1023)
    parser.add_argument("--mode", type=pathlib.Path, required=True)
    parser.add_argument("--evidence", type=pathlib.Path, required=True)
    driver = Driver(parser.parse_args())
    try:
        driver.run()
    finally:
        driver.evidence()


if __name__ == "__main__":
    main()
