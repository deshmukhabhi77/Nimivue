#!/usr/bin/env python3
"""Fail-closed Maven remediation and byte-identical native-payload gates."""
import argparse
import csv
import hashlib
import json
import pathlib
import re
import sys
import unittest
import zipfile

from nimivue_osv_audit import audit, components

TARGETS = {
    "com.google.guava:guava": ("31.0.1-jre", "33.8.0-android"),
    "org.jsoup:jsoup": ("1.22.2", "1.23.2"),
}
# Guava's own transitive support/annotation artifacts may change. No broad group waiver.
ALLOWED = set(TARGETS) | {
    "com.google.guava:failureaccess",
    "com.google.guava:listenablefuture",
    "com.google.code.findbugs:jsr305",
    "com.google.errorprone:error_prone_annotations",
    "com.google.j2objc:j2objc-annotations",
    "org.checkerframework:checker-qual",
    "org.jspecify:jspecify",
    "org.codehaus.mojo:animal-sniffer-annotations",
}
ABIS = {"arm64-v8a", "armeabi-v7a", "x86", "x86_64", "universal"}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def selected(path):
    lines = path.read_text().splitlines()
    result = {}
    for line in lines:
        if not re.fullmatch(r"[^:\s]+:[^:\s]+:[^:\s]+", line):
            raise ValueError("Malformed selected module: " + line)
        name, version = line.rsplit(":", 1)
        if name in result:
            raise ValueError("Duplicate selected module: " + name)
        result[name] = version
    if not result:
        raise ValueError("Empty selected graph")
    return result


def differences(before, after):
    return {name: [before.get(name), after.get(name)] for name in sorted(before.keys() | after.keys())
            if before.get(name) != after.get(name)}


def graph_gate(before, after):
    changes = differences(before, after)
    errors = []
    for name, (old, new) in TARGETS.items():
        if before.get(name) != old or after.get(name) != new:
            errors.append("Unexpected target selection: " + name)
    if set(changes) - ALLOWED:
        errors.append("Unexpected dependency changes: " + ", ".join(sorted(set(changes) - ALLOWED)))
    return changes, errors


def artifact_rows(path, selected_graph):
    coords, _ = components(path)
    if any(selected_graph.get(c.rsplit(":", 1)[0]) != c.rsplit(":", 1)[1] for c in coords):
        raise ValueError("Artifact not present in selected module graph")
    with path.open() as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    return {tuple(r[k] for k in ("component", "artifact", "bytes", "sha256"))
            for r in rows if r["component"].rsplit(":", 1)[0] not in ALLOWED}


def graph_review(baseline, current, output, query=audit):
    report = {"status": "incomplete", "production_release_approved": False, "variants": {},
              "scope": "Complete selected external Maven modules in preview and release app runtime classpaths. "
                       "Native static code, embedded Go, build tools and runtime reachability are separate."}
    errors = []
    try:
        for variant in ("preview", "release"):
            old = baseline / variant
            new = current / variant
            before = selected(old / "SELECTED-MODULES.txt")
            after = selected(new / "SELECTED-MODULES.txt")
            changes, problems = graph_gate(before, after)
            errors.extend(variant + ": " + p for p in problems)
            old_artifacts = artifact_rows(old / "EXTERNAL-ARTIFACTS.tsv", before)
            new_artifacts = artifact_rows(new / "EXTERNAL-ARTIFACTS.tsv", after)
            if old_artifacts != new_artifacts:
                errors.append(variant + ": unexpected external artifact identity/hash changes")
            coords = [name + ":" + version for name, version in sorted(after.items())]
            matches = query(coords)
            if set(matches) != set(coords):
                raise ValueError("Advisory response omitted selected modules")
            findings = {coord: ids for coord, ids in matches.items() if ids}
            if findings:
                errors.append(variant + ": OSV advisory matches remain")
            report["variants"][variant] = {
                "baseline_components": len(before), "selected_components": len(after),
                "changes": changes, "all_matches": matches, "remaining_matches": findings,
                "unchanged_other_artifacts": old_artifacts == new_artifacts,
                "removed_other_artifact_rows": sorted(old_artifacts - new_artifacts),
                "added_other_artifact_rows": sorted(new_artifacts - old_artifacts),
                "selected_modules_sha256": sha(new / "SELECTED-MODULES.txt"),
                "external_artifacts_sha256": sha(new / "EXTERNAL-ARTIFACTS.tsv"),
            }
        report["status"] = "blocked" if errors else "maven_gate_passed"
        report["errors"] = errors
    finally:
        write(output, report)
    if errors:
        raise SystemExit("; ".join(errors))
    print("PASS: both complete app runtime graphs scanned, no advisory matches, other artifacts unchanged")


def native_review(baseline, folder, output):
    with baseline.open() as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    expected = {}
    for row in rows:
        match = re.fullmatch(r"nimivue-(.+)-beta\.apk", row["apk"])
        if not match or match.group(1) not in ABIS:
            raise ValueError("Unexpected baseline APK identity")
        key = match.group(1), row["native_entry"]
        if key in expected:
            raise ValueError("Duplicate native record")
        expected[key] = (int(row["uncompressed_bytes"]), row["sha256"])
    if len(expected) != 184 or {key[0] for key in expected} != ABIS:
        raise ValueError("Incomplete Beta 25 native inventory")
    actual = {}
    paths = sorted(folder.glob("*.apk"))
    names = set()
    for apk in paths:
        match = re.fullmatch(r"app-(.+)-preview\.apk", apk.name)
        if not match or match.group(1) not in ABIS:
            raise ValueError("Unexpected candidate APK name: " + apk.name)
        abi = match.group(1)
        if abi in names:
            raise ValueError("Duplicate candidate APK")
        names.add(abi)
        with zipfile.ZipFile(apk) as archive:
            for item in archive.infolist():
                if item.filename.startswith("lib/") and item.filename.endswith(".so"):
                    key = abi, item.filename
                    if key in actual:
                        raise ValueError("Duplicate candidate native entry")
                    with archive.open(item) as stream:
                        digest = hashlib.file_digest(stream, "sha256").hexdigest()
                    actual[key] = item.file_size, digest
    changed = [list(key) for key in sorted(expected.keys() | actual.keys())
               if expected.get(key) != actual.get(key)]
    passed = names == ABIS and not changed and len(actual) == len(expected)
    write(output, {"passed": passed, "baseline_records": len(expected), "candidate_records": len(actual),
                   "changed_entries": changed, "candidate_abis": sorted(names)})
    if not passed:
        raise SystemExit("Native library preservation gate failed")
    print("PASS: all 184 native records exactly match verified Beta 25")


class Tests(unittest.TestCase):
    def test_expected_updates(self):
        before = {k: v[0] for k, v in TARGETS.items()}
        after = {k: v[1] for k, v in TARGETS.items()}
        self.assertEqual(graph_gate(before, after)[1], [])

    def test_unexpected_change(self):
        before = {k: v[0] for k, v in TARGETS.items()} | {"other:library": "1"}
        after = {k: v[1] for k, v in TARGETS.items()} | {"other:library": "2"}
        self.assertTrue(graph_gate(before, after)[1])

    def test_wrong_target(self):
        before = {k: v[0] for k, v in TARGETS.items()}
        self.assertTrue(graph_gate(before, before)[1])

    def test_allowed_support_update(self):
        before = {k: v[0] for k, v in TARGETS.items()} | {"com.google.guava:failureaccess": "1.0.1"}
        after = {k: v[1] for k, v in TARGETS.items()} | {"com.google.guava:failureaccess": "1.0.3"}
        self.assertEqual(graph_gate(before, after)[1], [])


def main():
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="command", required=True)
    for command, names in (("graph", ("baseline", "current", "output")),
                           ("native", ("baseline", "folder", "output"))):
        sub = subs.add_parser(command)
        for name in names:
            sub.add_argument(name, type=pathlib.Path)
    subs.add_parser("self-test")
    args = parser.parse_args()
    if args.command == "self-test":
        unittest.main(argv=[sys.argv[0]])
    elif args.command == "graph":
        graph_review(args.baseline, args.current, args.output)
    else:
        native_review(args.baseline, args.folder, args.output)


if __name__ == "__main__":
    main()
