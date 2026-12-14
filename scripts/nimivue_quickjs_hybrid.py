#!/usr/bin/env python3
"""12.1: evidence-only SQLite + QuickJS ARM64 hybrid; no release approval.

The existing strict QuickJS legacy-bytecode gate remains unchanged. This
trial permits local unsigned integration only after an independent native,
source, JNI and source-recompilation proof. Never load arbitrary old bytecode
or claim that independently distributed extensions have been migrated.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

import nimivue_hybrid_recovery as base
from nimivue_16k_candidates import INPUTS, SOURCES, NDK, original, source_build, verify, source_review
from nimivue_abi_consumer_audit import require_readiness
from nimivue_elf_alignment import inspect_elf
from nimivue_native_integration import gradle_candidates, symbols, dynamic
from nimivue_resilient_download import ensure_verified_file, maven_artifact_urls

LIB = "libquickjs.so"
ENTRY = "jni/arm64-v8a/" + LIB
COORD, SIZE, SHA, REMOTE, LIBS = INPUTS["quickjs"]
GROUP, ARTIFACT, VERSION = COORD.split(":")
AAR = ARTIFACT + "-" + VERSION + ".aar"
POM = ARTIFACT + "-" + VERSION + ".pom"
KEY = (COORD, AAR)
APP_SOURCE = "core/common/src/main/java/eu/kanade/tachiyomi/network/JavaScriptEngine.kt"
APP_SOURCE_BLOB = "5c7894606068b0b0af71893e1a7f90dbabd00a63"
BASELINE = "2a0645f1caf46a7e5419f2bb83b3a8600572d6a4"
OLD_JS = """JSON.parse('{"n":40}').n + 2"""
TOOL = NDK / "toolchains/llvm/prebuilt/linux-x86_64/bin"
require = base.require
report = base.report
file_sha = base.file_sha

# The old fixture is generated locally from this exact, benign source by the
# reviewed legacy compiler. The production app is never given arbitrary
# legacy bytecode. All recovery below uses the separately available source.
JAVA_FIXTURE = r'''
import app.cash.quickjs.QuickJs;
import app.cash.quickjs.QuickJsException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Objects;

public final class NimivueSourceMigration {
  private static void eq(Object expected, Object actual) {
    if (!Objects.equals(expected, actual)) throw new AssertionError("QuickJS migration result mismatch");
  }
  public static void main(String[] args) throws Exception {
    byte[] old = Files.readAllBytes(Path.of(args[0]));
    String source = Files.readString(Path.of(args[1]));
    byte[] fresh;
    try (QuickJs js = QuickJs.create()) {
      // This is the one known, generated legacy fixture, not user input.
      try {
        js.execute(old);
        throw new AssertionError("Expected legacy-version rejection");
      } catch (QuickJsException expected) {
        // Recompile from source, never translate or execute old instructions.
      }
      eq(42, js.evaluate(source));
      fresh = js.compile(source, "nimivue-migration.js");
      if (fresh == null || fresh.length == 0) throw new AssertionError("No fresh bytecode");
      eq(42, js.execute(fresh));
      eq("日本語😀", js.evaluate("'日本語😀'"));
      eq("ABC", js.execute(js.compile("'abc'.toUpperCase()", "new.js")));
    }
    try (QuickJs js = QuickJs.create()) {
      eq(42, js.execute(fresh));
    }
    Files.write(Path.of(args[2]), fresh);
    System.out.println("QUICKJS_SOURCE_RECOMPILATION_OK=6");
  }
}
'''


def load(path):
    return json.loads(path.read_text())


def run(*args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, timeout=180,
                          **kwargs)


def source_audit(evidence):
    # Fail closed if tracked application source contains additional direct
    # engine/bytecode users requiring review. Dynamic code in external APKs,
    # reflection and opaque resources are explicitly outside this audit.
    names = run("git", "ls-files", "-z", capture_output=True).stdout.decode().split("\0")
    app_files = [Path(name) for name in names if name and
                 re.search(r"/src/(?:main|androidMain|commonMain)/", name) and
                 Path(name).suffix in {".kt", ".java", ".c", ".cpp", ".h", ".js", ".xml"}]
    direct = []
    references = []
    for path in app_files:
        content = path.read_text(encoding="utf-8")
        if re.search(r"\bQuickJs\b|app[./]cash[./]quickjs|libquickjs|JS_ReadObject|JS_WriteObject", content):
            direct.append(str(path))
        if re.search(r"\bJavaScriptEngine\b", content):
            references.append(str(path))
    blob = run("git", "hash-object", APP_SOURCE, capture_output=True).stdout.decode().strip()
    data = {"app_source_blob": blob, "source_files_scanned": len(app_files),
            "direct_engine_references": sorted(direct), "source_api_references": sorted(references),
            "external_extensions_reviewed": False, "scope": "Tracked first-party source only",
            "release_approved": False}
    report(evidence / "QUICKJS-APP-SOURCE-AUDIT.json", data)
    require(blob == APP_SOURCE_BLOB and sorted(direct) == [APP_SOURCE],
            "New direct QuickJS call sites require review")
    require(app_files, "No application sources scanned")
    print("First-party engine source unchanged; only reviewed direct QuickJS source API found.")
    return data


def migration_test(work, evidence, engine):
    require(engine.get("old_version") == "2021-03-27" and
            engine.get("candidate_version") == "2026-06-04" and
            engine.get("candidate_commit") == SOURCES["quickjs-engine"][1] and
            engine.get("same_engine_smoke") is True and
            engine.get("legacy_bytecode_fixture_compatible") is False and
            engine.get("legacy_bytecode_test_exit") == 20,
            "Unexpected legacy-bytecode behavior; do not auto-authorize")
    root = work / "host-jni"
    old = work / "legacy-bytecode.bin"
    require(0 < old.stat().st_size <= 65536, "Missing generated legacy fixture")
    source = root / "migration-source.js"
    source.write_text(OLD_JS, encoding="utf-8")
    java = root / "NimivueSourceMigration.java"
    java.write_text(JAVA_FIXTURE, encoding="utf-8")
    fresh = root / "migrated-bytecode.bin"
    jar = root / "classes.jar"
    javac = Path(shutil.which("javac") or "/nonexistent").resolve()
    run(javac, "-encoding", "UTF-8", "-cp", jar, "-d", root, java)
    result = subprocess.run([str(javac.parent / "java"), "-Xcheck:jni",
                             "-Djava.library.path=" + str(root),
                             "-cp", os.pathsep.join((str(root), str(jar))),
                             "NimivueSourceMigration", str(old), str(source), str(fresh)],
                            capture_output=True, text=True, timeout=60)
    log = result.stdout + result.stderr
    (evidence / "QUICKJS-SOURCE-MIGRATION.log").write_text(log)
    warnings = sum(x.startswith("WARNING") for x in log.splitlines())
    require(result.returncode == 0 and
            result.stdout.splitlines().count("QUICKJS_SOURCE_RECOMPILATION_OK=6") == 1 and
            warnings == 0 and fresh.is_file() and 0 < fresh.stat().st_size <= 65536 and
            file_sha(fresh) != file_sha(old), "Actual JNI source migration failed")
    proof = {"source_recompilation_passed": True, "legacy_fixture_rejected": True,
             "legacy_bytecode_sha256": file_sha(old), "new_bytecode_sha256": file_sha(fresh),
             "source_sha256": file_sha(source), "java_fixture_sha256": file_sha(java),
             "host_jni_sha256": file_sha(root / LIB), "java_classes_sha256": file_sha(jar),
             "checks": 6, "jni_warning_count": warnings, "release_approved": False,
             "raw_legacy_bytecode_compatible": False,
             "scope": "Known generated fixture with retained source only; extension-only blobs remain unresolved"}
    report(evidence / "QUICKJS-SOURCE-MIGRATION.json", proof)
    return proof


def trial_gate(abi, scan, engine, jni, migration):
    rows = abi.get("libraries", [])
    require(len(rows) == 1 and rows[0].get("library") == LIB, "Unexpected QuickJS provider")
    row = rows[0]
    require(row.get("passed") is True and row.get("prior_export_count", 0) >= 393 and
            row.get("original_sha256") == LIBS[LIB] and
            re.fullmatch(r"[0-9a-f]{64}", row.get("candidate_sha256", "")) and
            row.get("missing_exports") == [] and row.get("new_needed") == [] and
            row.get("old_dynamic", {}).get("soname") == row.get("new_dynamic", {}).get("soname") == [LIB] and
            row.get("segments") and all(x.get("passed") is True for x in row["segments"]),
            "QuickJS strict native ABI/ELF gate failed")
    sources = scan.get("sources", [])
    require(scan.get("status") == "completed_review_required" and
            {r.get("commit") for r in sources} == {SOURCES["quickjs"][1], SOURCES["quickjs-engine"][1]} and
            all(r.get("advisories") == [] for r in sources), "QuickJS source review incomplete or blocked")
    require(jni.get("behavioral_assertions_passed") is True and jni.get("behavior_checks", 0) >= 52 and
            jni.get("exception_lifetime_checks", 0) >= 65 and jni.get("jni_diagnostics_clean") is True and
            jni.get("check_jni_warning_count") == 0 and jni.get("original_aar_sha256") == SHA,
            "QuickJS real host JNI contract failed")
    require(engine.get("legacy_bytecode_fixture_compatible") is False and
            engine.get("legacy_bytecode_test_exit") == 20 and
            migration.get("source_recompilation_passed") is True and
            migration.get("legacy_fixture_rejected") is True and
            migration.get("raw_legacy_bytecode_compatible") is False and
            migration.get("checks", 0) >= 6 and migration.get("jni_warning_count") == 0 and
            migration.get("java_classes_sha256") == jni.get("original_java_classes_sha256"),
            "QuickJS source migration proof missing")
    # Do not substitute a synthetic passing bytecode report into the
    # existing production readiness function. Verify its refusal explicitly.
    try:
        require_readiness(abi, scan, "quickjs", engine, jni)
    except ValueError as error:
        require(str(error) == "Legacy QuickJS bytecode migration requires review",
                "Unexpected strict readiness blocker: " + str(error))
    else:
        raise ValueError("Legacy production gate unexpectedly approved")
    return row


def copy_pom(destination):
    options = [p for p in gradle_candidates(GROUP, ARTIFACT, VERSION, POM)
               if p.is_file() and not p.is_symlink()]
    require(options and len({file_sha(p) for p in options}) == 1, "Missing/conflicting QuickJS POM")
    source = options[0]
    require(0 < source.stat().st_size <= 1024*1024, "Invalid cached QuickJS POM")
    root = ET.parse(source).getroot()
    require([root.findtext("{*}" + k) for k in ("groupId", "artifactId", "version")]
            == [GROUP, ARTIFACT, VERSION], "QuickJS POM coordinate mismatch")
    shutil.copyfile(source, destination)
    require(file_sha(source) == file_sha(destination), "QuickJS POM changed")
    return file_sha(destination)


def prepare_native(work, evidence):
    """Build and independently verify QuickJS before any Gradle app build."""
    work.mkdir(parents=True, exist_ok=False)
    isolated = evidence / "quickjs-isolated"
    isolated.mkdir(parents=True)
    source_audit(evidence)
    aar = work / AAR
    ensure_verified_file(aar, SHA, SIZE, maven_artifact_urls(COORD, REMOTE), exact_size=SIZE,
                         candidates=gradle_candidates(GROUP, ARTIFACT, VERSION, AAR))
    # The modern source path is selected explicitly, never the old engine.
    os.environ["NIMIVUE_EXP_1143"] = "1"
    original("quickjs", work, isolated)
    source_build("quickjs", work, isolated)
    verify("quickjs", work, isolated)
    source_review(isolated)
    abi = load(isolated / "CANDIDATE-ABI-16K.json")
    scan = load(isolated / "SOURCE-SECURITY-REVIEW.json")
    engine = load(isolated / "QUICKJS-ENGINE-COMPATIBILITY.json")
    jni = load(isolated / "QUICKJS-HOST-JNI.json")
    migration = migration_test(work, isolated, engine)
    row = trial_gate(abi, scan, engine, jni, migration)
    candidate = work / "candidate" / LIB
    require(file_sha(candidate) == row["candidate_sha256"] and
            all(s["passed"] for s in inspect_elf(candidate.read_bytes())),
            "Candidate bytes do not match passed native gate")
    report(evidence / "QUICKJS-NATIVE-TRIAL.json", {
        "status": "isolated_source_and_jni_trial_passed",
        "candidate_sha256": file_sha(candidate), "original_aar_sha256": file_sha(aar),
        "abi_evidence_sha256": file_sha(isolated / "CANDIDATE-ABI-16K.json"),
        "source_evidence_sha256": file_sha(isolated / "SOURCE-SECURITY-REVIEW.json"),
        "engine_evidence_sha256": file_sha(isolated / "QUICKJS-ENGINE-COMPATIBILITY.json"),
        "jni_evidence_sha256": file_sha(isolated / "QUICKJS-HOST-JNI.json"),
        "migration_evidence_sha256": file_sha(isolated / "QUICKJS-SOURCE-MIGRATION.json"),
        "raw_legacy_bytecode_compatible": False, "release_approved": False})
    print("Isolated native trial complete; strict legacy-bytecode production gate remains blocked.")


def prepare(work, mirror, evidence, sqlite_apk):
    """Bind the already-tested native candidate to the actual SQLite APK."""
    isolated = evidence / "quickjs-isolated"
    proof = load(evidence / "QUICKJS-NATIVE-TRIAL.json")
    require(proof.get("status") == "isolated_source_and_jni_trial_passed" and
            proof.get("release_approved") is False, "No verified native trial")
    names = {
        "abi": "CANDIDATE-ABI-16K.json",
        "source": "SOURCE-SECURITY-REVIEW.json",
        "engine": "QUICKJS-ENGINE-COMPATIBILITY.json",
        "jni": "QUICKJS-HOST-JNI.json",
        "migration": "QUICKJS-SOURCE-MIGRATION.json",
    }
    for key, name in names.items():
        require(file_sha(isolated / name) == proof[key + "_evidence_sha256"],
                "Native trial evidence changed: " + name)
    abi, scan, engine, jni, migration = (load(isolated / name) for name in names.values())
    row = trial_gate(abi, scan, engine, jni, migration)
    candidate = work / "candidate" / LIB
    aar = work / AAR
    data = candidate.read_bytes()
    require(file_sha(aar) == SHA == proof["original_aar_sha256"] and
            file_sha(candidate) == proof["candidate_sha256"] == row["candidate_sha256"] and
            all(s["passed"] for s in inspect_elf(data)), "Candidate or original AAR changed since native trial")
    # Use the actual previous hybrid APK, not additional network downloads,
    # for all original consumer inspections. Every library hash is checked.
    sqlite = load(evidence / "LOCAL-SQLITE-MIRROR.json")
    old = base.native_rows(sqlite_apk)
    expected = dict(base.BETA_NATIVE, **{base.LIB: sqlite["candidate_sha256"]})
    require(base.native_digests(old) == expected, "SQLite hybrid drift before QuickJS integration")
    root = work / "actual-apk-consumers"
    root.mkdir()
    consumer_rows = []
    with zipfile.ZipFile(sqlite_apk) as z:
        for name, meta in sorted(old.items()):
            path = root / name
            path.write_bytes(z.read("lib/arm64-v8a/" + name))
            require(file_sha(path) == meta["sha256"], "Consumer bytes mismatch")
            consumer_rows.append({"library": name, "sha256": meta["sha256"],
                                  "needed": dynamic(TOOL, path)["needed"],
                                  "imports": len(symbols(TOOL, path, False))})
    original_exports = symbols(TOOL, root / LIB, True)
    require(original_exports and original_exports <= symbols(TOOL, candidate, True),
            "Candidate missing original actual-APK exports")
    report(isolated / "QUICKJS-ACTUAL-APK-CONSUMERS.json", {
        "libraries": consumer_rows, "original_export_count": len(original_exports),
        "missing_exports": [], "strict_gate_unchanged": True,
        "scope": "Actual SQLite hybrid ELF inventory; no dynamic extension coverage"})
    dest = mirror / Path(*GROUP.split("."), ARTIFACT, VERSION)
    dest.mkdir(parents=True, exist_ok=False)
    pom_sha = copy_pom(dest / POM)
    out = dest / AAR
    with zipfile.ZipFile(aar) as old_zip, zipfile.ZipFile(out, "w") as new_zip:
        names = old_zip.namelist()
        require(len(names) == len(set(names)) and ENTRY in names and "classes.jar" in names,
                "Unexpected original QuickJS AAR inventory")
        require(base.sha(old_zip.read(ENTRY)) == LIBS[LIB], "Original QuickJS bytes differ")
        classes_sha = base.sha(old_zip.read("classes.jar"))
        require(classes_sha == jni["original_java_classes_sha256"], "JNI Java classes differ from AAR")
        for item in old_zip.infolist():
            new_zip.writestr(item, data if item.filename == ENTRY else old_zip.read(item))
    with zipfile.ZipFile(aar) as old_zip, zipfile.ZipFile(out) as new_zip:
        require(old_zip.namelist() == new_zip.namelist() and
                all(old_zip.read(n) == new_zip.read(n) for n in old_zip.namelist() if n != ENTRY) and
                new_zip.read(ENTRY) == data, "Unapproved AAR payload change")
    report(evidence / "LOCAL-QUICKJS-MIRROR.json", {
        "coordinate": COORD, "original_aar_sha256": SHA, "replacement_aar_sha256": file_sha(out),
        "replacement_aar_size": out.stat().st_size, "unchanged_pom_sha256": pom_sha,
        "unchanged_classes_jar_sha256": classes_sha, "candidate_sha256": file_sha(candidate),
        "replaced_entry": ENTRY, "trial_only": True, "release_approved": False,
        "raw_legacy_bytecode_compatible": False, "external_extension_review_pending": True,
        "strict_production_readiness": "blocked_legacy_bytecode"})
    print("QuickJS native + JNI + source recovery trial gates passed; production legacy gate remains blocked.")


def compare_delta(before, after, key, old, new):
    require(before.get(key) == old and after.get(key) == new and old != new and
            set(before) == set(after) and all(before[k] == after[k] for k in before if k != key),
            "Unexpected dependency change")


def verify_hybrid(sqlite_apk, quickjs_apk, sqlite_manifest, quickjs_manifest, evidence):
    q, s = (load(evidence / name) for name in ("LOCAL-QUICKJS-MIRROR.json", "LOCAL-SQLITE-MIRROR.json"))
    before, after = base.native_rows(sqlite_apk), base.native_rows(quickjs_apk)
    expected = dict(base.BETA_NATIVE, **{base.LIB: s["candidate_sha256"]})
    require(base.native_digests(before) == expected and q["candidate_sha256"] != expected[LIB],
            "Previous SQLite hybrid changed or QuickJS candidate identical")
    expected[LIB] = q["candidate_sha256"]
    require(base.native_digests(after) == expected, "QuickJS APK contains unexpected native changes")
    require(after[LIB]["aligned_16k"] and after[base.LIB]["aligned_16k"],
            "Packaged candidate alignment failed")
    c, h = base.artifacts(sqlite_manifest), base.artifacts(quickjs_manifest)
    compare_delta(c, h, KEY, (SIZE, SHA, 1),
                  (q["replacement_aar_size"], q["replacement_aar_sha256"], 1))
    require(h.get(base.KEY) == (s["replacement_aar_size"], s["replacement_aar_sha256"], 1),
            "SQLite mirror was lost")
    old_code, new_code = base.apk_resources(sqlite_apk), base.apk_resources(quickjs_apk)
    require(old_code and old_code == new_code, "DEX or Android resource bytes unexpectedly changed")
    failed = sorted(name for name, row in after.items() if not row["aligned_16k"])
    report(evidence / "QUICKJS-HYBRID-INTEGRATION.json", {
        "status": "two_component_unsigned_trial_verified",
        "sqlite_apk_sha256": file_sha(sqlite_apk), "hybrid_apk_sha256": file_sha(quickjs_apk),
        "replacements": [base.LIB, LIB], "unchanged_beta_native_libraries": 21,
        "external_artifact_changes_from_sqlite_hybrid": base.graph_delta(c, h),
        "code_resource_digest_differences": [], "native_libraries": after,
        "remaining_16k_failures": failed, "full_apk_16k_aligned": not failed,
        "raw_legacy_bytecode_compatible": False, "device_tested": False,
        "external_extensions_reviewed": False, "release_approved": False})
    print("Two-component unsigned hybrid verified; 21 other beta native libraries byte-identical.")


class Tests(unittest.TestCase):
    def test_dependency_delta(self):
        other = ("g:a:1", "a.jar")
        c = {KEY: (SIZE, SHA, 1), other: (5, "x", 2)}
        h = dict(c)
        h[KEY] = (SIZE+1, "y", 1)
        compare_delta(c, h, KEY, c[KEY], h[KEY])
        h[other] = (5, "x", 1)
        with self.assertRaises(ValueError):
            compare_delta(c, h, KEY, c[KEY], h[KEY])

    def test_native_pin(self):
        self.assertEqual(base.BETA_NATIVE[LIB], LIBS[LIB])
        self.assertEqual(len(base.BETA_NATIVE), 23)

    def test_incomplete_evidence_fails_closed(self):
        with self.assertRaises(ValueError):
            trial_gate({}, {}, {}, {}, {})

    def test_trial_requires_and_preserves_legacy_block(self):
        row = {"library": LIB, "passed": True, "prior_export_count": 393,
               "original_sha256": LIBS[LIB], "candidate_sha256": "a"*64,
               "missing_exports": [], "new_needed": [], "segments": [{"passed": True}],
               "old_dynamic": {"soname": [LIB]}, "new_dynamic": {"soname": [LIB]}}
        abi = {"libraries": [row]}
        scan = {"status": "completed_review_required", "sources": [
            {"commit": SOURCES[key][1], "advisories": []}
            for key in ("quickjs", "quickjs-engine")]}
        engine = {"legacy_bytecode_fixture_compatible": False, "legacy_bytecode_test_exit": 20}
        jni = {"behavioral_assertions_passed": True, "behavior_checks": 52,
               "exception_lifetime_checks": 65, "jni_diagnostics_clean": True,
               "check_jni_warning_count": 0, "original_aar_sha256": SHA,
               "original_java_classes_sha256": "b"*64}
        migration = {"source_recompilation_passed": True, "legacy_fixture_rejected": True,
                     "raw_legacy_bytecode_compatible": False, "checks": 6,
                     "jni_warning_count": 0, "java_classes_sha256": "b"*64}
        self.assertEqual(trial_gate(abi, scan, engine, jni, migration), row)
        with self.assertRaisesRegex(ValueError, "Legacy QuickJS bytecode"):
            require_readiness(abi, scan, "quickjs", engine, jni)
        for bad in (dict(migration, checks=5), dict(migration, legacy_fixture_rejected=False)):
            with self.assertRaises(ValueError):
                trial_gate(abi, scan, engine, jni, bad)
        with self.assertRaises(ValueError):
            trial_gate(abi, scan, engine, dict(jni, check_jni_warning_count=1), migration)

    def test_legacy_fixture_scope(self):
        self.assertIn("js.execute(old)", JAVA_FIXTURE)
        self.assertIn("js.compile(source", JAVA_FIXTURE)
        self.assertEqual(OLD_JS, 'JSON.parse(\'{"n":40}\').n + 2')


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "--self-test":
        unittest.main(argv=[sys.argv[0]])
    elif mode == "prepare-native":
        prepare_native(*map(Path, args))
    elif mode == "prepare":
        prepare(*map(Path, args))
    elif mode == "verify":
        verify_hybrid(*map(Path, args))
    else:
        raise SystemExit("Unknown Experiment 12.1 mode")
