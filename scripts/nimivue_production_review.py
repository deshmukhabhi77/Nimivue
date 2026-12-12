#!/usr/bin/env python3
"""Record open release blockers; fail on missing or newly unexpected findings."""
import csv
import json
import pathlib
import sys

KNOWN = {
    "MPV source recipe": {"CVE-2026-123095", "OSV-2026-728"},
    "libxml2 2.13.9": {"OSV-2021-777", "OSV-2024-1209"},
}


def review(directory):
    def read(name):
        return json.loads((directory / name).read_text())
    source = read("NATIVE-SOURCE-ADVISORIES.json")
    go = read("GO-DEPENDENCY-REVIEW.json")
    inventory = read("INTEGRATED-APK-NATIVE-HASHES.json")
    abi = read("NATIVE-ABI-COMPATIBILITY.json")
    mpv = read("MPV-ABI-COMPATIBILITY.json")
    alignment = read("ELF-16K.json")
    if source["status"] != "completed_review_required":
        raise ValueError("Native source review incomplete")
    matches = {name: set(ids) for name, ids in source["matches"].items() if ids}
    unexpected = {name: sorted(ids - KNOWN.get(name, set())) for name, ids in matches.items()
                  if ids - KNOWN.get(name, set())}
    for path in ("ffmpeg/MPV-SECURITY-BACKPORTS.patch", "ffmpeg/FFMPEG-SAF-COMPATIBILITY.patch",
                 "ffmpeg/LIBXML2-APPLICABILITY.txt", "ffmpeg/SOURCE-REVISIONS.txt",
                 "TORRSERVER-SOURCE.txt", "TORRSERVER-DEPENDENCIES.patch", "ANET-PATCHED-SOURCE.zip"):
        if not (directory / path).is_file() or not (directory / path).stat().st_size:
            raise ValueError("Missing source review evidence: " + path)
    rows = go["findings"]
    blocking_go = [x for x in rows if x["android_linked"] or x["host_build_or_test"] or x["targeted"]]
    with (directory / "baseline/AAR-NATIVE-LIBRARIES.tsv").open() as f:
        reader = csv.reader(f, delimiter="\t")
        owners = {}
        for row in reader:
            if len(row) >= 6 and row[3].startswith("jni/arm64-v8a/"):
                owners[pathlib.PurePosixPath(row[3]).name] = row[0]
    libraries = inventory["libraries"]
    if set(libraries) != set(owners) or len(libraries) != 23:
        raise ValueError("Incomplete native source ownership mapping")
    if len(abi["libraries"]) != 11 or not all(x["passed"] for x in abi["libraries"]) or not mpv["passed"]:
        raise ValueError("Native ABI review not passed")
    if alignment["apk_sha256"] != inventory["apk_sha256"]:
        raise ValueError("ELF report describes a different APK")
    report = {
        "production_release_approved": False,
        "apk_sha256": inventory["apk_sha256"],
        "native_base_source_findings": {k: sorted(v) for k,v in matches.items()},
        "unexpected_native_findings": unexpected,
        "mpv": "Two base-source findings: reviewed source backports present and rebuilt; independent security-effectiveness and runtime review remain open.",
        "libxml2": "XPointer ranges disabled and second fix scoped to fuzz/api.c; confirm applicability and upgrade path before distribution.",
        "go_graph_only_findings": rows,
        "blocking_go_findings": blocking_go,
        "native_library_owners": [{"library": name, "owner": owners[name], "sha256": sha,
                                  "rebuilt": name in inventory["replaced_libraries"],
                                  "license_status": "corresponding source and obligations require review"}
                                 for name, sha in sorted(libraries.items())],
        "elf_16k_passed": alignment["passed"],
        "open_release_blockers": [
            "Complete GPL/LGPL corresponding source, build and relinking materials; review combined-work license compatibility.",
            "Recover exact retained JNI wrapper and other native binary source, static transitive libraries and complete license inventory.",
            "Review graph-only Go findings and incomplete native advisory coverage; do not waive findings by count.",
            "Complete Android SAF, MPV, torrent, extension, download and upgrade/device testing, including actual 16 KB devices.",
            "Other ABIs, privacy, permissions, publisher and content-rights checks remain pending.",
        ],
    }
    (directory / "PRODUCTION-VALIDATION.json").write_text(json.dumps(report, indent=2) + "\n")
    if unexpected or blocking_go or not alignment["passed"]:
        raise SystemExit("Private candidate technical gate failed; review findings and alignment")
    print("Owner-only validation may proceed; production release remains blocked.")


if __name__ == "__main__":
    review(pathlib.Path(sys.argv[1]))
