#!/usr/bin/env python3
"""Require exact remediated versions and a complete OSV report for this manifest."""
import csv
import hashlib
import json
import pathlib
import sys

EXPECTED = {
    "com.google.guava:guava": "33.7.2-android",
    "org.jsoup:jsoup": "1.23.2",
}


def main(directory):
    manifest = directory / "EXTERNAL-ARTIFACTS.tsv"
    with manifest.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    coords = {row["component"] for row in rows}
    if not coords:
        raise SystemExit("Empty runtime dependency inventory")
    report = json.loads((directory / "OSV-REPORT.json").read_text(encoding="utf-8"))
    if report.get("status") != "completed_review_required":
        raise SystemExit("OSV scan did not complete")
    if report.get("manifest_sha256") != hashlib.sha256(manifest.read_bytes()).hexdigest():
        raise SystemExit("OSV report does not match the resolved artifact manifest")
    if set(report.get("components", {})) != coords:
        raise SystemExit("OSV report did not cover all resolved components")
    if report.get("artifact_entries") != len(rows) or report.get("unique_components") != len(coords):
        raise SystemExit("OSV inventory counts differ from artifact manifest")
    for package, version in EXPECTED.items():
        actual = {coord.rsplit(":", 1)[1] for coord in coords if coord.rsplit(":", 1)[0] == package}
        if actual != {version}:
            raise SystemExit(f"Unexpected resolved version for {package}: {sorted(actual)}")
        print(f"Resolved version verified: {package}:{version}")
    matches = {coord: ids for coord, ids in report["components"].items() if ids}
    if matches:
        print(json.dumps(matches, indent=2))
        raise SystemExit("Unresolved Maven security advisories; review required")
    print("No advisory matches reported for the resolved Maven coordinates.")
    print("Native, shaded, unindexed and other components still require independent review.")


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
