#!/usr/bin/env python3
"""Diagnostic only. This never changes the original all-export ABI gate."""
import json
import pathlib
import re
import sys
import zipfile
from nimivue_16k_candidates import INPUTS, CENTRAL, JITPACK, SDK, hash_file, dump
from nimivue_resilient_download import ensure_verified_file, maven_artifact_urls
from nimivue_native_integration import symbols, dynamic

GOOGLE = "https://dl.google.com/dl/android/maven2/"
# Exact 10 AAR identities from independently verified Build #9 baseline
# EXTERNAL-ARTIFACTS.tsv. All 23 packaged original ARM64 library names required.
BASELINE = {
    key: (value[0], value[1], value[2], value[3])
    for key, value in INPUTS.items()
}
BASELINE.update({
    "graphics": ("androidx.graphics:graphics-path:1.0.1", 39380,
                 "8ca4032b6d79b351f0b59ad4b580eddbb9423e1652f7c958830687f1eee2ec03", GOOGLE),
    "mpv": ("com.github.aniyomiorg:aniyomi-mpv-lib:1.18.n", 14864948,
            "a08c2d3345fb1f46f7ffe2f68999f244666de4a1ed1f90a0cef6c1c761a6d793", JITPACK),
    "zstd": ("com.squareup.zstd:zstd-kmp-android:0.4.0", 1247244,
             "2778570454ae78026df42ace7168b8a6500f2521a5d497f2ab2fc0f804247826", CENTRAL),
    "torrent": ("io.github.secozzi:torrserver:0.1.1", 29891924,
                "b59452445baf3a130444bf74ebd3bf4dc8279bfd772309493b29fe5eda5ca713", CENTRAL),
    "conscrypt": ("org.conscrypt:conscrypt-android:2.5.3", 3750771,
                  "551ae4e301c571760d1791e647db6ed1dcb10d34dcae7aa12b67f220f2ce98d1", CENTRAL),
})
EXPECTED = set("""
libandroidx.graphics.path.so libquickjs.so libmpv.so libplayer.so libpostproc.so
libxml2.so libavcodec.so libavdevice.so libavfilter.so libavformat.so libavutil.so
libc++_shared.so libffmpegkit.so libffmpegkit_abidetect.so libswresample.so
libswscale.so libsqlite3x.so libimagedecoder.so libzstd-kmp.so liblibrary.so
libtorrserver.so libarchive-jni.so libconscrypt_jni.so
""".split())


def base_name(symbol):
    return symbol.split("@", 1)[0]


def classify_missing(missing, candidate, imports, provider, exports):
    """Describe exact and same-base matches; never authorize an ABI alias."""
    candidate_bases = {}
    for name in candidate:
        candidate_bases.setdefault(base_name(name), set()).add(name)
    findings = []
    for symbol in sorted(missing):
        base = base_name(symbol)
        consumers = sorted(n for n, syms in imports.items()
                           if n != provider and symbol in syms)
        possible = sorted(n for n, syms in imports.items()
                          if n != provider and any(
                              base_name(s) == base for s in syms))
        alternatives = sorted(n for n, syms in exports.items()
                              if n != provider and symbol in syms)
        same_base = sorted(candidate_bases.get(base, set()))
        findings.append({
            "provider": provider, "missing": symbol,
            "static_consumers": consumers,
            "same_base_import_consumers": possible,
            "candidate_same_base_exports": same_base,
            "other_original_providers": alternatives,
            "classification": "version_or_name_difference" if same_base
                              else "absent_base_name",
            "jni_export": symbol.startswith(("Java_", "JNI_")),
        })
    return findings


def consumer_audit(work, evidence):
    tool = SDK / "ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin"
    root = work / "consumer-audit"
    root.mkdir(exist_ok=False)
    old = {}
    result = {"status": "incomplete", "strict_gate_unchanged": True,
              "scope": "Original APK ELF imports only; runtime dlsym, JNI registration and feature use require separate review",
              "verified_aar_hashes": {}, "libraries": [], "findings": []}
    try:
        for key, (coord, size, sha, repo) in BASELINE.items():
            urls = maven_artifact_urls(coord, repo)
            if key == "mpv":
                urls.insert(0, "https://github.com/aniyomiorg/aniyomi-mpv-lib/releases/download/1.17.n/aniyomi-mpv-lib-1.17.n.aar")
            if key == "ffmpegkit":
                urls.insert(0, "https://github.com/jmir1/ffmpeg-kit/releases/download/1.18/aniyomi-ffmpeg-kit-1.18.aar")
            aar = root / (key + ".aar")
            ensure_verified_file(aar, sha, size, urls, exact_size=size)
            result["verified_aar_hashes"][coord] = hash_file(aar)
            with zipfile.ZipFile(aar) as z:
                if len(z.namelist()) != len(set(z.namelist())):
                    raise ValueError("Duplicate AAR entry: " + coord)
                for entry in z.namelist():
                    if entry.startswith("jni/arm64-v8a/") and entry.endswith(".so"):
                        name = pathlib.PurePosixPath(entry).name
                        if name in old or name not in EXPECTED:
                            raise ValueError("Unexpected/duplicate original native library: " + name)
                        path = root / name
                        path.write_bytes(z.read(entry))
                        old[name] = path
        if set(old) != EXPECTED or len(old) != 23:
            raise ValueError("Original native inventory differs from Build #9")
        imports = {name: symbols(tool, path, False) for name, path in old.items()}
        exports = {name: symbols(tool, path, True) for name, path in old.items()}
        result["libraries"] = [{"library": name, "sha256": hash_file(path),
                                "needed": dynamic(tool, path)["needed"],
                                "import_count": len(imports[name])}
                               for name, path in sorted(old.items())]
        abi = json.loads((evidence / "CANDIDATE-ABI-16K.json").read_text())
        result["providers"] = []
        if not abi.get("libraries"):
            raise ValueError("Missing candidate ABI reports")
        seen = set()
        for row in abi["libraries"]:
            name = row["library"]
            if name not in old or name in seen:
                raise ValueError("Unknown or duplicate candidate provider: " + name)
            seen.add(name)
            missing = row.get("missing_exports")
            if not isinstance(missing, list) or len(set(missing)) != len(missing):
                raise ValueError("Missing or duplicate ABI comparison evidence")
            if row["original_sha256"] != hash_file(old[name]):
                raise ValueError("Original provider identity mismatch")
            path = work / "candidate" / name
            if row["candidate_sha256"] != hash_file(path):
                raise ValueError("Candidate provider identity mismatch")
            candidate = symbols(tool, path, True)
            if set(missing) != exports[name] - candidate:
                raise ValueError("ABI evidence does not match actual binaries")
            findings = classify_missing(missing, candidate, imports, name, exports)
            result["findings"].extend(findings)
            result["providers"].append({
                "library": name,
                "original_sha256": row["original_sha256"],
                "candidate_sha256": row["candidate_sha256"],
                "missing_exact": len(findings),
                "missing_base_names": sum(f["classification"] == "absent_base_name" for f in findings),
                "version_or_name_differences": sum(f["classification"] == "version_or_name_difference" for f in findings),
                "missing_with_exact_static_consumers": sum(bool(f["static_consumers"]) for f in findings),
                "missing_jni": sum(f["jni_export"] for f in findings),
            })
        result["status"] = "complete_review_required"
    finally:
        dump(evidence / "ORIGINAL-NATIVE-CONSUMER-AUDIT.json", result)
    print("Audited 23 original native libraries; no export gate waived.")


def require_readiness(abi, scan, kind, quickjs_engine=None, quickjs_jni=None):
    expected = set(INPUTS[kind][-1])
    if kind == "ffmpegkit":
        expected.add("libxml2.so")
    rows = abi.get("libraries")
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("Incomplete original ABI or ELF evidence")
    if {row.get("library") for row in rows} != expected:
        raise ValueError("Unexpected original ABI or ELF provider inventory")
    if not all(row.get("passed") is True and row.get("missing_exports") == []
               and row.get("new_needed") == [] and row.get("segments")
               and all(seg.get("passed") is True for seg in row["segments"])
               and row.get("old_dynamic", {}).get("soname") == row.get("new_dynamic", {}).get("soname")
               and row.get("old_dynamic", {}).get("soname")
               and all(re.fullmatch(r"[0-9a-f]{64}", row.get(key, "")) for key in
                       ("original_sha256", "candidate_sha256"))
               for row in rows):
        raise ValueError("Original strict ABI or ELF gate not passed")
    sources = scan.get("sources")
    if (scan.get("status") != "completed_review_required" or not isinstance(sources, list)
            or not sources or any(row.get("advisories") != [] or not
                                  re.fullmatch(r"[0-9a-f]{40}", row.get("commit", ""))
                                  for row in sources)):
        raise ValueError("Source advisory review missing, incomplete or not passed")
    if kind == "quickjs":
        if not quickjs_engine or quickjs_engine.get("legacy_bytecode_fixture_compatible") is not True:
            raise ValueError("Legacy QuickJS bytecode migration requires review")
        if (not quickjs_jni or quickjs_jni.get("behavioral_assertions_passed") is not True
                or quickjs_jni.get("jni_diagnostics_clean") is not True
                or quickjs_jni.get("check_jni_warning_count") != 0
                or quickjs_jni.get("behavior_checks", 0) < 52
                or quickjs_jni.get("exception_lifetime_checks", 0) < 65):
            raise ValueError("QuickJS host behavior or JNI diagnostics missing or require review")


def readiness(evidence, kind):
    abi_path = evidence / "CANDIDATE-ABI-16K.json"
    scan_path = evidence / "SOURCE-SECURITY-REVIEW.json"
    abi, scan = (json.loads(p.read_text()) for p in (abi_path, scan_path))
    def optional_report(name):
        path = evidence / name
        return json.loads(path.read_text()) if path.is_file() else None
    require_readiness(abi, scan, kind,
                      optional_report("QUICKJS-ENGINE-COMPATIBILITY.json"),
                      optional_report("QUICKJS-HOST-JNI.json"))
    dump(evidence / "INTEGRATION-READINESS.json", {
        "isolated_gates_passed": True, "release_approved": False, "apk_integration_performed": False,
        "libraries": {row["library"]: row["candidate_sha256"] for row in abi["libraries"]},
        "abi_evidence_sha256": hash_file(abi_path),
        "source_scan_evidence_sha256": hash_file(scan_path),
        "remaining": ["Joint native and APK compatibility", "Full source and license clearance",
                      "Android device testing", "Reproduce audited source build in integration job"]})


def self_test():
    import unittest

    class EvidenceTests(unittest.TestCase):
        def test_version_classification(self):
            rows = classify_missing({"xmlFoo@LIBXML2_2.4.30", "xmlGone", "Java_X"},
                                    {"xmlFoo", "xmlFoo@LIBXML2_2.15"},
                                    {"provider": set(), "client": {"xmlFoo@LIBXML2_2.4.30", "xmlFoo"}},
                                    "provider", {"provider": set(), "other": {"xmlGone"}})
            found = {r["missing"]: r for r in rows}
            self.assertEqual(found["xmlFoo@LIBXML2_2.4.30"]["static_consumers"], ["client"])
            self.assertEqual(found["xmlFoo@LIBXML2_2.4.30"]["candidate_same_base_exports"],
                             ["xmlFoo", "xmlFoo@LIBXML2_2.15"])
            self.assertEqual(found["xmlGone"]["classification"], "absent_base_name")
            self.assertEqual(found["xmlGone"]["other_original_providers"], ["other"])
            self.assertTrue(found["Java_X"]["jni_export"])

        def valid(self, kind):
            expected = set(INPUTS[kind][-1])
            if kind == "ffmpegkit":
                expected.add("libxml2.so")
            abi = {"libraries": [{"library": n, "passed": True, "missing_exports": [],
                   "new_needed": [], "segments": [{"passed": True}],
                   "old_dynamic": {"soname": [n]}, "new_dynamic": {"soname": [n]},
                   "original_sha256": "a"*64, "candidate_sha256": "b"*64}
                   for n in sorted(expected)]}
            scan = {"status": "completed_review_required",
                    "sources": [{"commit": "c"*40, "advisories": []}]}
            return abi, scan

        def test_valid_sqlite(self):
            require_readiness(*self.valid("sqlite"), "sqlite")

        def test_missing_xml_is_blocked(self):
            abi, scan = self.valid("ffmpegkit")
            abi["libraries"] = [r for r in abi["libraries"] if r["library"] != "libxml2.so"]
            with self.assertRaises(ValueError):
                require_readiness(abi, scan, "ffmpegkit")

        def test_inconsistent_abi_is_blocked(self):
            abi, scan = self.valid("sqlite")
            abi["libraries"][0]["missing_exports"] = ["missing"]
            with self.assertRaises(ValueError):
                require_readiness(abi, scan, "sqlite")

        def test_missing_advisory_evidence_is_blocked(self):
            abi, scan = self.valid("sqlite")
            for invalid in ([], [{"commit": "c"*40}], [{"commit": "c"*40, "advisories": ["OSV-example"]}]):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    require_readiness(abi, dict(scan, sources=invalid), "sqlite")

        def test_missing_quickjs_evidence_is_blocked(self):
            abi, scan = self.valid("quickjs")
            engine = {"legacy_bytecode_fixture_compatible": True}
            jni = {"behavioral_assertions_passed": True, "jni_diagnostics_clean": True,
                   "check_jni_warning_count": 0, "behavior_checks": 52,
                   "exception_lifetime_checks": 65}
            require_readiness(abi, scan, "quickjs", engine, jni)
            for e, j in ((None, jni), (engine, None),
                         (dict(engine, legacy_bytecode_fixture_compatible=False), jni),
                         (engine, dict(jni, check_jni_warning_count=1))):
                with self.subTest(engine=e, jni=j), self.assertRaises(ValueError):
                    require_readiness(abi, scan, "quickjs", e, j)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(EvidenceTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.argv[1] == "--self-test":
        self_test()
    elif sys.argv[1] == "readiness":
        readiness(pathlib.Path(sys.argv[2]), sys.argv[3])
    else:
        consumer_audit(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
