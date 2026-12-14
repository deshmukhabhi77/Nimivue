#!/usr/bin/env python3
"""Experiment 12: exact beta baseline, one local SQLite replacement, evidence only."""
import csv
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from nimivue_16k_candidates import INPUTS, SQLITE_SHA3, original, source_build, verify, source_review
from nimivue_abi_consumer_audit import require_readiness
from nimivue_elf_alignment import inspect_elf
from nimivue_native_integration import gradle_candidates
from nimivue_resilient_download import ensure_verified_file

BETA_SHA = "1341c18fddd814b80db9df806ab513c64471e57a"
PRODUCTION_PARENT = "169ccaeb010098a41bd18af92757e92f54061286"
BETA_MANIFEST = "897586037d1ed874d472dcf0afa19b8a4e54e7a26b5ed3f153c084ab79250c7d"
BETA_EVIDENCE_ZIP = "7c3b836684968f7054455bdbfdba677366d7bf1d6120a632373e7ff09468062f"
BETA_APK = "b27bd71843419de5cdfaf42cb0fb88f1bfff1408cccc2e56a8159a1cf5f81db8"
HISTORICAL_SQLITE_CANDIDATE = "60136897516a5173c800106a3a8e19fb4db83f5c45e724101a73898e414ed7da"
LIB = "libsqlite3x.so"
ENTRY = "jni/arm64-v8a/" + LIB
COORD, SIZE, AAR_SHA, REMOTE, LIBS = INPUTS["sqlite"]
GROUP, ARTIFACT, VERSION = COORD.split(":")
FILENAME = ARTIFACT + "-" + VERSION + ".aar"
POM = ARTIFACT + "-" + VERSION + ".pom"
KEY = (COORD, FILENAME)
# Measured from the actual signed Beta #15 APK; matched all 23 entries
# in the independently hash-verified preflight #19 manifest.
BETA_NATIVE = {
    "libandroidx.graphics.path.so": "41e9a793c43a0f4fddb19e33f346bace464f30f888ba7b9eaf96294ea115bfb6",
    "libarchive-jni.so": "c7fb053fa75c6b051d9bfd642ca84fe536327eb988fcf6e11c48749e5e8fbdf0",
    "libavcodec.so": "964d01180cb02984e7831d92f8e3c13e2f7d2edf0efad988000c9b282a4a77f8",
    "libavdevice.so": "6d741a8c1f0f04ba15334c69cf3ed38241eca6a15dfc0a08605a4e53f402c283",
    "libavfilter.so": "d078b7b470c7c6b96753abbf4c4e889d57fbfc980bf9ce3d5883f96b3f5e71e9",
    "libavformat.so": "41d7008e14405aad116694dafde0025ddbc6884294cbb5994c4f2e1c6251770a",
    "libavutil.so": "70b36eba85bdd92847b42b01ceffa7d13c6f8a7c56c94ba67b3c521f7162c0c3",
    "libc++_shared.so": "f9992c4ba6b7c5a716e3a202fceb1ce029d6a2b0605838ac6b3219f489dd7970",
    "libconscrypt_jni.so": "fd5a080ced130e2c2e7982cb9c82b5601fc84df61f41129dd0d3ecdbf2c96155",
    "libffmpegkit.so": "f51477d37e278c9d57a91ef0f7b7ff7ae32bf74c83dbc692977865fbfd8b1938",
    "libffmpegkit_abidetect.so": "80afe8bbab474ca7d03b1fb108ae572fb4a773bf9aa141060d1fc7478caee9a8",
    "libimagedecoder.so": "7adecfe1b881254b59c209917460c96e751ede194f50e7fa6a60fa350f86adbf",
    "liblibrary.so": "1d8d378181e49301f506a91a1d7794800de3416dcc7865788a7169957498e6c7",
    "libmpv.so": "f65ee5f5dbe1213d1cbf0e1c2d8778bd2e1aecb6172de2c8b89bbe5f18bb3291",
    "libplayer.so": "ab85c696045ffdff4aaee79714f063b686aa5e32d4e4aab8b0579e2500f2c6f3",
    "libpostproc.so": "f5c8382386a13b6570414cc32a4d44c05068da0deaa6cfd4cf98cb4b3164051d",
    "libquickjs.so": "b1cbb6a134d9def33e234bfc019c4c83df853435017ab5d0f066a65cb0ab8713",
    "libsqlite3x.so": "7ca96f30b9a8147f42e4a7c83b10faecb3e2a85592f075d3994af6864d6241da",
    "libswresample.so": "43d0777dada13ed0b1785bf8022a43064ba45ccd5a49dfcd711f135879dcb914",
    "libswscale.so": "c53ce67f15abf2d4a4429a9c36e2657b6ebe33a02426adef1567e40111125a32",
    "libtorrserver.so": "5aeb25583d20171ac32025313018b59e04035c040a43841b3fd5a289e1a137f7",
    "libxml2.so": "3973baa357f6d343b074ab26a4f0ef67ae9a1d19bbc374be71dd05e6a88363b0",
    "libzstd-kmp.so": "10ec47f13bee884450b0911066019ba7aa6b4164a4c1f8c33c9d30dd3fd8868a",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def report(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def artifacts(path):
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        require(reader.fieldnames == ["component", "artifact", "bytes", "sha256"],
                "Unexpected resolved artifact manifest schema")
        rows = {}
        for row in reader:
            key = row["component"], row["artifact"]
            require(all(key), "Empty artifact identity")
            require(re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) and int(row["bytes"]) > 0,
                    "Invalid resolved artifact digest or size")
            identity = (int(row["bytes"]), row["sha256"])
            previous = rows.get(key)
            # Gradle may report the same artifact through multiple variant
            # edges. Retain the exact multiplicity, but reject different bytes
            # under one identity rather than silently overwriting either row.
            require(previous is None or previous[:2] == identity,
                    "Conflicting repeated artifact identity: " + ":".join(key))
            rows[key] = (*identity, 1 if previous is None else previous[2] + 1)
    require(rows, "Empty runtime artifact manifest")
    return rows


def graph_delta(before, after):
    return [{"component": k[0], "artifact": k[1], "before": before.get(k),
             "after": after.get(k)} for k in sorted(before.keys() | after.keys())
            if before.get(k) != after.get(k)]


def native_rows(apk):
    result = {}
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        require(len(names) == len(set(names)), "Duplicate APK entries")
        native = [n for n in names if n.startswith("lib/") and n.endswith(".so")]
        require(len(native) == 23 and all(re.fullmatch(r"lib/arm64-v8a/[^/]+\.so", n) for n in native),
                "Not the exact ARM64-only APK inventory")
        for n in native:
            data = z.read(n)
            segments = inspect_elf(data)
            result[pathlib.PurePosixPath(n).name] = {
                "sha256": sha(data), "size": len(data), "segments": segments,
                "aligned_16k": all(s["passed"] for s in segments),
            }
    return result


def native_digests(rows):
    return {name: row["sha256"] for name, row in rows.items()}


def exact_native_change(before, after, target_hash):
    require(set(before) == set(after) == set(BETA_NATIVE), "Native inventory drift")
    require(before == BETA_NATIVE, "Control APK no longer matches the 23 verified beta libraries")
    require(target_hash != before[LIB], "Replacement must differ from the original SQLite")
    expected = dict(before, **{LIB: target_hash})
    require(after == expected, "Unapproved native change or SQLite replacement missing")


def exact_graph_change(before, after, replacement):
    require(before.get(KEY) == (SIZE, AAR_SHA, 1), "Original SQLite resolution differs from beta")
    require(after.get(KEY) == (*replacement, 1) and after[KEY] != before[KEY], "Local SQLite AAR not resolved")
    require(set(before) == set(after) and
            all(before[k] == after[k] for k in before if k != KEY),
            "An unrelated Gradle artifact changed")


def apk_resources(apk):
    # Compare the actual DEX/resources/manifest entries as evidence. BuildConfig
    # and generated metadata can differ across builds; never infer UI tests.
    with zipfile.ZipFile(apk) as z:
        return {n: sha(z.read(n)) for n in z.namelist() if n == "AndroidManifest.xml"
                or n == "resources.arsc" or re.fullmatch(r"classes\d*\.dex", n)}


def baseline(beta_manifest, control_manifest, control_apk, evidence):
    require(file_sha(beta_manifest) == BETA_MANIFEST,
            "Resolved beta dependencies no longer match the archived preflight")
    before, control = artifacts(beta_manifest), artifacts(control_manifest)
    require(len(before) == 236 and sum(value[2] for value in before.values()) == 239,
            "Historical beta artifact inventory differs")
    rows = native_rows(control_apk)
    report(evidence / "BASELINE-COMPARISON.json", {
        "beta_source": BETA_SHA, "production_parent": PRODUCTION_PARENT,
        "verified_beta_apk_sha256": BETA_APK, "beta_manifest_sha256": file_sha(beta_manifest),
        "beta_artifacts": sum(value[2] for value in before.values()),
        "beta_unique_artifacts": len(before),
        "control_artifacts": sum(value[2] for value in control.values()),
        "control_unique_artifacts": len(control),
        "beta_to_control_external_changes": graph_delta(before, control),
        "control_apk_sha256": file_sha(control_apk), "control_native_libraries": rows,
        "matches_verified_beta_native_bytes": native_digests(rows) == BETA_NATIVE,
        "release_approved": False,
    })
    require(native_digests(rows) == BETA_NATIVE, "Control APK differs from beta native inventory")
    require(control.get(KEY) == (SIZE, AAR_SHA, 1), "Control SQLite AAR differs from reviewed input")
    print("All 23 original ARM64 libraries match Beta #15.")


def archived_baseline(archive, destination):
    require(file_sha(archive) == BETA_EVIDENCE_ZIP, "Historical beta evidence archive hash mismatch")
    with zipfile.ZipFile(archive) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "Duplicate evidence ZIP entries")
        data = z.read("EXTERNAL-ARTIFACTS.tsv")
    require(sha(data) == BETA_MANIFEST, "Historical beta manifest hash mismatch")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    rows = artifacts(destination)
    require(len(rows) == 236 and sum(v[2] for v in rows.values()) == 239,
            "Historical beta artifact count differs")
    print("Verified original beta preflight: 239 rows, 236 artifact identities.")


def copy_cached_pom(destination):
    options = [p for p in gradle_candidates(GROUP, ARTIFACT, VERSION, POM)
               if p.is_file() and not p.is_symlink()]
    require(options and len({file_sha(p) for p in options}) == 1,
            "Missing or conflicting SQLite POM from resolved control Gradle cache")
    src = options[0]
    require(0 < src.stat().st_size <= 1024 * 1024, "Invalid cached POM size")
    root = ET.parse(src).getroot()
    require([root.findtext("{*}" + k) for k in ("groupId", "artifactId", "version")]
            == [GROUP, ARTIFACT, VERSION], "SQLite POM coordinate mismatch")
    shutil.copyfile(src, destination)
    require(file_sha(src) == file_sha(destination), "POM byte drift")
    return file_sha(destination)


def replace_aar(source, destination, candidate):
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(destination, "w") as new:
        names = old.namelist()
        require(len(names) == len(set(names)) and ENTRY in names and "classes.jar" in names,
                "Unexpected SQLite AAR inventory")
        require(sha(old.read(ENTRY)) == LIBS[LIB], "SQLite original native hash mismatch")
        for item in old.infolist():
            new.writestr(item, candidate if item.filename == ENTRY else old.read(item))
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(destination) as new:
        require(old.namelist() == new.namelist(), "SQLite AAR entries changed")
        require(all(old.read(n) == new.read(n) for n in old.namelist() if n != ENTRY),
                "Non-target AAR payload changed")
        require(new.read(ENTRY) == candidate, "SQLite candidate not present")
        return sha(old.read("classes.jar"))


def prepare(work, mirror, evidence):
    work.mkdir(parents=True, exist_ok=False)
    isolated = evidence / "sqlite-isolated"
    isolated.mkdir(parents=True)
    aar = work / FILENAME
    # The control Gradle run already resolved the historical AAR. Reuse only
    # exact reviewed bytes, avoiding another unnecessary JitPack request.
    ensure_verified_file(aar, AAR_SHA, SIZE, [], exact_size=SIZE,
                         candidates=gradle_candidates(GROUP, ARTIFACT, VERSION, FILENAME))
    original("sqlite", work, isolated)
    source_build("sqlite", work, isolated)
    verify("sqlite", work, isolated)
    source_review(isolated)
    abi = json.loads((isolated / "CANDIDATE-ABI-16K.json").read_text())
    scan = json.loads((isolated / "SOURCE-SECURITY-REVIEW.json").read_text())
    require_readiness(abi, scan, "sqlite")
    source = json.loads((isolated / "SQLITE-SOURCE.json").read_text())
    require(source.get("sha3_256") == SQLITE_SHA3 and source.get("version") == "3.55.0",
            "Unverified SQLite amalgamation")
    candidate = (work / "candidate" / LIB).read_bytes()
    candidate_hash = sha(candidate)
    require(abi["libraries"][0]["candidate_sha256"] == candidate_hash and
            abi["libraries"][0]["original_sha256"] == LIBS[LIB],
            "ABI proof does not bind the actual replacement bytes")
    require(all(s["passed"] for s in inspect_elf(candidate)), "SQLite candidate ELF not 16 KB aligned")
    destination = mirror / pathlib.Path(*GROUP.split("."), ARTIFACT, VERSION)
    destination.mkdir(parents=True, exist_ok=False)
    pom_sha = copy_cached_pom(destination / POM)
    result = destination / FILENAME
    classes_sha = replace_aar(aar, result, candidate)
    report(evidence / "LOCAL-SQLITE-MIRROR.json", {
        "coordinate": COORD, "original_aar_sha256": AAR_SHA,
        "replacement_aar_sha256": file_sha(result), "replacement_aar_size": result.stat().st_size,
        "unchanged_pom_sha256": pom_sha, "unchanged_classes_jar_sha256": classes_sha,
        "replaced_entry": ENTRY, "candidate_sha256": candidate_hash,
        "historical_candidate_sha256": HISTORICAL_SQLITE_CANDIDATE,
        "byte_identical_to_historical_candidate": candidate_hash == HISTORICAL_SQLITE_CANDIDATE,
        "release_approved": False,
    })


def verify_hybrid(control_apk, hybrid_apk, control_manifest, hybrid_manifest, evidence):
    mirror = json.loads((evidence / "LOCAL-SQLITE-MIRROR.json").read_text())
    before, after = native_rows(control_apk), native_rows(hybrid_apk)
    c, h = artifacts(control_manifest), artifacts(hybrid_manifest)
    exact_native_change(native_digests(before), native_digests(after), mirror["candidate_sha256"])
    exact_graph_change(c, h, (mirror["replacement_aar_size"], mirror["replacement_aar_sha256"]))
    require(after[LIB]["aligned_16k"], "Packaged SQLite ELF fails 16 KB alignment")
    before_code, after_code = apk_resources(control_apk), apk_resources(hybrid_apk)
    require(before_code and set(before_code) == set(after_code), "APK code/resource inventory changed")
    failed = sorted(k for k, row in after.items() if not row["aligned_16k"])
    report(evidence / "HYBRID-INTEGRATION.json", {
        "status": "one_component_integration_verified",
        "control_apk_sha256": file_sha(control_apk), "hybrid_apk_sha256": file_sha(hybrid_apk),
        "verified_replacement": LIB, "unchanged_native_libraries": 22,
        "external_artifact_changes": graph_delta(c, h), "hybrid_native_libraries": after,
        "code_resource_digest_differences": sorted(k for k in before_code if before_code[k] != after_code[k]),
        "remaining_16k_failures": failed, "full_apk_16k_aligned": not failed,
        "release_approved": False, "device_tested": False,
        "scope": "Isolated SQLite integration only. Other beta libraries remain unapproved; no APK distribution.",
    })
    print("Hybrid verified: 1 native replacement, 22 byte-identical libraries, no unrelated artifact changes.")


class Tests(unittest.TestCase):
    def test_valid_native_change(self):
        new = dict(BETA_NATIVE, **{LIB: "a"*64})
        exact_native_change(BETA_NATIVE, new, "a"*64)

    def test_unrelated_native_change_rejected(self):
        new = dict(BETA_NATIVE, **{LIB: "a"*64, "libmpv.so": "b"*64})
        with self.assertRaises(ValueError):
            exact_native_change(BETA_NATIVE, new, "a"*64)

    def test_missing_or_unchanged_target_rejected(self):
        with self.assertRaises(ValueError):
            exact_native_change(BETA_NATIVE, BETA_NATIVE, BETA_NATIVE[LIB])
        with self.assertRaises(ValueError):
            exact_native_change(BETA_NATIVE, {}, "a"*64)

    def test_graph_replacement(self):
        other = ("example:other:1", "other.jar")
        c = {KEY: (SIZE, AAR_SHA, 1), other: (1, "b"*64, 2)}
        h = dict(c)
        h[KEY] = (2, "a"*64, 1)
        exact_graph_change(c, h, (2, "a"*64))
        for changed in [(1, "c"*64, 2), (1, "b"*64, 1)]:
            h[other] = changed
            with self.assertRaises(ValueError):
                exact_graph_change(c, h, (2, "a"*64))

    def test_delta(self):
        self.assertEqual(len(graph_delta({("a", "b"): (1, "a", 2)}, {("a", "b"): (1, "a", 1)})), 1)

    def test_artifact_duplicate_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "manifest.tsv"
            header = "component\tartifact\tbytes\tsha256\n"
            row = "a:b:1\tb.aar\t10\t" + "a"*64 + "\n"
            path.write_text(header + row + row)
            self.assertEqual(artifacts(path), {("a:b:1", "b.aar"): (10, "a"*64, 2)})
            path.write_text(header + row + row.replace("a"*64, "b"*64))
            with self.assertRaises(ValueError):
                artifacts(path)

    def test_archive_integrity_is_mandatory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "archive.zip"
            path.write_bytes(b"invalid archive")
            dest = pathlib.Path(tmp) / "manifest.tsv"
            with self.assertRaises(ValueError):
                archived_baseline(path, dest)
            self.assertFalse(dest.exists())

    def test_pins(self):
        self.assertEqual(len(BETA_NATIVE), 23)
        self.assertEqual(BETA_NATIVE[LIB], LIBS[LIB])


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "--self-test":
        unittest.main(argv=[sys.argv[0]])
    elif mode == "archived-baseline":
        archived_baseline(*map(pathlib.Path, args))
    elif mode == "baseline":
        baseline(*map(pathlib.Path, args))
    elif mode == "prepare":
        prepare(*map(pathlib.Path, args))
    elif mode == "verify":
        verify_hybrid(*map(pathlib.Path, args))
    else:
        raise SystemExit("Unknown Experiment 12 command")
