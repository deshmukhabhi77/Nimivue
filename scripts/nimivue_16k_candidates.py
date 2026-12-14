#!/usr/bin/env python3
"""Isolated ARM64 source candidates for the six 4 KiB ELF failures.

No AAR replacement, signing or APK publication. An ABI/alignment pass is not
runtime or license clearance. Keep every original AAR pinned by its exact hash.
"""
import hashlib
import datetime
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

from nimivue_elf_alignment import inspect_elf
from nimivue_native_integration import symbols, dynamic
from nimivue_resilient_download import ensure_verified_file, maven_artifact_urls
from nimivue_osv_audit import request_batch
from nimivue_native_backports import checked_file, edit_exact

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
    "quickjs-engine": ("https://github.com/bellard/quickjs.git", "1febd3c32a91a246a452428b33020a4a5ebc2c21"),
    "image": ("https://github.com/tachiyomiorg/image-decoder.git", "41c059e5405c1d982c937767707270ee96c32614"),
    "sqlite": ("https://github.com/requery/sqlite-android.git", "12e9161c9c6a989922981d0ea4defd9ca1defb30"),
    "ffmpegkit": ("https://github.com/jmir1/ffmpeg-kit.git", "0f1bfb5d9ca2711e723406b25f0aa6a0c1500826"),
    "cpu_features": ("https://github.com/google/cpu_features.git", "936b9ab5515dead115606559502e3864958f7f6e"),
    "lcms2": ("https://github.com/mm2/Little-CMS.git", "7717fce0d85447ef3b2df0cca2e99207c15eeecd"),
    "libheif": ("https://github.com/strukturag/libheif.git", "12a259a5882dd99d45ec5fc77e296a3b620d1e2e"),
    "libjpeg-turbo": ("https://github.com/libjpeg-turbo/libjpeg-turbo.git", "7b4993786d856cbccabfc0ed2f923ba000e326cc"),
    "libjxl": ("https://github.com/libjxl/libjxl.git", "5a7da83447212fe4900fc29ce97430b881caa67e"),
    "libpng": ("https://github.com/pnggroup/libpng.git", "cd952f49f95bb27154ae77dbb103032d95f6e580"),
    "libwebp": ("https://github.com/webmproject/libwebp.git", "4fa21912338357f89e4fd51cf2368325b59e9bd9"),
    "libde265": ("https://github.com/strukturag/libde265.git", "ba62bf4cfb3242f3bf0a45617ff09e35236e4d82"),
    "dav1d": ("https://github.com/videolan/dav1d.git", "6c7bee685677fd997a431302be4fea8ea4017606"),
    "zlib": ("https://github.com/madler/zlib.git", "99623ef7097352da7993ba614161fd6a311e046e"),
}
# Explicit reviewed changes to pinned upstream gitlinks. Never silently
# replace a different source or record the old commit as the effective input.
SUBMODULE_UPDATES = {
    "archive": {
        "library/src/main/jni/external/mbedtls": (
            "068ff080b369adfac81509f9b57b2afabaf82dc5",
            "https://github.com/Mbed-TLS/mbedtls.git",
            "82e69999f91126589a28b70dd75b69fbcabe2711"),
    },
    "libjxl": {
        "third_party/lcms": (
            "5176347635785e53ee5cee92328f76fda766ecc6",
            "https://github.com/mm2/Little-CMS.git",
            "7717fce0d85447ef3b2df0cca2e99207c15eeecd"),
        "third_party/libpng": (
            "872555f4ba910252783af1507f9e7fe1653be252",
            "https://github.com/pnggroup/libpng.git",
            "cd952f49f95bb27154ae77dbb103032d95f6e580"),
        "third_party/zlib": (
            "51b7f2abdade71cd9bb0e7a373ef2610ec6f9daf",
            "https://github.com/madler/zlib.git",
            "99623ef7097352da7993ba614161fd6a311e046e"),
    },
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
        before = run("git", "-C", src, "submodule", "status", "--recursive", capture=True)
        if any(not line.startswith(" ") for line in before.splitlines()):
            raise ValueError("Upstream gitlinks did not resolve exactly")
        updates = SUBMODULE_UPDATES.get(name, {})
        for rel, (expected_old, url, new) in updates.items():
            child = src / rel
            if run("git", "-C", child, "rev-parse", "HEAD", capture=True).strip() != expected_old:
                raise ValueError("Unexpected original submodule revision: " + rel)
            run("git", "-C", child, "remote", "set-url", "origin", url)
            run("git", "-C", child, "fetch", "--depth=1", "origin", new)
            run("git", "-C", child, "checkout", "--detach", "FETCH_HEAD")
            run("git", "-C", child, "submodule", "sync", "--recursive")
            run("git", "-C", child, "submodule", "update", "--init", "--recursive", "--depth", "1")
            if run("git", "-C", child, "rev-parse", "HEAD", capture=True).strip() != new:
                raise ValueError("Updated submodule revision mismatch")
        status = run("git", "-C", src, "submodule", "status", "--recursive", capture=True)
        (evidence / (name + "-ORIGINAL-SUBMODULES.txt")).write_text(before)
        (evidence / (name + "-SUBMODULES.txt")).write_text(status)
        dump(evidence / (name + "-REVIEWED-GITLINK-UPDATES.json"), updates)
        seen_updates = set()
        for line in status.splitlines():
            marker = line[0]
            commit, rel, *_ = line[1:].strip().split(maxsplit=2)
            child = src / rel
            if rel in updates:
                if marker != "+" or commit != updates[rel][2]:
                    raise ValueError("Unexpected updated gitlink: " + rel)
                seen_updates.add(rel)
            elif marker != " ":
                raise ValueError("Unverified submodule checkout: " + rel)
            if run("git", "-C", child, "rev-parse", "HEAD", capture=True).strip() != commit:
                raise ValueError("Submodule revision mismatch")
            record_checkout(name + "/" + rel, child, evidence)
        if seen_updates != set(updates):
            raise ValueError("Missing reviewed submodule updates")
    return src


def original(kind, work, evidence):
    coordinate, size, sha, repo, libs = INPUTS[kind]
    group, artifact, version = coordinate.split(":")
    filename = artifact + "-" + version + ".aar"
    urls = maven_artifact_urls(coordinate, repo)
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
    if kind == "ffmpegkit" and os.environ.get("NIMIVUE_EXP_1143") == "1":
        mpv = work / "aniyomi-mpv-lib-1.18.n.aar"
        ensure_verified_file(mpv, "a08c2d3345fb1f46f7ffe2f68999f244666de4a1ed1f90a0cef6c1c761a6d793",
                             14864948, ["https://github.com/aniyomiorg/aniyomi-mpv-lib/releases/download/1.17.n/aniyomi-mpv-lib-1.17.n.aar",
                                         JITPACK + "com/github/aniyomiorg/aniyomi-mpv-lib/1.18.n/aniyomi-mpv-lib-1.18.n.aar"],
                             exact_size=14864948)
        with zipfile.ZipFile(mpv) as z:
            if len(z.namelist()) != len(set(z.namelist())):
                raise ValueError("Duplicate MPV AAR entries")
            data = z.read("jni/arm64-v8a/libxml2.so")
        if hashlib.sha256(data).hexdigest() != "3973baa357f6d343b074ab26a4f0ef67ae9a1d19bbc374be71dd05e6a88363b0":
            raise ValueError("Original XML library hash mismatch")
        (orig / "libxml2.so").write_bytes(data)
        dump(evidence / "XML-ORIGINAL.json", {"aar_sha256": hash_file(mpv), "libxml2_sha256": hashlib.sha256(data).hexdigest()})
    return orig


def cmake(src, build, target, *extra, ndk=NDK, preflight=None):
    run(CMAKE, "-S", src, "-B", build, "-G", "Ninja",
        "-DCMAKE_TOOLCHAIN_FILE=" + str(ndk / "build/cmake/android.toolchain.cmake"),
        "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-21",
        "-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_SHARED_LINKER_FLAGS=-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384",
        "-DCMAKE_POSITION_INDEPENDENT_CODE=ON", *extra)
    if preflight is not None:
        preflight(build)
    run(CMAKE, "--build", build, "--target", target, "--parallel", "2")


def unique_output(build, name, stage):
    files = [p for p in build.rglob(name) if p.is_file() and not p.is_symlink()]
    if len(files) != 1:
        raise ValueError("Expected exactly one candidate " + name + "; found " + str(files))
    dest = stage / name
    dest.write_bytes(files[0].read_bytes())
    return dest


def build_dav1d(src, build, prefix, evidence):
    # Build directly: the old FetchContent recipe resolves an empty relative
    # binary directory with source overrides. Never rely on an implicit cwd.
    build.mkdir(parents=True)
    tool = NDK / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    cross = evidence / "DAV1D-ANDROID-CROSS.ini"
    cross.write_text("[binaries]\n"
                     f"c = '{tool / 'aarch64-linux-android21-clang'}'\n"
                     f"cpp = '{tool / 'aarch64-linux-android21-clang++'}'\n"
                     f"ar = '{tool / 'llvm-ar'}'\n"
                     f"strip = '{tool / 'llvm-strip'}'\n"
                     "[properties]\nneeds_exe_wrapper = true\n"
                     "[host_machine]\nsystem = 'android'\ncpu_family = 'aarch64'\n"
                     "cpu = 'aarch64'\nendian = 'little'\n")
    run("meson", "setup", build, src, "--cross-file", cross, "--prefix", prefix,
        "--libdir", "lib", "--buildtype", "release", "--default-library", "static",
        "-Db_staticpic=true", "-Denable_tools=false", "-Denable_tests=false")
    run("meson", "compile", "-C", build, "-j", "2")
    run("meson", "install", "-C", build, "--no-rebuild")
    lib = prefix / "lib/libdav1d.a"
    if not lib.is_file() or not (prefix / "include/dav1d/dav1d.h").is_file():
        raise ValueError("Pinned dav1d cross-build did not install archive and headers")
    dump(evidence / "DAV1D-BUILD.json", {"archive_sha256": hash_file(lib),
        "source_commit": SOURCES["dav1d"][1], "abi": "arm64-v8a"})


def build_modern_image(src, root, build, stage, evidence, work):
    names = ("lcms2", "libheif", "libjpeg-turbo", "libjxl", "libpng",
             "libwebp", "libde265", "dav1d", "zlib")
    deps = {n: checkout(n, root, evidence, submodules=(n == "libjxl")) for n in names}
    cpp = src / "library/src/main/cpp"
    prefix = work / "image-static-prefix"
    prefix.mkdir()
    build_dav1d(deps["dav1d"], work / "dav1d-build", prefix, evidence)
    jpegbuild = work / "jpeg-build"
    cmake(deps["libjpeg-turbo"], jpegbuild, "jpeg-static",
          "-DANDROID_STL=none", "-DCMAKE_INSTALL_PREFIX=" + str(prefix),
          "-DCMAKE_INSTALL_LIBDIR=lib", "-DENABLE_SHARED=OFF", "-DENABLE_STATIC=ON",
          "-DWITH_JPEG8=ON", "-DWITH_TURBOJPEG=OFF", "-DREQUIRE_SIMD=ON",
          "-DWITH_TOOLS=OFF", "-DWITH_TESTS=OFF")
    run(CMAKE, "--install", jpegbuild)
    for rel in ("lib/libjpeg.a", "include/jpeglib.h", "include/jconfig.h"):
        if not (prefix / rel).is_file():
            raise ValueError("Standalone JPEG build output missing: " + rel)
    dump(evidence / "JPEG-STATIC-BUILD.json", {
        "source_commit": SOURCES["libjpeg-turbo"][1],
        "archive_sha256": hash_file(prefix / "lib/libjpeg.a"),
        "jconfig_sha256": hash_file(prefix / "include/jconfig.h"),
        "jpeg8": True, "simd_required": True, "abi": "arm64-v8a"})
    checked_file(cpp, "libjpeg-turbo/CMakeLists.txt", "abaa00fd2a987e8f024cc1791dc44b3af476ac6b",
                 lambda _: """if(NOT EXISTS "${NIMIVUE_JPEG_ARCHIVE}" OR NOT EXISTS "${NIMIVUE_JPEG_INCLUDE}/jpeglib.h")
  message(FATAL_ERROR "Reviewed standalone JPEG build missing")
endif()
add_library(nimivue_jpeg STATIC IMPORTED)
set_target_properties(nimivue_jpeg PROPERTIES
  IMPORTED_LOCATION "${NIMIVUE_JPEG_ARCHIVE}"
  INTERFACE_INCLUDE_DIRECTORIES "${NIMIVUE_JPEG_INCLUDE}")
target_link_libraries(imagedecoder nimivue_jpeg)
""")
    zbuild = work / "zlib-build"
    cmake(deps["zlib"], zbuild, "zlibstatic",
          "-DANDROID_STL=none", "-DCMAKE_INSTALL_PREFIX=" + str(prefix),
          "-DCMAKE_INSTALL_LIBDIR=lib", "-DZLIB_BUILD_SHARED=OFF",
          "-DZLIB_BUILD_STATIC=ON", "-DZLIB_BUILD_TESTING=OFF")
    run(CMAKE, "--install", zbuild)
    dbuild = work / "libde265-build"
    cmake(deps["libde265"], dbuild, "all", "-DANDROID_STL=c++_static",
          "-DCMAKE_INSTALL_PREFIX=" + str(prefix), "-DCMAKE_INSTALL_LIBDIR=lib",
          "-DBUILD_SHARED_LIBS=OFF", "-DENABLE_SDL=OFF", "-DENABLE_ENCODER=OFF",
          "-DENABLE_DECODER=ON")
    run(CMAKE, "--install", dbuild)
    for rel in ("lib/libdav1d.a", "lib/libde265.a", "lib/libz.a",
                "include/dav1d/dav1d.h", "include/libde265/de265.h", "include/zlib.h"):
        if not (prefix / rel).is_file():
            raise ValueError("Cross-built image input missing: " + rel)
    # The original LCMS patch was required before upstream supplied CMake.
    # Its replacement uses the maintained upstream static CMake target.
    checked_file(cpp, "lcms/CMakeLists.txt", "0d49d0d82ca0b91344a35af0748aa764c4978703",
                 lambda text: edit_exact(text, "  PATCH_COMMAND   git apply ${CMAKE_CURRENT_LIST_DIR}/lcms2.12.patch || true\n", ""))
    # Replace only the libheif build recipe, retaining HEVC and AV1 decoding.
    # Explicit paths prevent host pkg-config or platform zlib from supplying
    # the newly selected libraries. No new plugin loader or encoder enabled.
    heif_recipe = '''FetchContent_Declare(libheif
  GIT_REPOSITORY https://github.com/strukturag/libheif.git
  GIT_TAG 12a259a5882dd99d45ec5fc77e296a3b620d1e2e
  BINARY_DIR "${CMAKE_CURRENT_BINARY_DIR}/build"
  SUBBUILD_DIR "${CMAKE_CURRENT_BINARY_DIR}/subbuild"
)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(WITH_EXAMPLES OFF CACHE BOOL "" FORCE)
set(BUILD_TESTING OFF CACHE BOOL "" FORCE)
set(BUILD_DOCUMENTATION OFF CACHE BOOL "" FORCE)
set(WITH_GDK_PIXBUF OFF CACHE BOOL "" FORCE)
set(ENABLE_PLUGIN_LOADING OFF CACHE BOOL "" FORCE)
set(WITH_LIBDE265 ON CACHE BOOL "" FORCE)
set(WITH_LIBDE265_PLUGIN OFF CACHE BOOL "" FORCE)
set(WITH_DAV1D ON CACHE BOOL "" FORCE)
set(WITH_DAV1D_PLUGIN OFF CACHE BOOL "" FORCE)
set(WITH_X265 OFF CACHE BOOL "" FORCE)
set(WITH_X264 OFF CACHE BOOL "" FORCE)
set(WITH_OpenH264_DECODER OFF CACHE BOOL "" FORCE)
set(WITH_AOM_DECODER OFF CACHE BOOL "" FORCE)
set(WITH_AOM_ENCODER OFF CACHE BOOL "" FORCE)
set(WITH_LIBSHARPYUV OFF CACHE BOOL "" FORCE)
FetchContent_MakeAvailable(libheif)
if(NOT TARGET heif)
  message(FATAL_ERROR "Missing static libheif")
endif()
# CMake 3.22 leaves an explicit relative BINARY_DIR unchanged when a
# FETCHCONTENT_SOURCE_DIR override is used. The declaration above must use
# absolute paths so its exported binary directory names the configured tree.
# libheif 1.23.7 keeps its public source headers in libheif/api, but its
# build-interface target still advertises include/ paths. Its version header
# is generated below the libheif binary directory. Export both real trees to
# consumers; keep the complete split public API and the upstream C++ wrapper.
foreach(nimivue_heif_header IN ITEMS
    "${libheif_SOURCE_DIR}/libheif/api/libheif/heif.h"
    "${libheif_SOURCE_DIR}/libheif/api/libheif/heif_cxx.h"
    "${libheif_BINARY_DIR}/libheif/heif_version.h")
  if(NOT EXISTS "${nimivue_heif_header}")
    message(FATAL_ERROR "Pinned libheif public header missing: ${nimivue_heif_header}\n"
      "FetchContent source directory: ${libheif_SOURCE_DIR}\n"
      "FetchContent binary directory: ${libheif_BINARY_DIR}\n"
      "Decoder libheif binary directory: ${CMAKE_CURRENT_BINARY_DIR}")
  endif()
endforeach()
message(STATUS "Verified libheif public headers: source=${libheif_SOURCE_DIR}/libheif/api generated=${libheif_BINARY_DIR}")
target_include_directories(heif INTERFACE
  "$<BUILD_INTERFACE:${libheif_SOURCE_DIR}/libheif/api>"
  "$<BUILD_INTERFACE:${libheif_BINARY_DIR}>")
target_link_libraries(imagedecoder heif)
'''
    from nimivue_heif_public_abi import (prepare as prepare_heif,
                                         preflight as preflight_heif,
                                         verify as verify_heif)
    heif_tool = NDK / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    heif_link_options = prepare_heif(deps["libheif"], work, evidence, heif_tool,
                                     work / "original" / "libimagedecoder.so")
    checked_file(cpp, "libheif/CMakeLists.txt", "acaa5aaefb7c0b2cb641c1a78810b5467c51c0ed",
                 lambda _: heif_recipe + heif_link_options)
    # libpng uses the one verified cross-built zlib; avoid an extra platform
    # zlib dependency and duplicate bundled png/zlib targets in libjxl.
    checked_file(cpp, "libpng/CMakeLists.txt", "67316b54bd99a6ee7f1c6254bf07bc11cb3ec23a",
                 lambda text: edit_exact(text, "target_link_libraries(imagedecoder png_static z)",
                                             "target_link_libraries(imagedecoder png_static)"))
    from nimivue_jxl_public_abi import prepare as prepare_jxl, verify as verify_jxl
    jxl_tool = NDK / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    jxl_link_options = prepare_jxl(deps["libjxl"], work, evidence, jxl_tool,
                                   work / "original" / "libimagedecoder.so")
    checked_file(cpp, "libjxl/CMakeLists.txt", "6c4724d18cf1f731373df5253355155e8e7aee82",
                 lambda text: edit_exact(text, "  -Wl,--allow-multiple-definition\n", "") + jxl_link_options)
    # Freeze all source overrides and require the original six decoder flags.
    (evidence / "IMAGE-RECIPE-CORRECTIONS.patch").write_text(
        run("git", "-C", src, "diff", "--binary", capture=True))
    opts = ["-DFETCHCONTENT_SOURCE_DIR_" + n.upper() + "=" + str(p)
            for n, p in deps.items() if n not in {"dav1d", "libde265", "zlib", "libjpeg-turbo"}]
    def verify_decoder_configuration(build):
        preflight_heif(deps["libheif"], build, work, evidence, heif_tool)
        cache = (build / "CMakeCache.txt").read_text()
        for key in ("WITH_JPEG", "WITH_PNG", "WITH_WEBP", "WITH_HEIF", "WITH_AVIF", "WITH_JXL",
                    "WITH_LIBDE265", "WITH_DAV1D"):
            if not re.search(r"^" + key + r":BOOL=ON$", cache, re.M):
                raise ValueError("Required decoder setting missing: " + key)
        # Check compiled source presence, not just enabled CMake switches.
        ninja = (build / "build.ninja").read_text()
        for codec in ("decoder_jpeg.cpp", "decoder_png.cpp", "decoder_webp.cpp",
                      "decoder_heif.cpp", "decoder_jxl.cpp"):
            if codec not in ninja:
                raise ValueError("Required decoder compilation missing: " + codec)
        for name in ("libdav1d.a", "libde265.a", "libz.a", "libjpeg.a"):
            if str(prefix / "lib" / name) not in ninja:
                raise ValueError("Required reviewed static dependency missing: " + name)
        # Compile the real JNI wrapper and all decoder adapters first. This
        # exercises each selected upstream API and its transitive public
        # headers before spending time compiling the complete codec graph.
        # Ninja reuses these objects for the final shared-library build.
        adapter_sources = ("java_wrapper.cpp", "decoder_jpeg.cpp", "decoder_png.cpp",
                           "decoder_webp.cpp", "decoder_heif.cpp", "decoder_jxl.cpp")
        objects = ["CMakeFiles/imagedecoder.dir/" + name + ".o" for name in adapter_sources]
        run(CMAKE, "--build", build, "--target", *objects, "--parallel", "2")
        dump(evidence / "IMAGE-ADAPTER-PREFLIGHT.json", {
            "status": "passed", "abi": "arm64-v8a", "source_commit": SOURCES["image"][1],
            "compiled_sources": list(adapter_sources),
            "libheif_commit": SOURCES["libheif"][1],
            "libjxl_commit": SOURCES["libjxl"][1]})

    cmake(cpp, build, "imagedecoder", "-DANDROID_STL=c++_static",
          "-DCMAKE_CXX_STANDARD=20", "-DBUILD_SHARED_LIBS=OFF",
          "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
          "-DLCMS2_BUILD_SHARED=OFF", "-DLCMS2_BUILD_STATIC=ON",
          "-DLCMS2_BUILD_TESTS=OFF", "-DLCMS2_BUILD_TOOLS=OFF",
          "-DPNG_STATIC=ON", "-DJPEGXL_BUNDLE_LIBPNG=OFF",
          "-DNIMIVUE_JPEG_ARCHIVE=" + str(prefix / "lib/libjpeg.a"),
          "-DNIMIVUE_JPEG_INCLUDE=" + str(prefix / "include"),
          "-DJPEGXL_ENABLE_SKCMS=ON", "-DJPEGXL_ENABLE_TCMALLOC=OFF",
          "-DZLIB_LIBRARY=" + str(prefix / "lib/libz.a"),
          "-DZLIB_INCLUDE_DIR=" + str(prefix / "include"),
          "-DLIBDE265_LIBRARY=" + str(prefix / "lib/libde265.a"),
          "-DLIBDE265_INCLUDE_DIR=" + str(prefix / "include"),
          "-DDAV1D_LIBRARY=" + str(prefix / "lib/libdav1d.a"),
          "-DDAV1D_INCLUDE_DIR=" + str(prefix / "include"),
          "-DWITH_JPEG=ON", "-DWITH_PNG=ON", "-DWITH_WEBP=ON",
          "-DWITH_HEIF=ON", "-DWITH_AVIF=ON", "-DWITH_JXL=ON", *opts,
          preflight=verify_decoder_configuration)
    dump(evidence / "IMAGE-FORMAT-BUILD.json",
         {"required_formats": ["JPEG", "PNG", "WebP", "HEIF", "AVIF", "JXL"],
          "pinned_static_inputs": {name: hash_file(prefix / "lib" / name)
                                  for name in ("libdav1d.a", "libde265.a", "libz.a", "libjpeg.a")}})
    image_candidate = unique_output(build, "libimagedecoder.so", stage)
    verify_jxl(image_candidate, evidence, jxl_tool)
    verify_heif(image_candidate, evidence, heif_tool)


def modern_quickjs(src, root, build, stage, evidence, work):
    engine = checkout("quickjs-engine", root, evidence)
    version = (engine / "VERSION").read_text().strip()
    if version != "2026-06-04":
        raise ValueError("Unexpected pinned QuickJS version")
    legacy = src / "quickjs/common/native/quickjs"
    engine_sources = ("quickjs.c", "dtoa.c", "libregexp.c", "libunicode.c", "cutils.c")
    old_sources = ("quickjs.c", "libregexp.c", "libunicode.c", "cutils.c")
    # Exercise the actual C API, including same-version bytecode compile/read.
    # Compare old bytecode separately; it is intentionally not assumed compatible.
    test = work / "quickjs-smoke.c"
    test.write_text(r'''
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include "quickjs.h"
int main(int argc, char **argv) {
    JSRuntime *rt = JS_NewRuntime();
    if (!rt) return 1;
    JSContext *ctx = JS_NewContext(rt);
    if (!ctx) { JS_FreeRuntime(rt); return 2; }
    const char *script = "JSON.parse('{\"n\":40}').n + 2";
    JSValue obj = JS_Eval(ctx, script, strlen(script), "<smoke>", JS_EVAL_TYPE_GLOBAL | JS_EVAL_FLAG_COMPILE_ONLY);
    if (JS_IsException(obj)) return 3;
    size_t len = 0;
    uint8_t *buf = JS_WriteObject(ctx, &len, obj, JS_WRITE_OBJ_BYTECODE | JS_WRITE_OBJ_REFERENCE);
    if (!buf || !len) return 4;
    JS_FreeValue(ctx, obj);
    if (argc == 3 && !strcmp(argv[1], "write")) {
        FILE *f = fopen(argv[2], "wb");
        if (!f || fwrite(buf, 1, len, f) != len || fclose(f)) return 5;
    }
    JSValue compiled = JS_ReadObject(ctx, buf, len, JS_READ_OBJ_BYTECODE | JS_READ_OBJ_REFERENCE);
    js_free(ctx, buf);
    if (JS_IsException(compiled)) return 6;
    JSValue val = JS_EvalFunction(ctx, compiled);
    int32_t n = 0;
    if (JS_IsException(val) || JS_ToInt32(ctx, &n, val) || n != 42) return 7;
    JS_FreeValue(ctx, val);
    if (argc == 3 && !strcmp(argv[1], "read")) {
        FILE *f = fopen(argv[2], "rb");
        if (!f) return 8;
        uint8_t old[65536];
        size_t sz = fread(old, 1, sizeof old, f);
        if (ferror(f) || !feof(f) || fclose(f)) return 9;
        JSValue prev = JS_ReadObject(ctx, old, sz, JS_READ_OBJ_BYTECODE | JS_READ_OBJ_REFERENCE);
        if (JS_IsException(prev)) {
            JSValue err = JS_GetException(ctx);
            JS_FreeValue(ctx, err);
            JS_FreeContext(ctx); JS_FreeRuntime(rt);
            return 20;
        }
        val = JS_EvalFunction(ctx, prev);
        if (JS_IsException(val) || JS_ToInt32(ctx, &n, val) || n != 42) return 21;
        JS_FreeValue(ctx, val);
    }
    JS_FreeContext(ctx); JS_FreeRuntime(rt);
    return 0;
}
''')
    for directory, sources, v, binary in ((legacy, old_sources, "2021-03-27", work / "legacy-js-smoke"),
                                            (engine, engine_sources, version, work / "modern-js-smoke")):
        run("cc", "-std=gnu11", "-D_GNU_SOURCE", '-DCONFIG_VERSION="' + v + '"',
            "-fwrapv", "-O2", "-I" + str(directory), test,
            *(directory / f for f in sources), "-lm", "-pthread", "-ldl", "-o", binary)
    old_bytecode = work / "legacy-bytecode.bin"
    run(work / "legacy-js-smoke", "write", old_bytecode)
    run(work / "modern-js-smoke")
    result = subprocess.run([str(work / "modern-js-smoke"), "read", str(old_bytecode)],
                            timeout=30, check=False)
    dump(evidence / "QUICKJS-ENGINE-COMPATIBILITY.json", {
        "old_version": "2021-03-27", "candidate_version": version,
        "candidate_commit": SOURCES["quickjs-engine"][1],
        "same_engine_smoke": True, "legacy_bytecode_fixture_compatible": result.returncode == 0,
        "legacy_bytecode_test_exit": result.returncode,
        "note": "Legacy serialized bytecode must be reviewed/migrated before integration; host fixture is not JNI/device verification."})
    # Keep the original wrapper and its Java-facing JNI contract. Replace
    # embedded engine sources explicitly, not by recursively globbing tools.
    shutil.move(str(legacy), str(work / "legacy-embedded-engine"))
    legacy.mkdir()
    for f in sorted(engine.glob("*.h")):
        shutil.copy2(f, legacy / f.name)
    for name in (*engine_sources, "LICENSE", "VERSION"):
        shutil.copy2(engine / name, legacy / name)
    from nimivue_quickjs_compat import prepare as prepare_wrapper
    from nimivue_quickjs_preflight import host_contract
    from nimivue_quickjs_runtime import prepare as prepare_runtime, verify_boundaries
    prepare_wrapper(src, evidence)
    host_contract(src, work / "quickjs-android-0.9.2.aar", work, evidence)
    runtime, boundaries = prepare_runtime(NDK, work, evidence)
    recipe = '''cmake_minimum_required(VERSION 3.4.1)
project(quickjs LANGUAGES C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 11)
set(NATIVE ../common/native)
add_library(quickjs SHARED
  ${NATIVE}/Context.cpp ${NATIVE}/ExceptionThrowers.cpp
  ${NATIVE}/JavaMethodProxy.cpp ${NATIVE}/JavaObjectProxy.cpp
  ${NATIVE}/JsMethodProxy.cpp ${NATIVE}/JsObjectProxy.cpp
  ${NATIVE}/quickjs-jni.cpp
  ${NATIVE}/quickjs/quickjs.c ${NATIVE}/quickjs/dtoa.c
  ${NATIVE}/quickjs/libregexp.c ${NATIVE}/quickjs/libunicode.c
  ${NATIVE}/quickjs/cutils.c)
target_compile_definitions(quickjs PRIVATE _GNU_SOURCE CONFIG_VERSION="2026-06-04")
target_compile_options(quickjs PRIVATE -fwrapv -fstrict-aliasing -fvisibility=hidden)
target_link_libraries(quickjs PRIVATE m)
'''
    # Restore the current NDK's real implementations and linker boundaries.
    # The visibility-only archive transformation verifies every object section
    # and symbol; no instruction, relocation or load-segment patch is allowed.
    recipe += ('\ntarget_link_libraries(quickjs PRIVATE -Wl,--whole-archive "' + str(runtime) +
               '" -Wl,--no-whole-archive)\n'
               'target_link_options(quickjs PRIVATE "-Wl,-u,_ZNSt6__ndk117bad_function_callD0Ev" '
               '"-Wl,-T,' + str(boundaries) + '")\n'
               'target_compile_definitions(quickjs PRIVATE '
               '$<$<COMPILE_LANGUAGE:CXX>:_LIBCPP_ABI_BAD_FUNCTION_CALL_KEY_FUNCTION>)\n')
    checked_file(src, "quickjs/android/CMakeLists.txt", "927d9486e3358c71d7329393c8c024ca173362b3",
                 lambda _: recipe)
    (evidence / "QUICKJS-MODERN-CMAKE.txt").write_text(recipe)
    dump(evidence / "QUICKJS-ENGINE-FILES.json",
         {f.name: hash_file(f) for f in sorted(legacy.iterdir()) if f.is_file()})
    cmake(src / "quickjs/android", build, "quickjs", "-DANDROID_STL=c++_static")
    installed = unique_output(build, "libquickjs.so", stage)
    dump(evidence / "QUICKJS-LINKER-BOUNDARIES.json",
         verify_boundaries(NDK / "toolchains/llvm/prebuilt/linux-x86_64/bin", installed))


def source_build(kind, work, evidence):
    root = work / "src"
    stage = work / "candidate"
    stage.mkdir(parents=True, exist_ok=True)
    build = work / "build"
    if kind == "ffmpegkit":
        env = dict(os.environ, NIMIVUE_BUILD_FFMPEGKIT_WRAPPERS="1")
        if os.environ.get("NIMIVUE_EXP_1143") == "1":
            env["NIMIVUE_LIBXML2_MODERN"] = "1"
        env.pop("NIMIVUE_BUILD_MPV", None)
        run("bash", HERE / "nimivue_ffmpeg_716_probe.sh", evidence / "ffmpeg", stage, env=env)
        return
    src = checkout(kind, root, evidence, submodules=(kind == "archive"))
    if kind == "archive":
        from nimivue_archive_compat import prepare as prepare_archive_compat
        prepare_archive_compat(src, evidence)
        cmake(src / "library", build, "archive-jni", "-DANDROID_STL=none")
        unique_output(build, "libarchive-jni.so", stage)
    elif kind == "quickjs":
        version = (src / "quickjs/common/native/quickjs/VERSION").read_text().strip()
        if version != "2021-03-27":
            raise ValueError("Unexpected embedded QuickJS source version")
        checked_file(src, "quickjs/common/native/Context.h",
                     "1da2eaeff9915d542be7b23dd1a3ee654b9e4a3a",
                     lambda text: edit_exact(text, "#include <string>", "#include <string>\n#include <functional>"))
        (evidence / "QUICKJS-NDK-COMPATIBILITY.patch").write_text(
            run("git", "-C", src, "diff", "--binary", capture=True))
        if os.environ.get("NIMIVUE_EXP_1143") == "1":
            modern_quickjs(src, root, build, stage, evidence, work)
        else:
            flags = '-fstrict-aliasing -g0 -Os -fomit-frame-pointer -DNDEBUG -fvisibility=hidden -DCONFIG_VERSION=\\"' + version + '\\"'
            cmake(src / "quickjs/android", build, "quickjs",
                  "-DANDROID_STL=c++_static", "-DCMAKE_C_FLAGS=" + flags, "-DCMAKE_CXX_FLAGS=" + flags)
            unique_output(build, "libquickjs.so", stage)
    elif kind == "image":
        if os.environ.get("NIMIVUE_EXP_122") == "1":
            from nimivue_image_adapter_fixes import prepare as prepare_image_adapters
            prepare_image_adapters(src, evidence)
        build_modern_image(src, root, build, stage, evidence, work)
    elif kind == "sqlite":
        archive = work / "sqlite.zip"
        run("curl", "--fail", "--location", "--proto", "=https", "--proto-redir", "=https",
            "--retry", "5", "--retry-all-errors", "--max-time", "120", "--max-filesize", "20000000",
            "--output", archive, SQLITE_URL)
        if hashlib.sha3_256(archive.read_bytes()).hexdigest() != SQLITE_SHA3:
            raise ValueError("Official SQLite archive SHA3-256 mismatch")
        jni = src / "sqlite-android/src/main/jni"
        checked_file(src, "sqlite-android/src/main/jni/Application.mk",
                     "89c88ffbf3030bb2c5963df0f9469f5168dbbc8f",
                     lambda text: edit_exact(text, "NDK_APP_LIBS_OUT=../jniLibs\n",
                                             "# Install directory supplied explicitly by owner-only trial.\n"))
        (evidence / "SQLITE-NDK-OUTPUT.patch").write_text(
            run("git", "-C", src, "diff", "--binary", capture=True))
        with zipfile.ZipFile(archive) as z:
            for filename in ("sqlite3.c", "sqlite3.h", "sqlite3ext.h"):
                (jni / "sqlite" / filename).write_bytes(z.read("sqlite-amalgamation-3550000/" + filename))
        dump(evidence / "SQLITE-SOURCE.json", {"version": "3.55.0", "url": SQLITE_URL, "sha3_256": SQLITE_SHA3,
                                             "source_sha256": hash_file(jni / "sqlite/sqlite3.c"),
                                             "license": "SQLite public domain dedication; wrapper license review remains open"})
        run(NDK / "ndk-build", "NDK_PROJECT_PATH=" + str(src), "APP_BUILD_SCRIPT=" + str(jni / "Android.mk"),
            "NDK_APPLICATION_MK=" + str(jni / "Application.mk"), "APP_ABI=arm64-v8a", "APP_PLATFORM=android-21",
            "NDK_OUT=" + str(build / "obj"), "NDK_LIBS_OUT=" + str(build / "libs"),
            "NDK_APP_LIBS_OUT=" + str(build / "libs"),
            "APP_LDFLAGS=-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384", "-j2")
        installed = build / "libs/arm64-v8a/libsqlite3x.so"
        if not installed.is_file():
            raise ValueError("ndk-build did not install the expected library; output paths: " +
                             str(list(work.rglob("libsqlite3x.so"))))
        (stage / "libsqlite3x.so").write_bytes(installed.read_bytes())
        dump(evidence / "SQLITE-BUILD-OUTPUT.json",
             {"installed": str(installed), "sha256": hash_file(installed)})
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
    date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d")
    if not re.fullmatch(r"[0-9]{8}", date):
        raise ValueError("Invalid FFmpegKit build date")
    dump(evidence / "FFMPEGKIT-WRAPPER-BUILD-METADATA.json",
         {"build_date_utc": date, "abi": "arm64-v8a", "lts": True,
          "upstream_recipe": "scripts/function-android.sh"})
    flags = ["-shared", "-fPIC", "-O2", "-DFFMPEG_KIT_ARM64_V8A", "-DFFMPEG_KIT_LTS",
             "-DFFMPEG_KIT_BUILD_DATE=" + date,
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
    names = list(INPUTS[kind][-1])
    if kind == "ffmpegkit" and os.environ.get("NIMIVUE_EXP_1143") == "1":
        names.append("libxml2.so")
    for name in names:
        old, new = work / "original" / name, work / "candidate" / name
        row = {"library": name, "passed": False}
        try:
            old_exports, new_exports = symbols(tool, old, True), symbols(tool, new, True)
            before, after = dynamic(tool, old), dynamic(tool, new)
            segments = inspect_elf(new.read_bytes())
            missing = sorted(old_exports - new_exports)
            # Evidence only: identify legacy API families without reducing
            # the strict original dynamic-export acceptance set.
            row["missing_export_families"] = {
                "jni": [s for s in missing if s.startswith(("Java_", "JNI_"))],
                "legacy_mbedtls": [s for s in missing if s.startswith("mbedtls_")],
                "ppmd": [s for s in missing if s.startswith("Ppmd")],
                "other": [s for s in missing if not s.startswith(
                    ("Java_", "JNI_", "mbedtls_", "Ppmd"))],
            }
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
        assert all(re.fullmatch(r"[0-9a-f]{40}", old)
                   and re.fullmatch(r"[0-9a-f]{40}", new) and old != new
                   and url.startswith("https://")
                   for group in SUBMODULE_UPDATES.values() for old, url, new in group.values())
        assert SOURCES["libpng"][1] == SUBMODULE_UPDATES["libjxl"]["third_party/libpng"][2]
        assert SOURCES["zlib"][1] == SUBMODULE_UPDATES["libjxl"]["third_party/zlib"][2]
        assert SOURCES["lcms2"][1] == SUBMODULE_UPDATES["libjxl"]["third_party/lcms"][2]
        print("Reviewed candidate input pins, gitlink overrides and six target libraries verified.")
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
