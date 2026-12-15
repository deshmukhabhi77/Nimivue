#!/usr/bin/env python3
"""Fail closed if an expected experiment suite did not actually pass."""
import pathlib
import xml.etree.ElementTree as ET

directory = pathlib.Path("app/build/test-results/testReleaseUnitTest")
prefix = "eu.kanade.tachiyomi."
expected = {
    prefix + "ui.library.anime.AnimeDiscoveryLoadOutcomeTest": 6,
    prefix + "ui.main.LaunchSplashPolicyTest": 6,
    prefix + "ui.library.anime.AnimeDiscoveryRecommendationsTest": 6,
    prefix + "data.coil.CoverCacheWritePolicyTest": 3,
    prefix + "extension.IndependentExtensionChecksTest": 3,
    prefix + "data.updater.NimivueReleasePolicyTest": 5,
}
reports = sorted(directory.glob("TEST-*.xml"))
if not reports:
    raise SystemExit("No actual test reports")
totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
seen = {}
for report in reports:
    root = ET.parse(report).getroot()
    name = root.attrib["name"]
    if name in seen:
        raise SystemExit(f"Duplicate suite: {name}")
    seen[name] = int(root.attrib["tests"])
    for key in totals:
        totals[key] += int(root.attrib.get(key, "0"))
for name, count in expected.items():
    if seen.get(name) != count:
        raise SystemExit(f"Expected {count} executed tests in {name}; got {seen.get(name)}")
if any(totals[key] for key in ("failures", "errors", "skipped")):
    raise SystemExit(f"App regression did not pass: {totals}")
print(f"All required suites passed. Full app regression totals: {totals}")
