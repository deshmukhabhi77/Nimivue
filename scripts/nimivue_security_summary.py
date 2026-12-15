#!/usr/bin/env python3
"""A successful audit run is evidence collection, never release approval."""
import collections
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
report = {
    "production_release_approved": False,
    "baseline": "a480a7e93975d4036caf42aed5706d93c75539e6",
    "coverage": {},
    "blockers": [
        "Exact native corresponding source, modified TorrServer bridge, build flags and GPL/LGPL obligations remain unresolved.",
        "Static codec and shaded dependency advisory coverage is incomplete; zero database matches do not establish safety.",
        "Previous image candidate failed its strict ABI/source gates; do not integrate it.",
        "Complete Android device testing, 16 KiB runtime, ARM64 updater, media, torrent, archive, image, extension and database migration testing.",
        "Independent privacy, permission, tracker, content-rights and production signing review.",
    ],
}
missing = []
for name, key in [
    ("ACTUAL-APK-NATIVE-AUDIT.json", "actual"),
    ("RESOLVED-ADVISORIES.json", "advisories"),
    ("ISOLATED-IMAGE-REMEDIATION-REVIEW.json", "image_candidate"),
    ("NATIVE-OWNERSHIP.json", "ownership"),
]:
    path = out / name
    if not path.is_file():
        missing.append(name)
        continue
    data = json.loads(path.read_text())
    report["coverage"][key] = True
    if key == "actual":
        individual = [row for row in data["libraries"] if "universal" not in row["apk"]]
        report["apk_count"] = len(data["apks"])
        report["native_libraries_by_abi"] = dict(collections.Counter(row["abi"] for row in individual))
        report["native_16k_failures"] = {abi: [row["entry"] for row in individual if row["abi"] == abi and not row["alignment_16k_passed"]] for abi in report["native_libraries_by_abi"]}
        report["writable_executable_segments"] = [row["entry"] for row in individual if any(s["writable_executable"] for s in row["segments"])]
    if key == "advisories":
        report["advisory_status"] = data["status"]
        report["matches"] = {variant: {coord: ids for coord, ids in data.get(variant, {}).get("matches", {}).items() if ids}
                             for variant in ("preview", "release", "go")}
        if data["status"] != "completed_review_required":
            missing.append(name + " incomplete")
    if key == "image_candidate":
        report["image_candidate_missing_exports"] = data["historical_abi_comparison"]["current_missing_exports"]
        report["image_candidate_fresh_matches"] = data.get("fresh_matches")
        if data["status"] != "completed_review_required":
            missing.append(name + " incomplete")
    if key == "ownership":
        report["native_ownership_status"] = dict(collections.Counter(row["status"] for row in data if "universal" not in row["apk"]))
report["missing_evidence"] = missing
report["status"] = "audit_incomplete" if missing else "evidence_collected_release_blocked"
(out / "PRODUCTION-READINESS.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
print(json.dumps(report, indent=2))
if missing:
    raise SystemExit("Incomplete security evidence: " + ", ".join(missing))
