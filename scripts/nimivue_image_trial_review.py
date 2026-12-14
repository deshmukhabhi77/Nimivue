#!/usr/bin/env python3
"""Report image trial progress against independently verified historical evidence.

The complete original export and source advisory gates remain authoritative.
This comparison does not clear private exports or suppress advisory matches.
"""
import collections
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
import zipfile

from nimivue_16k_candidates import INPUTS, NDK
from nimivue_native_integration import symbols

LIB = "libimagedecoder.so"
BASELINE_ARCHIVE_SHA = "b89adc41249226924a150e63a06e846f163f7ebe1719ce575157c01f6528fd7f"
BASELINE_ABI_SHA = "8467235058fbfc60934dd20b57183dd039d44ce6cdbe8e759ab2381568f240da"
HYBRID_ARCHIVE_SHA = "d22d024698a63268541fb6a0259058d3b9120c53857c9d0136456cb9da0ba031"
HYBRID_REPORT_SHA = "c9f99e1049daa913d295001204cd41925ed323090a89628a0b189787ba1abc01"
TOOL = NDK / "toolchains/llvm/prebuilt/linux-x86_64/bin"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_text())


def historical(archive, archive_sha, member, member_sha):
    data = archive.read_bytes()
    require(sha(data) == archive_sha, "Historical archive digest mismatch")
    with zipfile.ZipFile(archive) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "Duplicate evidence members")
        info = z.getinfo(member)
        require(0 < info.file_size < 2_000_000, "Invalid historical evidence size")
        payload = z.read(member)
    require(sha(payload) == member_sha, "Historical report digest mismatch")
    return json.loads(payload)


def changes(old, new):
    return {"restored": sorted(old - new), "newly_missing": sorted(new - old),
            "still_missing": sorted(old & new)}


def family(name):
    for prefix, label in (("_Z", "C++"), ("_cms", "LCMS-private"),
                          ("png_", "PNG"), ("heif_", "HEIF"),
                          ("Jxl", "JXL"), ("jsimd_", "JPEG-SIMD"),
                          ("jpeg_", "JPEG"), ("de265_", "HEVC")):
        if name.startswith(prefix):
            return label
    return "other"


def complete_symbols(path):
    proc = subprocess.run([str(TOOL / "llvm-nm"), "--defined-only",
                           "--format=posix", str(path)], check=True,
                          capture_output=True, text=True, timeout=180)
    return {x.split()[0].replace("@@", "@") for x in proc.stdout.splitlines()
            if len(x.split()) >= 3}


def compare(work, evidence, previous_archive, hybrid_archive):
    prev = historical(previous_archive, BASELINE_ARCHIVE_SHA,
                      "CANDIDATE-ABI-16K.json", BASELINE_ABI_SHA)
    h = historical(hybrid_archive, HYBRID_ARCHIVE_SHA,
                   "QUICKJS-HYBRID-INTEGRATION.json", HYBRID_REPORT_SHA)
    require(h["status"] == "two_component_unsigned_trial_verified" and
            set(h["replacements"]) == {"libsqlite3x.so", "libquickjs.so"} and
            h["unchanged_beta_native_libraries"] == 21 and
            len(h["remaining_16k_failures"]) == 5 and
            LIB in h["remaining_16k_failures"] and h["release_approved"] is False,
            "Unexpected prior hybrid evidence")
    old = prev["libraries"][0]
    current = load(evidence / "CANDIDATE-ABI-16K.json")["libraries"]
    require(len(current) == 1, "Unexpected image ABI provider count")
    row = current[0]
    candidate = work / "candidate" / LIB
    original = work / "original" / LIB
    candidate_sha = sha(candidate.read_bytes())
    original_sha = sha(original.read_bytes())
    require(old["library"] == row["library"] == LIB and
            old["original_sha256"] == row["original_sha256"] ==
            INPUTS["image"][-1][LIB] == original_sha and
            row["candidate_sha256"] == candidate_sha,
            "Image ABI report is not bound to actual inputs")
    old_missing = set(old["missing_exports"])
    missing = set(row["missing_exports"])
    old_exports = symbols(TOOL, original, True)
    new_exports = symbols(TOOL, candidate, True)
    require(len(old_missing) == 880 and len(old_exports) == old["prior_export_count"] ==
            row["prior_export_count"] == 4147 and
            missing == old_exports - new_exports, "Unexpected image symbol inventory")
    jxl = load(evidence / "JXL-PUBLIC-ABI.json")
    heif = load(evidence / "HEIF-PUBLIC-ABI.json")
    for item, key, count in ((jxl, "api_names", 52), (heif, "selected_public_exports", 23)):
        require(item["status"] == "passed" and item["candidate_sha256"] == candidate_sha and
                len(set(item[key])) == count and set(item[key]) <= new_exports and
                item["missing_public_exports"] == [], "Public codec ABI regression")
    adapters = load(evidence / "IMAGE-ADAPTER-CORRECTNESS.json")
    for name, digest in adapters["patched_source_sha256"].items():
        require(sha((work / "src/image/library/src/main/cpp" / name).read_bytes()) == digest,
                "Patched adapter differs from recorded source")
    row_tests = load(evidence / "IMAGE-ROW-CONTRACT.json")
    require(row_tests["passed"] is True and row_tests["checks"] == 15 and
            row_tests["header_sha256"] == adapters["patched_source_sha256"]["nimivue_image_rows.h"],
            "Missing real row helper regression evidence")
    codec_build = load(evidence / "IMAGE-FORMAT-BUILD.json")
    require(set(codec_build["required_formats"]) == {"JPEG", "PNG", "WebP", "HEIF", "AVIF", "JXL"},
            "Image format lost")
    # Classify the actual candidate and static archives, not a prior build's
    # symbol table. Visibility and retention alone do not prove an ABI.
    linked = missing & complete_symbols(candidate)
    providers = collections.defaultdict(list)
    unresolved = missing - linked
    archives = sorted({p.resolve() for folder in ("build", "image-static-prefix")
                       for p in (work / folder).rglob("*.a") if p.is_file()})
    require(archives, "No actual current static archives available")
    for archive in archives:
        matches = unresolved & complete_symbols(archive)
        for name in sorted(matches):
            providers[name].append(str(archive.relative_to(work.resolve())))
    absent = unresolved - providers.keys()
    delta = changes(old_missing, missing)
    sources = load(evidence / "SOURCE-SECURITY-REVIEW.json")
    advisories = {entry["name"]: entry.get("advisories", []) for entry in sources.get("sources", [])
                  if entry.get("advisories")}
    consumer_path = evidence / "ORIGINAL-NATIVE-CONSUMER-AUDIT.json"
    consumer = load(consumer_path) if consumer_path.is_file() else {}
    strict_pass = row.get("passed") is True and not missing and not row.get("new_needed")
    report = {
        "previous_hybrid_replacements": h["replacements"],
        "previous_hybrid_16k_aligned": 23-len(h["remaining_16k_failures"]),
        "candidate_sha256": candidate_sha, "original_sha256": original_sha,
        "original_exports": 4147, "previous_missing_exports": len(old_missing),
        "current_missing_exports": len(missing), "delta": delta,
        "missing_export_families": dict(collections.Counter(family(x) for x in missing)),
        "linked_but_not_exported": sorted(linked), "static_archive_only": dict(providers),
        "absent_from_current_symbols_and_archives": sorted(absent),
        "archives_checked": len(archives), "jni_exports_missing": sorted(
            x for x in missing if x.startswith(("Java_", "JNI_"))),
        "public_jxl_exports_verified": 52, "public_heif_exports_verified": 23,
        "source_advisories": advisories, "source_review_status": sources.get("status"),
        "original_consumer_audit_status": consumer.get("status", "unavailable"),
        "native_abi_gate_passed": strict_pass, "isolated_source_gate_passed":
            sources.get("status") == "completed_review_required" and not advisories and
            bool(sources.get("sources")) and all(x.get("advisories") == [] for x in sources["sources"]),
        "apk_integration_performed": False, "release_approved": False,
        "scope": "Isolated image trial only; no relaxed export gate, no device tests or APK publication"
    }
    (evidence / "IMAGE-TRIAL-COMPARISON.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("Image candidate:", len(missing), "missing exports; restored", len(delta["restored"]),
          "newly missing", len(delta["newly_missing"]), "source findings",
          sum(len(x) for x in advisories.values()))


class Tests(unittest.TestCase):
    def test_delta(self):
        self.assertEqual(changes({"a","b"}, {"b","c"}),
                         {"restored":["a"],"newly_missing":["c"],"still_missing":["b"]})

    def test_families(self):
        self.assertEqual(family("heif_get_version"), "HEIF")
        self.assertEqual(family("JxlDecoderCreate"), "JXL")
        self.assertEqual(family("_cmsFoo"), "LCMS-private")
        self.assertEqual(family("_ZN1A1fEv"), "C++")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    else:
        compare(*map(Path, sys.argv[1:]))
