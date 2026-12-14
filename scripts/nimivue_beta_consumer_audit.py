#!/usr/bin/env python3
"""Diagnostic ARM64 consumer audit from the exact previously verified Beta #15 APK.

No ABI exemption, source advisory waiver, APK packaging or publication.
"""
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
import zipfile

from nimivue_16k_candidates import SDK, dump, hash_file
from nimivue_abi_consumer_audit import EXPECTED, classify_missing
from nimivue_hybrid_recovery import BETA_APK, BETA_NATIVE
from nimivue_native_integration import dynamic, symbols

ARCHIVE_SHA = "677352af345d7704ca25d8b7e120d54f1ea25b4761f90f566cbfb8c70283626e"
ARCHIVE_SIZE = 42813044
APK_NAME = "nimivue-arm64-v8a-beta.apk"
APK_SIZE = 83329830
PREFIX = "lib/arm64-v8a/"
LIB = "libimagedecoder.so"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_entries(z):
    names = z.namelist()
    require(len(names) == len(set(names)), "Duplicate ZIP entry")
    return names


def unpack_native(apk, root, expected):
    with zipfile.ZipFile(apk) as z:
        names = unique_entries(z)
        native = {name for name in names if name.startswith(PREFIX) and name.endswith(".so")}
        require(native == {PREFIX + name for name in expected}, "Original APK ARM64 inventory differs")
        paths = {}
        for name, digest in sorted(expected.items()):
            entry = z.getinfo(PREFIX + name)
            require(0 < entry.file_size <= 200 * 1024 * 1024, "Invalid native member size")
            path = root / name
            with z.open(entry) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            require(hash_file(path) == digest, "Original APK native hash differs: " + name)
            paths[name] = path
        return paths


def unpack_beta(archive, root):
    require(archive.is_file() and archive.stat().st_size == ARCHIVE_SIZE and
            hash_file(archive) == ARCHIVE_SHA, "Beta artifact SHA-256 or size differs")
    require(set(BETA_NATIVE) == EXPECTED and len(BETA_NATIVE) == 23, "Beta native inventory differs")
    apk = root / APK_NAME
    with zipfile.ZipFile(archive) as z:
        unique_entries(z)
        member = z.getinfo(APK_NAME)
        require(member.file_size == APK_SIZE, "Beta APK size differs")
        with z.open(member) as src, apk.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    require(hash_file(apk) == BETA_APK, "Beta APK SHA-256 differs")
    return unpack_native(apk, root, BETA_NATIVE)


def audit(work, evidence, archive):
    tool = SDK / "ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin"
    result = {"status": "incomplete", "strict_gate_unchanged": True,
              "scope": "Actual signed Beta #15 APK ELF imports only; runtime dlsym, JNI registration and device behavior remain unverified",
              "reference": "GitHub Actions artifact 15831022982",
              "verified_aar_hashes": {}, "libraries": [], "findings": [],
              "release_approved": False}
    try:
        with tempfile.TemporaryDirectory(prefix="beta-consumer-", dir=work) as tmp:
            old = unpack_beta(archive, pathlib.Path(tmp))
            result["verified_archive_sha256"] = ARCHIVE_SHA
            result["verified_apk_sha256"] = BETA_APK
            imports = {name: symbols(tool, path, False) for name, path in old.items()}
            exports = {name: symbols(tool, path, True) for name, path in old.items()}
            result["libraries"] = [
                {"library": name, "sha256": hash_file(path),
                 "needed": dynamic(tool, path)["needed"], "import_count": len(imports[name])}
                for name, path in sorted(old.items())]
            abi = json.loads((evidence / "CANDIDATE-ABI-16K.json").read_text())
            rows = abi["libraries"]
            require(len(rows) == 1 and rows[0]["library"] == LIB, "Unexpected image ABI report")
            row = rows[0]
            candidate_path = work / "candidate" / LIB
            require(row["original_sha256"] == BETA_NATIVE[LIB] and
                    row["candidate_sha256"] == hash_file(candidate_path),
                    "ABI report does not identify actual inputs")
            require(row["prior_export_count"] == len(exports[LIB]) == 4147,
                    "Original export inventory differs")
            candidate = symbols(tool, candidate_path, True)
            missing = row["missing_exports"]
            require(isinstance(missing, list) and len(set(missing)) == len(missing) and
                    set(missing) == exports[LIB] - candidate, "ABI report differs from actual binaries")
            findings = classify_missing(set(missing), candidate, imports, LIB, exports)
            result["findings"] = findings
            result["providers"] = [{"library": LIB, "original_sha256": row["original_sha256"],
                "candidate_sha256": row["candidate_sha256"], "missing_exact": len(findings),
                "missing_base_names": sum(f["classification"] == "absent_base_name" for f in findings),
                "version_or_name_differences": sum(f["classification"] == "version_or_name_difference" for f in findings),
                "missing_with_exact_static_consumers": sum(bool(f["static_consumers"]) for f in findings),
                "missing_with_same_base_consumers": sum(bool(f["same_base_import_consumers"]) for f in findings),
                "missing_jni": sum(f["jni_export"] for f in findings),
                "direct_needed_consumers": sorted(r["library"] for r in result["libraries"]
                                                  if r["library"] != LIB and LIB in r["needed"])}]
            result["status"] = "complete_review_required"
    except Exception as exc:
        result["failure"] = type(exc).__name__ + ": " + str(exc)
        raise
    finally:
        dump(evidence / "ORIGINAL-NATIVE-CONSUMER-AUDIT.json", result)
    print("Verified", len(result["libraries"]), "original APK libraries; missing exports:",
          len(result["findings"]), "; exact static consumers:",
          result["providers"][0]["missing_with_exact_static_consumers"],
          "; strict export and source gates unchanged.")


class Tests(unittest.TestCase):
    def test_exact_inventory_and_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            apk = root / "fixture.apk"
            payload = b"fixture bytes"
            with zipfile.ZipFile(apk, "w") as z:
                z.writestr(PREFIX + "libfixture.so", payload)
            expected = {"libfixture.so": hashlib.sha256(payload).hexdigest()}
            extracted = root / "ok"
            extracted.mkdir()
            self.assertEqual(unpack_native(apk, extracted, expected)["libfixture.so"].read_bytes(), payload)
            invalid = root / "invalid"
            invalid.mkdir()
            with self.assertRaisesRegex(ValueError, "inventory"):
                unpack_native(apk, invalid, {})
            with self.assertRaisesRegex(ValueError, "hash differs"):
                unpack_native(apk, invalid, {"libfixture.so": "0" * 64})

    def test_wrong_beta_archive_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            bad = root / "invalid.zip"
            bad.write_bytes(b"not beta")
            with self.assertRaisesRegex(ValueError, "SHA-256 or size"):
                unpack_beta(bad, root)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
    elif len(sys.argv) == 4 and sys.argv[1] == "--verify-reference":
        with tempfile.TemporaryDirectory(prefix="beta-reference-") as tmp:
            paths = unpack_beta(pathlib.Path(sys.argv[2]), pathlib.Path(tmp))
            dump(pathlib.Path(sys.argv[3]), {"verified_archive_sha256": ARCHIVE_SHA,
                "verified_apk_sha256": BETA_APK, "libraries": {n: hash_file(p) for n, p in paths.items()},
                "release_approved": False})
            print("Verified original Beta #15 archive, APK and all 23 libraries.")
    elif len(sys.argv) == 4:
        audit(*map(pathlib.Path, sys.argv[1:]))
    else:
        raise SystemExit("Usage: nimivue_beta_consumer_audit.py WORK EVIDENCE BETA_ARCHIVE")
