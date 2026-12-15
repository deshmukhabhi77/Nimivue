#!/usr/bin/env python3
"""Drive actual baseline APK UI and real Android package installer in CI only."""
import argparse
import pathlib
import re
import subprocess
import time
import xml.etree.ElementTree as ET

parser = argparse.ArgumentParser()
parser.add_argument("--version", type=int, required=True)
parser.add_argument("--mode", type=pathlib.Path, required=True)
parser.add_argument("--evidence", type=pathlib.Path, required=True)
args = parser.parse_args()
out = args.evidence
out.mkdir(parents=True, exist_ok=True)
pkg = "com.dhiyugata.nimivue.beta"
main = pkg + "/eu.kanade.tachiyomi.ui.main.MainActivity"


def adb(*params, timeout=60, check=True):
    return subprocess.run(["adb", *params], check=check, capture_output=True,
                          text=True, timeout=timeout).stdout


def shell(*params, **kwargs):
    return adb("shell", *params, **kwargs).strip()


def wait_for(predicate, label, seconds=150):
    stop = time.monotonic() + seconds
    while time.monotonic() < stop:
        try:
            result = predicate()
            if result:
                print("PASS:", label, flush=True)
                return result
        except (subprocess.SubprocessError, ET.ParseError):
            pass
        time.sleep(3)
    raise RuntimeError("Timed out: " + label)


def hierarchy():
    shell("uiautomator", "dump", "/sdcard/nimivue-ci-window.xml", timeout=20)
    return ET.fromstring(adb("exec-out", "cat", "/sdcard/nimivue-ci-window.xml"))


def locate(*names):
    matches = {name.casefold() for name in names}
    for node in hierarchy().iter("node"):
        if (node.get("text", "").casefold() in matches or
                node.get("content-desc", "").casefold() in matches):
            coords = [int(i) for i in re.findall(r"\d+", node.get("bounds", ""))]
            if len(coords) == 4 and coords[2] > coords[0] and coords[3] > coords[1]:
                return ((coords[0] + coords[2]) // 2, (coords[1] + coords[3]) // 2)
    return None


def tap(*names, seconds=120):
    point = wait_for(lambda: locate(*names), "UI: " + " / ".join(names), seconds)
    shell("input", "tap", str(point[0]), str(point[1]))
    time.sleep(1)


def swipe():
    dimensions = re.findall(r"(\d+)x(\d+)", shell("wm", "size"))
    width, height = map(int, dimensions[-1])
    shell("input", "swipe", str(width // 2), str(height * 3 // 4),
          str(width // 2), str(height // 3), "350")
    time.sleep(1)


def tap_scroll(*names):
    for _ in range(7):
        try:
            point = locate(*names)
            if point:
                shell("input", "tap", str(point[0]), str(point[1]))
                time.sleep(1)
                return
        except (subprocess.SubprocessError, ET.ParseError):
            pass
        swipe()
    raise RuntimeError("UI not found after scrolling: " + str(names))


def screenshot(name):
    with (out / (name + ".png")).open("wb") as stream:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=stream,
                       check=True, timeout=20)
    root = hierarchy()
    (out / (name + ".xml")).write_text(ET.tostring(root, encoding="unicode"))


def notification(id_number, title):
    report = shell("dumpsys", "notification", "--noredact", timeout=20)
    # Restrict to the active notification records, not historical logs.
    active = report.split("Notification List:", 1)[-1].split("Notification Archive", 1)[0]
    records = re.split(r"(?=NotificationRecord\()", active)
    return any(f"pkg={pkg}" in record and f"id={id_number} " in record and
               title in record for record in records)


def shade_tap(title):
    shell("cmd", "statusbar", "expand-notifications")
    tap(title)
    time.sleep(2)


def version():
    report = shell("dumpsys", "package", pkg)
    match = re.search(r"\bversionCode=(\d+)", report)
    return int(match.group(1)) if match else None


def update_screen():
    # More has a direct About row in this app; no settings search is needed.
    tap("More")
    tap_scroll("About")
    tap_scroll("Check for updates")
    wait_for(lambda: locate("Nimivue beta update available",
                            "No newer compatible beta is available on the official channel."),
             "update screen loaded")


try:
    assert version() == 1023, "Not the exact Beta #23 baseline"
    sentinel = f"/data/user/0/{pkg}/files/nimivue-ci-sentinel.txt"
    original_uid = shell("stat", "-c", "%u", f"/data/user/0/{pkg}")
    assert shell("cat", sentinel) == "beta23-test-state"
    shell("am", "start", "-W", "-n", main)
    wait_for(lambda: notification(31201, "Nimivue beta update available"),
             "real background update notification", 240)
    update_screen()
    wait_for(lambda: locate("Nimivue beta update available"), "manual check detects candidate")
    screenshot("01-manual-check")
    tap("Download update")
    wait_for(lambda: notification(31204, "Update could not be downloaded or verified. Try again."),
             "wrong SHA-256 rejected", 180)
    assert not notification(31203, "Update ready to install"), "Invalid update exposed for installation"
    assert version() == 1023, "Invalid download changed installed app"
    screenshot("02-bad-checksum")
    args.mode.write_text("good\n")
    shade_tap("Update could not be downloaded or verified. Try again.")
    wait_for(lambda: notification(31203, "Update ready to install"),
             "notification retry produces verified installer", 240)
    shell("cmd", "statusbar", "expand-notifications")
    wait_for(lambda: locate("Update ready to install"), "ready notification displayed")
    screenshot("03-ready-notification")
    tap("Update ready to install")
    tap("Update", "Install", seconds=90)
    wait_for(lambda: version() == args.version, "Android installed higher version without uninstall", 180)
    assert shell("cat", sentinel) == "beta23-test-state", "Private test state lost"
    assert shell("stat", "-c", "%u", f"/data/user/0/{pkg}") == original_uid, "App UID changed"
    print("PASS: app-private sentinel and UID preserved", flush=True)
    shell("input", "keyevent", "KEYCODE_HOME")
    shell("am", "start", "-W", "-n", main)
    update_screen()
    wait_for(lambda: locate("No newer compatible beta is available on the official channel."),
             "same version not offered again")
    screenshot("04-current-version")
    print("PASS: controlled update completed via actual Android installer", flush=True)
finally:
    # Evidence collection must not replace the original failed assertion.
    for name, capture in (
        ("package.txt", lambda: shell("dumpsys", "package", pkg, check=False)),
        ("notification.txt", lambda: shell("dumpsys", "notification", "--noredact", check=False)),
        ("logcat.txt", lambda: adb("logcat", "-d", "-t", "1200", check=False)),
    ):
        try:
            (out / name).write_text(capture())
        except (OSError, subprocess.SubprocessError) as exc:
            print("Evidence capture failed:", name, str(exc), flush=True)
    try:
        screenshot("final")
    except (OSError, subprocess.SubprocessError, ET.ParseError) as exc:
        print("Final screenshot capture failed:", str(exc), flush=True)
