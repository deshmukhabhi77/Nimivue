#!/usr/bin/env python3
"""Diagnostic only. This never changes the original all-export ABI gate."""
import json
import pathlib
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


def consumer_audit(work, evidence):
    tool = SDK / "ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin"
    root = work / "consumer-audit"
    root.mkdir()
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
        result["libraries"] = [{"library": name, "sha256": hash_file(path),
                                "needed": dynamic(tool, path)["needed"],
                                "import_count": len(imports[name])}
                               for name, path in sorted(old.items())]
        abi = json.loads((evidence / "CANDIDATE-ABI-16K.json").read_text())
        for row in abi["libraries"]:
            name = row["library"]
            missing = row.get("missing_exports")
            if missing is None:
                raise ValueError("Missing ABI comparison evidence")
            if row["original_sha256"] != hash_file(old[name]):
                raise ValueError("Original provider identity mismatch")
            for symbol in missing:
                consumers = sorted(n for n, syms in imports.items()
                                   if n != name and symbol in syms)
                result["findings"].append({"provider": name, "missing": symbol,
                                           "static_consumers": consumers,
                                           "jni_export": symbol.startswith(("Java_", "JNI_"))})
        result["status"] = "complete_review_required"
    finally:
        dump(evidence / "ORIGINAL-NATIVE-CONSUMER-AUDIT.json", result)
    print("Audited 23 original native libraries; no export gate waived.")


def readiness(evidence):
    abi_path = evidence / "CANDIDATE-ABI-16K.json"
    scan_path = evidence / "SOURCE-SECURITY-REVIEW.json"
    abi, scan = (json.loads(p.read_text()) for p in (abi_path, scan_path))
    if not abi["libraries"] or not all(row["passed"] for row in abi["libraries"]):
        raise ValueError("Original strict ABI or ELF gate not passed")
    if scan["status"] != "completed_review_required" or any(row.get("advisories") for row in scan["sources"]):
        raise ValueError("Source advisory review not passed")
    if (evidence / "QUICKJS-ENGINE-COMPATIBILITY.json").is_file():
        q = json.loads((evidence / "QUICKJS-ENGINE-COMPATIBILITY.json").read_text())
        if not q["legacy_bytecode_fixture_compatible"]:
            raise ValueError("Legacy QuickJS bytecode migration requires review")
    if (evidence / "QUICKJS-HOST-JNI.json").is_file():
        q = json.loads((evidence / "QUICKJS-HOST-JNI.json").read_text())
        if not q.get("behavioral_assertions_passed") or not q.get("jni_diagnostics_clean"):
            raise ValueError("QuickJS host behavior or JNI diagnostics require review")
    dump(evidence / "INTEGRATION-READINESS.json", {
        "isolated_gates_passed": True, "release_approved": False, "apk_integration_performed": False,
        "libraries": {row["library"]: row["candidate_sha256"] for row in abi["libraries"]},
        "abi_evidence_sha256": hash_file(abi_path),
        "source_scan_evidence_sha256": hash_file(scan_path),
        "remaining": ["Joint native and APK compatibility", "Full source and license clearance",
                      "Android device testing", "Reproduce audited source build in integration job"]})


if __name__ == "__main__":
    if sys.argv[1] == "readiness":
        readiness(pathlib.Path(sys.argv[2]))
    else:
        consumer_audit(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
