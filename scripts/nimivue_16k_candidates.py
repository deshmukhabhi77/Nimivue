#!/usr/bin/env python3
"""Isolated ARM64 source candidates for the six 4 KiB ELF failures.

No AAR replacement, signing or APK publication. An ABI/alignment pass is not
runtime or license clearance. Keep every original AAR pinned by its exact hash.
"""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import zipfile

from nimivue_elf_alignment import inspect_elf
from nimivue_native_integration import symbols, dynamic
from nimivue_resilient_download import ensure_verified_file
from nimivue_osv_audit import request_batch

HERE = pathlib.Path(__file__).resolve().parent
CENTRAL = "https://repo.maven.apache.org/maven2/"
JITPACK = "https://www.jitpack.io/"
INPUTS = {
    "archive": ("me.zhanghai.android.libarchive:library:1.1.4", 3161619,
                "3114a48941b832c153da2bbe5005f587b1db31b2600810c159ed2a90d5bcdb62", CENTRAL,
                {"libarchive-jni.so": "c7fb053fa75c6b051d9bfd642ca84fe536327eb988fcf6e11c48749e5e8fbdf0"}),
    "quickjs": ("app.cash.quickjs:quickjs-android:0.9.2", 1505720,
                "b20a0addc8dd091b22f16c730000204030734231678d2b88538be0ac579510e2", CENTRAL,
                {"libquickjs.so": "b1cbb6a134d9def33e234bfc019c4c83df853435017ab5d0f066a65cb0ab8713"}),
    "image": ("com.github.tachiyomiorg:image-decoder:41c059e540", 10166740,
              "6f23dd19720fef03523a57e3e290d3037d365e463a5277346a902ce549ab9c89", JITPACK,
              {"libimagedecoder.so": "7adecfe1b881254b59c209917460c96e751ede194f50e7fa6a60fa350f86adbf"}),
    "sqlite": ("com.github.requery:sqlite-android:3.45.0", 3580790,
               "f6e28cf57ba3420ed729d82e96628ead8e91933d46c14290e320a70af0c7862a", JITPACK,
               {"libsqlite3x.so": "7ca96f30b9a8147f42e4a7c83b10faecb3e2a85592f075d3994af6864d6241da"}),
    "ffmpegkit": ("com.github.jmir1:ffmpeg-kit:1.18", 47153031,
                  "f3cfbd97f85ba25bcd6c594227d10df612f69ad4499576b65a4aa01190be21d9", JITPACK,
                  {"libffmpegkit.so": "f51477d37e278c9d57a91ef0f7b7ff7ae32bf74c83dbc692977865fbfd8b1938",
                   "libffmpegkit_abidetect.so": "80afe8bbab474ca7d03b1fb108ae572fb4a773bf9aa141060d1fc7478caee9a8"}),
}
SOURCES = {
    "archive": ("https://github.com/zhanghai/libarchive-android.git", "7e26bae26b038eb074f64778feed40269cdc6c48"),
    "quickjs": ("https://github.com/cashapp/zipline.git", "a738129cc4aa99206c00ae49e9c5b15cb58ad880"),
    "image": ("https://github.com/tachiyomiorg/image-decoder.git", "41c059e5405c1d982c937767707270ee96c32614"),
    "sqlite": ("https://github.com/requery/sqlite-android.git", "12e9161c9c6a989922981d0ea4defd9ca1defb30"),
    "ffmpegkit": ("https://github.com/jmir1/ffmpeg-kit.git", "0f1bfb5d9ca2711e723406b25f0aa6a0c1500826"),
    "cpu_features": ("https://github.com/google/cpu_features.git", "936b9ab5515dead115606559502e3864958f7f6e"),
    "lcms2": ("https://github.com/mm2/Little-CMS.git", "453bafeb85b4ef96498866b7a8eadcc74dff9223"),
    "libheif": ("https://github.com/strukturag/libheif.git", "5fb52b6134d5e034b51637a86c6e8a7418b35df1"),
    "libjpeg-turbo": ("https://github.com/libjpeg-turbo/libjpeg-turbo.git", "fd93d98a959ac3700e2da07310a44867c9c46f03"),
    "libjxl": ("https://github.com/libjxl/libjxl.git", "19bcd827dbf44bdc7ef30af8925696a5b82dcdf2"),
    "libpng": ("https://github.com/pnggroup/libpng.git", "35d9f5ea523cb4f9d677af4705e00ddd185ed10e"),
    "libwebp": ("https://github.com/webmproject/libwebp.git", "ca332209cb5567c9b249c86788cb2dbf8847e760"),
    "libde265": ("https://github.com/strukturag/libde265.git", "b578ae56eb2eb257e19158282c2af9d552565c1c"),
    "dav1d": ("https://github.com/videolan/dav1d.git", "bb645893f374ab694b10a79f1205a728e010f2c9"),
}
SQLITE_URL = "https://www.sqlite.org/2026/sqlite-amalgamation-3550000.zip"
SQLITE_SHA3 = "d1ae05ff834bde94ce8d795034d3727ea12fae09711b96703539ba580b824214"
SDK = pathlib.Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or "/nonexistent")
NDK = SDK / "ndk/28.2.13676358"
CMAKE = SDK / "cmake/3.22.1/bin/cmake"


def run(*args, cwd=None, env=None, capture=False):
    command = [str(x) for x in args]
    print("+", " ".join(command), flush=True)
    return subprocess.run(command, cwd=cwd, env=env, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def hash_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def record_checkout(name, src, evidence):
    url = run("git", "-C", src, "remote", "get-url", "origin", capture=True).strip()
    sha = run("git", "-C", src, "rev-parse", "HEAD", capture=True).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Unrecognized source commit")
    if not url.startswith("https://"):
        raise ValueError("Non-HTTPS source URL")
    with (evidence / "SOURCE-REVISIONS.tsv").open("a") as f:
        f.write(f"{name}\t{url}\t{sha}\n")
    # Hash available source notice/license files without claiming full compliance.
    for p in sorted(src.iterdir()):
        if p.is_file() and not p.is_symlink() and re.match(r"^(LICENSE|LICENCE|COPYING|NOTICE|COPYRIGHT|PATENTS)([._-].*|$)", p.name, re.I):
            with (evidence / "SOURCE-LICENSE-HASHES.tsv").open("a") as f:
                f.write(f"{name}\t{p.name}\t{hash_file(p)}\n")


def checkout(name, root, evidence, submodules=False):
    url, sha = SOURCES[name]
    src = root / name
    src.mkdir(parents=True)
    run("git", "-C", src, "init", "-q")
    run("git", "-C", src, "remote", "add", "origin", url)
    run("git", "-C", src, "-c", "protocol.file.allow=never", "fetch", "--depth=1", "origin", sha)
    run("git", "-C", src, "checkout", "--detach", "FETCH_HEAD")
    if run("git", "-C", src, "rev-parse", "HEAD", capture=True).strip() != sha:
        raise ValueError("Unexpected source revision: " + name)
    record_checkout(name, src, evidence)
    if submodules:
        run("git", "-C", src, "-c", "protocol.file.allow=never", "-c", "protocol.ext.allow=never",
            "submodule", "update", "--init", "--recursive", "--depth", "1")
        status = run("git", "-C", src, "submodule", "status", "--recursive", capture=True)
        (evidence / (name + "-SUBMODULES.txt")).write_text(status)
        for line in status.splitlines():
            if not line.startswith(" "):
                raise ValueError("Unverified submodule checkout")
            commit, rel, *_ = line.strip().split(maxsplit=2)
            child = src / rel
            if run("git", "-C", child, "rev-parse", "HEAD", capture=True).strip() != commit:
                raise ValueError("Submodule revision mismatch")
            record_checkout(name + "/" + rel, child, evidence)
    return src


def original(kind, work, evidence):
    coordinate, size, sha, repo, libs = INPUTS[kind]
    group, artifact, version = coordinate.split(":")
    filename = artifact + "-" + version + ".aar"
    urls = [repo + group.replace(".", "/") + "/" + artifact + "/" + version + "/" + filename]
    if kind == "ffmpegkit":
        urls.insert(0, "https://github.com/jmir1/ffmpeg-kit/releases/download/1.18/aniyomi-ffmpeg-kit-1.18.aar")
    work.mkdir(parents=True, exist_ok=True)
    evidence.mkdir(parents=True, exist_ok=True)
    aar = work / filename
    ensure_verified_file(aar, sha, size, urls, exact_size=size)
    orig = work / "original"
    orig.mkdir(exist_ok=True)
    with zipfile.ZipFile(aar) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate original AAR entries")
        for lib, expected in libs.items():
            data = z.read("jni/arm64-v8a/" + lib)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("Original native byte mismatch: " + lib)
            (orig / lib).write_bytes(data)
    dump(evidence / "ORIGINAL.json", {"coordinate": coordinate, "aar_sha256": sha, "native_sha256": libs})
    return orig


def cmake(src, build, target, *extra, ndk=NDK):
    run(CMAKE, "-S", src, "-B", build, "-G", "Ninja",
        "-DCMAKE_TOOLCHAIN_FILE=" + str(ndk / "build/cmake/android.toolchain.cmake"),
        "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-21",
        "-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_SHARED_LINKER_FLAGS=-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384",
        "-DCMAKE_POSITION_INDEPENDENT_CODE=ON", *extra)
    run(CMAKE, "--build", build, "--target", target, "--parallel", "2")


def unique_output(build, name, stage):
    files = [p for p in build.rglob(name) if p.is_file() and not p.is_symlink()]
    if len(files) != 1:
        raise ValueError("Expected exactly one candidate " + name + "; found " + str(files))
    dest = stage / name
    dest.write_bytes(files[0].read_bytes())
    return dest


def source_build(kind, work, evidence):
    root = work / "src"
    stage = work / "candidate"
    stage.mkdir(parents=True, exist_ok=True)
    build = work / "build"
    if kind == "ffmpegkit":
        env = dict(os.environ, NIMIVUE_BUILD_FFMPEGKIT_WRAPPERS="1")
        env.pop("NIMIVUE_BUILD_MPV", None)
        run("bash", HERE / "nimivue_ffmpeg_716_probe.sh", evidence / "ffmpeg", stage, env=env)
        return
    src = checkout(kind, root, evidence, submodules=(kind == "archive"))
    if kind == "archive":
        cmake(src / "library", build, "archive-jni", "-DANDROID_STL=none")
        unique_output(build, "libarchive-jni.so", stage)
    elif kind == "quickjs":
        version = (src / "quickjs/common/native/quickjs/VERSION").read_text().strip()
        if version != "2021-03-27":
            raise ValueError("Unexpected embedded QuickJS source version")
        flags = '-fstrict-aliasing -g0 -Os -fomit-frame-pointer -DNDEBUG -fvisibility=hidden -DCONFIG_VERSION=\\"' + version + '\\"'
        cmake(src / "quickjs/android", build, "quickjs",
              "-DANDROID_STL=c++_static", "-DCMAKE_C_FLAGS=" + flags, "-DCMAKE_CXX_FLAGS=" + flags)
        unique_output(build, "libquickjs.so", stage)
    elif kind == "image":
        names = ("lcms2", "libheif", "libjpeg-turbo", "libjxl", "libpng", "libwebp", "libde265", "dav1d")
        deps = {n: checkout(n, root, evidence, submodules=(n == "libjxl")) for n in names}
        # FETCHCONTENT_SOURCE_DIR overrides deliberately avoid upstream's mutable tags
        # and permissive patch commands. Apply the two reviewed recipe changes explicitly.
        patch = src / "library/src/main/cpp/lcms/lcms2.12.patch"
        run("git", "-C", deps["lcms2"], "apply", "--check", patch)
        run("git", "-C", deps["lcms2"], "apply", patch)
        target = deps["libheif"] / "gdk-pixbuf/CMakeLists.txt"
        if not target.is_file():
            raise ValueError("Unexpected libheif gdk-pixbuf recipe")
        target.write_text("\n")
        for name in ("lcms2", "libheif"):
            (evidence / (name + "-BUILD-PATCH.txt")).write_text(
                run("git", "-C", deps[name], "diff", "--binary", capture=True))
        opts = ["-DFETCHCONTENT_SOURCE_DIR_" + n.upper() + "=" + str(p) for n, p in deps.items()]
        cmake(src / "library/src/main/cpp", build, "imagedecoder",
              "-DANDROID_STL=c++_static", "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
              "-DWITH_JPEG=ON", "-DWITH_PNG=ON", "-DWITH_WEBP=ON",
              "-DWITH_HEIF=ON", "-DWITH_AVIF=ON", "-DWITH_JXL=ON", *opts)
        unique_output(build, "libimagedecoder.so", stage)
    elif kind == "sqlite":
        archive = work / "sqlite.zip"
        run("curl", "--fail", "--location", "--proto", "=https", "--proto-redir", "=https",
            "--retry", "5", "--retry-all-errors", "--max-time", "120", "--max-filesize", "20000000",
            "--output", archive, SQLITE_URL)
        if hashlib.sha3_256(archive.read_bytes()).hexdigest() != SQLITE_SHA3:
            raise ValueError("Official SQLite archive SHA3-256 mismatch")
        jni = src / "sqlite-android/src/main/jni"
        with zipfile.ZipFile(archive) as z:
            for filename in ("sqlite3.c", "sqlite3.h", "sqlite3ext.h"):
                (jni / "sqlite" / filename).write_bytes(z.read("sqlite-amalgamation-3550000/" + filename))
        dump(evidence / "SQLITE-SOURCE.json", {"version": "3.55.0", "url": SQLITE_URL, "sha3_256": SQLITE_SHA3,
                                             "source_sha256": hash_file(jni / "sqlite/sqlite3.c"),
                                             "license": "SQLite public domain dedication; wrapper license review remains open"})
        run(NDK / "ndk-build", "NDK_PROJECT_PATH=" + str(src), "APP_BUILD_SCRIPT=" + str(jni / "Android.mk"),
            "NDK_APPLICATION_MK=" + str(jni / "Application.mk"), "APP_ABI=arm64-v8a", "APP_PLATFORM=android-21",
            "NDK_OUT=" + str(build / "obj"), "NDK_LIBS_OUT=" + str(build / "libs"),
            "APP_LDFLAGS=-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384", "-j2")
        (stage / "libsqlite3x.so").write_bytes((build / "libs/arm64-v8a/libsqlite3x.so").read_bytes())
    else:
        raise ValueError("Unknown source build")


def ffmpeg_wrappers(ffmpeg_source, ffmpeg_build, prefix, work, evidence, ndk, stage):
    # Original wrapper recipe and CPU-feature implementation, not stubs.
    src = checkout("ffmpegkit", work, evidence)
    cpu = checkout("cpu_features", work, evidence)
    cpu_build = work / "cpu-build"
    cmake(cpu, cpu_build, "ndk_compat", "-DBUILD_TESTING=OFF", "-DBUILD_SHARED_LIBS=OFF", ndk=ndk)
    static = list(cpu_build.rglob("libndk_compat.a"))
    if len(static) != 1:
        raise ValueError("Expected exactly one CPU compatibility archive")
    cpp = src / "android/ffmpeg-kit-android-lib/src/main/cpp"
    cc = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android21-clang"
    flags = ["-shared", "-fPIC", "-O2", "-DFFMPEG_KIT_ARM64_V8A", "-DFFMPEG_KIT_LTS",
             "-I" + str(ffmpeg_build), "-I" + str(ffmpeg_source), "-I" + str(prefix / "include"),
             "-I" + str(cpu / "ndk_compat"), "-I" + str(cpp),
             "-Wl,--no-undefined", "-Wl,-z,max-page-size=16384", "-Wl,-z,common-page-size=16384"]
    stage.mkdir(parents=True, exist_ok=True)
    abilib = "libffmpegkit_abidetect.so"
    run(cc, *flags, "-Wl,-soname," + abilib, cpp / "ffmpegkit_abidetect.c",
        static[0], "-llog", "-lz", "-landroid", "-ldl", "-o", stage / abilib)
    sources = ("ffmpegkit.c", "ffprobekit.c", "ffmpegkit_exception.c", "fftools_cmdutils.c",
               "fftools_ffmpeg.c", "fftools_ffprobe.c", "fftools_ffmpeg_mux.c",
               "fftools_ffmpeg_mux_init.c", "fftools_ffmpeg_demux.c", "fftools_ffmpeg_opt.c",
               "fftools_opt_common.c", "fftools_ffmpeg_hw.c", "fftools_ffmpeg_filter.c",
               "fftools_objpool.c", "fftools_sync_queue.c", "fftools_thread_queue.c")
    library = "libffmpegkit.so"
    run(cc, *flags, "-Wl,-soname," + library, *(cpp / f for f in sources),
        "-L" + str(prefix / "lib"), "-lavfilter", "-lavformat", "-lavcodec", "-lavutil",
        "-lswresample", "-lavdevice", "-lswscale", "-llog", "-lz", "-landroid", "-ldl", "-lm",
        "-o", stage / library)


def verify(kind, work, evidence):
    # Every prior defined dynamic export remains required for this isolated
    # trial, including JNI and versioned native APIs. Review differences rather
    # than suppressing them. This does not replace the later joint APK gate.
    ndk = SDK / "ndk/27.2.12479018" if kind == "ffmpegkit" else NDK
    tool = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    rows = []
    for name in INPUTS[kind][-1]:
        old, new = work / "original" / name, work / "candidate" / name
        row = {"library": name, "passed": False}
        try:
            old_exports, new_exports = symbols(tool, old, True), symbols(tool, new, True)
            before, after = dynamic(tool, old), dynamic(tool, new)
            segments = inspect_elf(new.read_bytes())
            missing = sorted(old_exports - new_exports)
            new_needed = sorted(set(after["needed"]) - set(before["needed"]))
            row.update(original_sha256=hash_file(old), candidate_sha256=hash_file(new),
                       prior_export_count=len(old_exports), missing_exports=missing,
                       old_dynamic=before, new_dynamic=after, new_needed=new_needed, segments=segments)
            row["passed"] = bool(old_exports and before["soname"] == after["soname"] and
                                 not missing and not new_needed and all(s["passed"] for s in segments))
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            row["error"] = str(exc)
        rows.append(row)
    dump(evidence / "CANDIDATE-ABI-16K.json",
         {"scope": "Isolated ABI and ELF trial; no APK replacement or security clearance", "libraries": rows})
    if not all(row["passed"] for row in rows):
        raise SystemExit("Candidate ABI or ELF gate failed; inspect exact report.")
    print("All isolated candidate ELF and export checks passed:", kind)


def source_review(evidence):
    rows = []
    paths = [evidence / "SOURCE-REVISIONS.tsv", evidence / "ffmpeg/SOURCE-REVISIONS.tsv"]
    for p in paths:
        if p.is_file():
            for line in p.read_text().splitlines():
                name, url, commit = line.split("\t")
                rows.append({"name": name, "url": url, "commit": commit})
    # Existing FFmpeg build's separate pin list.
    p = evidence / "ffmpeg/SOURCE-REVISIONS.txt"
    if p.is_file():
        for line in p.read_text().splitlines():
            parts = line.split(maxsplit=1)
            if len(parts) == 2 and re.fullmatch(r"[0-9a-f]{40}", parts[0]) and parts[1].startswith("https://"):
                rows.append({"name": parts[1], "url": parts[1], "commit": parts[0]})
    result = {"production_approved": False, "status": "incomplete", "sources": rows,
              "scope": "Commit-based OSV discovery; static/transitive licenses, archive-only versions, source recovery and runtime review remain open."}
    try:
        if not rows:
            raise ValueError("No source checkout evidence")
        for row in rows:
            pending = {"commit": row["commit"]}
            seen = set()
            findings = set()
            for _ in range(50):
                response = request_batch([pending]).get("results")
                if not isinstance(response, list) or len(response) != 1:
                    raise ValueError("Incomplete source advisory response")
                obj = response[0]
                for vuln in obj.get("vulns", []):
                    findings.add(vuln["id"])
                token = obj.get("next_page_token")
                if not token:
                    break
                if token in seen:
                    raise ValueError("Repeated advisory page token")
                seen.add(token)
                pending = dict(pending, page_token=token)
            else:
                raise ValueError("Advisory pagination limit")
            row["advisories"] = sorted(findings)
        result["status"] = "completed_review_required"
    finally:
        dump(evidence / "SOURCE-SECURITY-REVIEW.json", result)
    if any(row.get("advisories") for row in rows):
        raise SystemExit("Known source findings remain; candidate must not be distributed.")


def main():
    mode, *args = sys.argv[1:]
    if mode == "ffmpeg-wrappers":
        ffmpeg_wrappers(*map(pathlib.Path, args))
    elif mode == "review":
        source_review(pathlib.Path(args[0]))
    elif mode == "self-test":
        assert set(INPUTS) == {"archive", "quickjs", "image", "sqlite", "ffmpegkit"}
        assert sum(len(x[-1]) for x in INPUTS.values()) == 6
        assert all(re.fullmatch(r"[0-9a-f]{40}", sha) and url.startswith("https://")
                   for url, sha in SOURCES.values())
        assert all(re.fullmatch(r"[0-9a-f]{64}", v) for _,_,sha,_,libs in INPUTS.values()
                   for v in [sha, *libs.values()])
        print("Reviewed candidate input pins and six target libraries verified.")
    else:
        kind, work, evidence = args[0], pathlib.Path(args[1]), pathlib.Path(args[2])
        if mode == "original":
            original(kind, work, evidence)
        elif mode == "build":
            source_build(kind, work, evidence)
        elif mode == "verify":
            verify(kind, work, evidence)
        else:
            raise ValueError("Unknown mode")


if __name__ == "__main__":
    main()
