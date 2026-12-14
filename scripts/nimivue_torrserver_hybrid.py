#!/usr/bin/env python3
"""Experiment 12.2: isolate the source-built TorrServer in the verified hybrid."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

import nimivue_hybrid_recovery as base
import nimivue_quickjs_hybrid as quickjs
from nimivue_elf_alignment import inspect_elf
from nimivue_native_integration import (
    PACKAGES, POM_HASHES, command, dynamic, gradle_candidates, symbols,
    verify_embedded_go,
)
from nimivue_resilient_download import ensure_verified_file, maven_artifact_urls

HERE = Path(__file__).resolve().parent
LIB = "libtorrserver.so"
COORD, URL, REMOTE, AAR_SHA, SIZE, TARGETS = next(
    p for p in PACKAGES if p[0] == "io.github.secozzi:torrserver:0.1.1"
)
GROUP, ARTIFACT, VERSION = COORD.split(":")
AAR = ARTIFACT + "-" + VERSION + ".aar"
POM = ARTIFACT + "-" + VERSION + ".pom"
ENTRY = "jni/arm64-v8a/" + LIB
KEY = (COORD, AAR)
BRIDGE_EXPORTS = frozenset({
    "freeStr", "tsStart", "tsWait", "tsStop", "tsAddTrackers", "tsInitLogCallback",
})
BRIDGE_CONTRACT = r"""#include "libtorrserver.h"
#define CHECK_TYPE(name, type) _Static_assert(__builtin_types_compatible_p(__typeof__(&(name)), type), #name " signature changed")
_Static_assert(__builtin_types_compatible_p(LogCallback, void (*)(const char*)), "LogCallback signature changed");
CHECK_TYPE(freeStr, void (*)(char*));
CHECK_TYPE(tsStart, int (*)(char*, char*, char*, char*));
CHECK_TYPE(tsWait, char* (*)(void));
CHECK_TYPE(tsStop, void (*)(void));
CHECK_TYPE(tsAddTrackers, void (*)(char*));
CHECK_TYPE(tsInitLogCallback, void (*)(LogCallback));
"""
SDK = Path(os.environ.get("ANDROID_HOME", "/nonexistent"))
TOOL = SDK / "ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin"
require, report, file_sha = base.require, base.report, base.file_sha


def load(path):
    return json.loads(path.read_text())


def evidence_receipt(directory):
    rows = {}
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink(), "Symlink in source evidence")
        if path.is_file():
            rows[path.relative_to(directory).as_posix()] = file_sha(path)
    require(rows, "Empty source evidence")
    return rows


def other_apk_payloads(apk):
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)), "Duplicate APK payload entries")
        return {name: base.sha(archive.read(name)) for name in names
                if name != "lib/arm64-v8a/" + LIB}


def expected_previous(sqlite, javascript):
    return dict(base.BETA_NATIVE, **{
        base.LIB: sqlite["candidate_sha256"],
        quickjs.LIB: javascript["candidate_sha256"],
    })


def require_native_delta(before, after, sqlite, javascript, candidate_sha):
    expected = expected_previous(sqlite, javascript)
    require(before == expected, "Previous two-library hybrid changed")
    require(candidate_sha != expected[LIB], "TorrServer replacement is unchanged")
    expected[LIB] = candidate_sha
    require(after == expected, "Unapproved native change or earlier replacement lost")


def require_exports(original_exports, candidate_exports, consumer_imports=()):
    require(original_exports, "Original TorrServer export set is empty")
    require(BRIDGE_EXPORTS <= original_exports,
            "Original TorrServer is missing a reviewed lowercase bridge entrypoint")
    needed = set(consumer_imports) & original_exports
    missing = sorted((original_exports | needed) - candidate_exports)
    require(not missing, "TorrServer is missing original exports: " + ", ".join(missing))


def verify_bridge_header(stage, evidence, work):
    header = stage / "libtorrserver.h"
    text = header.read_text()
    require(file_sha(header) == file_sha(evidence / "TORRSERVER-BRIDGE-HEADER.txt"),
            "Generated bridge header does not match retained build evidence")
    source = evidence / "TORRSERVER-BRIDGE-CONTRACT.c"
    source.write_text(BRIDGE_CONTRACT)
    compiler = TOOL / "aarch64-linux-android21-clang"

    def compile_contract(include, label):
        result = subprocess.run(
            [str(compiler), "-std=c11", "-fsyntax-only", "-Werror", "-I", str(include), str(source)],
            check=False, capture_output=True, text=True, timeout=90)
        (evidence / ("TORRSERVER-BRIDGE-CONTRACT-" + label + ".log")).write_text(
            result.stdout + result.stderr)
        return result.returncode

    require(compile_contract(stage, "positive") == 0,
            "TorrServer C bridge signature contract failed")
    mutations = {
        "return-type": ("extern char* tsWait(void);", "extern int tsWait(void);"),
        "callback-type": ("typedef void (*LogCallback)(const char* msg);",
                          "typedef void (*LogCallback)(char* msg);"),
    }
    rejected = []
    for label, (before, after) in mutations.items():
        require(text.count(before) == 1, "Unrecognized generated header fixture: " + label)
        include = work / ("negative-bridge-" + label)
        include.mkdir()
        (include / header.name).write_text(text.replace(before, after))
        require(compile_contract(include, label) != 0,
                "C bridge checker accepted changed " + label)
        rejected.append(label)
    result = {
        "header_sha256": file_sha(header), "contract_sha256": file_sha(source),
        "public_entrypoints": sorted(BRIDGE_EXPORTS),
        "android_arm64_type_assertions": 7,
        "negative_signature_controls_rejected": rejected,
        "scope": "Compile-only C interface contract; no Android runtime execution",
    }
    report(evidence / "TORRSERVER-BRIDGE-CONTRACT.json", result)
    print("Verified six TorrServer C bridge signatures and callback type; both drift controls rejected.")
    return result


def embedded_metadata(library):
    result = subprocess.run(
        ["go", "version", "-m", str(library)], check=True, text=True,
        capture_output=True, timeout=90,
        env={**os.environ, "GOTOOLCHAIN": "go1.26.12"})
    lines = result.stdout.splitlines()
    require(lines and lines[0].startswith(str(library) + ":"),
            "Unexpected embedded Go metadata header")
    lines[0] = lines[0].replace(str(library.parent) + "/", "", 1)
    return "\n".join(lines) + "\n"


def replace_aar(source, destination, candidate):
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(destination, "w") as new:
        names = old.namelist()
        require(len(names) == len(set(names)) and ENTRY in names and "classes.jar" in names,
                "Unexpected TorrServer AAR inventory")
        require(base.sha(old.read(ENTRY)) == base.BETA_NATIVE[LIB],
                "Original TorrServer native hash differs from beta")
        for item in old.infolist():
            new.writestr(item, candidate if item.filename == ENTRY else old.read(item))
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(destination) as new:
        require(old.namelist() == new.namelist(), "TorrServer AAR inventory changed")
        require(all(old.read(n) == new.read(n) for n in old.namelist() if n != ENTRY),
                "TorrServer wrapper or unrelated AAR bytes changed")
        require(new.read(ENTRY) == candidate, "TorrServer candidate missing from AAR")
        return base.sha(old.read("classes.jar"))


def verify_scan(scan, candidate_sha):
    require(scan.get("library_sha256") == candidate_sha and
            isinstance(scan.get("components"), dict) and scan["components"] and
            scan.get("matches") == {} and
            all(not value for value in scan["components"].values()),
            "Missing, mismatched or non-clean embedded Go component scan")


def prepare(work, mirror, evidence, previous_apk):
    work.mkdir(parents=True, exist_ok=False)
    isolated = evidence / "torrserver-isolated"
    isolated.mkdir(parents=True, exist_ok=False)
    sqlite = load(evidence / "LOCAL-SQLITE-MIRROR.json")
    javascript = load(evidence / "LOCAL-QUICKJS-MIRROR.json")
    previous = load(evidence / "QUICKJS-HYBRID-INTEGRATION.json")
    require(previous.get("status") == "two_component_unsigned_trial_verified" and
            previous.get("hybrid_apk_sha256") == file_sha(previous_apk) and
            previous.get("release_approved") is False,
            "No exact verified two-library baseline")
    before = base.native_rows(previous_apk)
    require(base.native_digests(before) == expected_previous(sqlite, javascript),
            "Two-library baseline native inventory changed")

    aar = work / AAR
    ensure_verified_file(aar, AAR_SHA, SIZE,
                         [URL, *maven_artifact_urls(COORD, REMOTE)], exact_size=SIZE,
                         candidates=gradle_candidates(GROUP, ARTIFACT, VERSION, AAR))
    with zipfile.ZipFile(aar) as archive:
        require(len(archive.namelist()) == len(set(archive.namelist())),
                "Duplicate original AAR entries")
        original_bytes = archive.read(ENTRY)
    require(base.sha(original_bytes) == base.BETA_NATIVE[LIB],
            "TorrServer source AAR differs from the actual beta")
    original_library = work / "original" / LIB
    original_library.parent.mkdir()
    original_library.write_bytes(original_bytes)

    stage = work / "candidate"
    subprocess.run(["bash", str(HERE / "nimivue_torrserver_rebuild.sh"),
                    str(isolated.resolve()), str(stage.resolve())], check=True)
    candidate = stage / LIB
    candidate_hash = file_sha(candidate)
    require(candidate_hash != base.BETA_NATIVE[LIB], "Original TorrServer reused")
    metadata_path = isolated / "TORRSERVER-EMBEDDED-GO.txt"
    require(embedded_metadata(candidate) == metadata_path.read_text(),
            "Recorded Go metadata does not describe the exact candidate")
    verify_embedded_go(isolated, candidate, "HYBRID-GO-OSV.json")
    verify_scan(load(isolated / "HYBRID-GO-OSV.json"), candidate_hash)
    segments = inspect_elf(candidate.read_bytes())
    before_dynamic, after_dynamic = dynamic(TOOL, original_library), dynamic(TOOL, candidate)
    bridge_contract = verify_bridge_header(stage, isolated, work)
    original_exports = symbols(TOOL, original_library, True)
    candidate_exports = symbols(TOOL, candidate, True)
    header = command(TOOL / "llvm-readelf", "-h", candidate)
    consumers = []
    consumed_exports = set()
    consumer_dir = work / "actual-apk-consumers"
    consumer_dir.mkdir()
    with zipfile.ZipFile(previous_apk) as archive:
        for name, row in sorted(before.items()):
            path = consumer_dir / name
            path.write_bytes(archive.read("lib/arm64-v8a/" + name))
            require(file_sha(path) == row["sha256"], "Actual native consumer drift")
            imports = symbols(TOOL, path, False)
            needed = dynamic(TOOL, path)["needed"]
            if name != LIB:
                consumed_exports.update(imports & original_exports)
            missing = sorted((imports & original_exports) - candidate_exports)
            consumers.append({"library": name, "sha256": row["sha256"],
                              "needed": needed, "missing_imported_exports": missing})
    public = sorted(BRIDGE_EXPORTS)
    abi = {
        "original_sha256": base.BETA_NATIVE[LIB], "candidate_sha256": candidate_hash,
        "original_exports": sorted(original_exports), "candidate_exports": sorted(candidate_exports),
        "missing_original_exports": sorted(original_exports - candidate_exports),
        "public_bridge_exports": public, "bridge_contract": bridge_contract,
        "before": before_dynamic, "after": after_dynamic,
        "segments": segments, "arm64": "AArch64" in header, "consumers": consumers,
        "scope": "All original exports, six exact C bridge functions and actual APK consumers; no device coverage",
        "release_approved": False,
    }
    report(isolated / "TORRSERVER-ABI-16K.json", abi)
    require("AArch64" in header and "DYN" in header and
            segments and all(s["passed"] for s in segments),
            "TorrServer candidate is not an aligned ARM64 shared library")
    require(before_dynamic["soname"] == after_dynamic["soname"] and
            set(after_dynamic["needed"]) <= set(before_dynamic["needed"]),
            "TorrServer SONAME or external dependency changed")
    require_exports(original_exports, candidate_exports, consumed_exports)
    require(all(not row["missing_imported_exports"] for row in consumers),
            "An actual native consumer lost a linked export")

    destination = mirror / Path(*GROUP.split("."), ARTIFACT, VERSION)
    destination.mkdir(parents=True, exist_ok=False)
    pom = destination / POM
    ensure_verified_file(pom, POM_HASHES[COORD], 1024 * 1024,
                         maven_artifact_urls(COORD, REMOTE, "pom"),
                         candidates=gradle_candidates(GROUP, ARTIFACT, VERSION, POM))
    root = ET.parse(pom).getroot()
    require([root.findtext("{*}" + name) for name in ("groupId", "artifactId", "version")]
            == [GROUP, ARTIFACT, VERSION], "TorrServer POM identity mismatch")
    result = destination / AAR
    classes_sha = replace_aar(aar, result, candidate.read_bytes())
    report(evidence / "LOCAL-TORRSERVER-MIRROR.json", {
        "coordinate": COORD, "original_aar_sha256": file_sha(aar),
        "replacement_aar_sha256": file_sha(result), "replacement_aar_size": result.stat().st_size,
        "unchanged_pom_sha256": file_sha(pom), "unchanged_classes_jar_sha256": classes_sha,
        "candidate_sha256": candidate_hash, "abi_sha256": file_sha(isolated / "TORRSERVER-ABI-16K.json"),
        "go_scan_sha256": file_sha(isolated / "HYBRID-GO-OSV.json"),
        "embedded_metadata_sha256": file_sha(metadata_path),
        "source_evidence": evidence_receipt(isolated),
        "previous_apk_sha256": file_sha(previous_apk), "release_approved": False,
    })
    print("TorrServer source rebuild, embedded Go scan, all original exports, exact C bridge and 16 KiB segments passed.")


def verify_hybrid(previous_apk, new_apk, previous_manifest, new_manifest, evidence):
    sqlite = load(evidence / "LOCAL-SQLITE-MIRROR.json")
    javascript = load(evidence / "LOCAL-QUICKJS-MIRROR.json")
    mirror = load(evidence / "LOCAL-TORRSERVER-MIRROR.json")
    isolated = evidence / "torrserver-isolated"
    require(file_sha(previous_apk) == mirror["previous_apk_sha256"],
            "Two-library baseline changed after preparation")
    require(file_sha(isolated / "TORRSERVER-ABI-16K.json") == mirror["abi_sha256"] and
            file_sha(isolated / "HYBRID-GO-OSV.json") == mirror["go_scan_sha256"] and
            file_sha(isolated / "TORRSERVER-EMBEDDED-GO.txt") == mirror["embedded_metadata_sha256"],
            "TorrServer validation evidence changed")
    require(evidence_receipt(isolated) == mirror["source_evidence"],
            "Source, Go graph, ANET or native evidence changed after preparation")
    verify_scan(load(isolated / "HYBRID-GO-OSV.json"), mirror["candidate_sha256"])
    before, after = base.native_rows(previous_apk), base.native_rows(new_apk)
    require_native_delta(base.native_digests(before), base.native_digests(after),
                         sqlite, javascript, mirror["candidate_sha256"])
    require(all(after[name]["aligned_16k"] for name in (base.LIB, quickjs.LIB, LIB)),
            "One of the three packaged replacements fails 16 KiB")
    old_graph, new_graph = base.artifacts(previous_manifest), base.artifacts(new_manifest)
    quickjs.compare_delta(old_graph, new_graph, KEY, (SIZE, AAR_SHA, 1),
                          (mirror["replacement_aar_size"], mirror["replacement_aar_sha256"], 1))
    for key, proof in ((base.KEY, sqlite), (quickjs.KEY, javascript)):
        require(new_graph.get(key) == (proof["replacement_aar_size"], proof["replacement_aar_sha256"], 1),
                "Previously verified replacement AAR was lost")
    old_code, new_code = base.apk_resources(previous_apk), base.apk_resources(new_apk)
    require(old_code and old_code == new_code, "DEX, manifest or resource bytes changed")
    old_payloads, new_payloads = other_apk_payloads(previous_apk), other_apk_payloads(new_apk)
    require(old_payloads and old_payloads == new_payloads,
            "An APK payload outside the TorrServer member changed")
    failed = sorted(name for name, row in after.items() if not row["aligned_16k"])
    report(evidence / "TORRSERVER-HYBRID-INTEGRATION.json", {
        "status": "three_component_unsigned_trial_verified",
        "previous_apk_sha256": file_sha(previous_apk), "hybrid_apk_sha256": file_sha(new_apk),
        "replacements": [base.LIB, quickjs.LIB, LIB], "unchanged_beta_native_libraries": 20,
        "external_artifact_changes_from_quickjs_hybrid": base.graph_delta(old_graph, new_graph),
        "code_resource_digest_differences": [], "native_libraries": after,
        "unchanged_other_apk_payload_entries": len(old_payloads),
        "remaining_16k_failures": failed, "full_apk_16k_aligned": not failed,
        "raw_legacy_bytecode_compatible": False, "device_tested": False,
        "external_extensions_reviewed": False, "release_approved": False,
    })
    print("Three-component unsigned hybrid verified; 20 other beta native libraries byte-identical.")


class Tests(unittest.TestCase):
    def test_exact_lowercase_bridge_and_all_original_exports_required(self):
        original = set(BRIDGE_EXPORTS) | {"_crosscall2", "_private_impl"}
        require_exports(original, original | {"NewExport"}, {"_crosscall2"})
        for missing in original:
            with self.assertRaises(ValueError):
                require_exports(original, original - {missing}, {"_crosscall2"})
        for missing in BRIDGE_EXPORTS:
            with self.assertRaises(ValueError):
                require_exports(original - {missing}, original, {"_crosscall2"})
        with self.assertRaises(ValueError):
            require_exports(set(), original)
        with self.assertRaises(ValueError):
            require_exports({"StartServer", "StopServer"}, {"StartServer", "StopServer"})

    def test_preserves_sqlite_quickjs_and_other_native_bytes(self):
        sqlite, javascript = {"candidate_sha256": "a"*64}, {"candidate_sha256": "b"*64}
        before = expected_previous(sqlite, javascript)
        after = dict(before, **{LIB: "c"*64})
        require_native_delta(before, after, sqlite, javascript, "c"*64)
        for name in (base.LIB, quickjs.LIB, "libmpv.so", LIB):
            damaged = dict(after, **{name: "d"*64})
            with self.assertRaises(ValueError):
                require_native_delta(before, damaged, sqlite, javascript, "c"*64)

    def test_previous_baseline_and_candidate_must_be_real(self):
        sqlite, javascript = {"candidate_sha256": "a"*64}, {"candidate_sha256": "b"*64}
        before = expected_previous(sqlite, javascript)
        with self.assertRaises(ValueError):
            require_native_delta(base.BETA_NATIVE, before, sqlite, javascript, "c"*64)
        with self.assertRaises(ValueError):
            require_native_delta(before, before, sqlite, javascript, before[LIB])

    def test_security_scan_cannot_be_missing_stale_or_nonclean(self):
        clean = {"library_sha256": "c"*64, "components": {"stdlib:1.26.12": []}, "matches": {}}
        verify_scan(clean, "c"*64)
        for changed in ({}, dict(clean, library_sha256="d"*64),
                        dict(clean, components={}), dict(clean, matches={"x": ["CVE-example"]}),
                        dict(clean, components={"x": ["CVE-example"]})):
            with self.assertRaises(ValueError):
                verify_scan(changed, "c"*64)

    def test_original_package_identity_is_pinned(self):
        self.assertEqual(TARGETS, (LIB,))
        self.assertEqual(AAR_SHA, "b59452445baf3a130444bf74ebd3bf4dc8279bfd772309493b29fe5eda5ca713")
        self.assertEqual(SIZE, 29891924)
        self.assertEqual(POM_HASHES[COORD],
                         "904c702b13989ea8deee27a369e44dbf580c81ab9ef5d927c9c50768ca8cfeac")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv) == 6 and sys.argv[1] == "prepare":
        prepare(*(Path(p).resolve() for p in sys.argv[2:]))
    elif len(sys.argv) == 7 and sys.argv[1] == "verify":
        verify_hybrid(*(Path(p).resolve() for p in sys.argv[2:]))
    else:
        raise SystemExit("Use --self-test, prepare WORK MIRROR EVIDENCE PREVIOUS_APK, or verify PREVIOUS_APK NEW_APK PREVIOUS_MANIFEST NEW_MANIFEST EVIDENCE")
