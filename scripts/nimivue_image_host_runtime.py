#!/usr/bin/env python3
"""Host regression tests of the actual patched adapters and pinned codecs.

Rebuild the reviewed codec sources for Linux in a separate build tree.
The Android ELF is not executed on the host. Distribution encoder tools
generated ordinary synthetic fixtures in 12.2.1. Reuse their exact bytes.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile

from nimivue_16k_candidates import CMAKE, SOURCES, hash_file
from nimivue_image_adapter_fixes import sha

FORMATS = ("jpeg", "png", "webp", "heic", "avif", "jxl")
CODECS = ("lcms2", "libheif", "libjpeg-turbo", "libjxl", "libpng",
          "libwebp", "libde265", "dav1d", "zlib")
CPP = r'''
#include "decoder_jpeg.h"
#include "decoder_png.h"
#include "decoder_webp.h"
#include "decoder_heif.h"
#include "decoder_jxl.h"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

using Bytes = std::vector<uint8_t>;
constexpr uint32_t W = 65, H = 49;
void need(bool ok, const char* why) {
  if (!ok) throw std::runtime_error(why);
}
std::unique_ptr<BaseDecoder> make(const std::string& kind, Bytes& data, bool crop) {
  need(!data.empty() && data.size() <= std::numeric_limits<uint32_t>::max(),
       "fixture size");
  auto s = std::make_shared<Stream>(data.data(), static_cast<uint32_t>(data.size()));
  auto p = cmsCreate_sRGBProfile();
  need(p != nullptr, "sRGB profile");
  if (kind == "jpeg") return std::make_unique<JpegDecoder>(std::move(s), crop, p);
  if (kind == "png") return std::make_unique<PngDecoder>(std::move(s), crop, p);
  if (kind == "webp") return std::make_unique<WebpDecoder>(std::move(s), crop, p);
  if (kind == "heic" || kind == "avif")
    return std::make_unique<HeifDecoder>(std::move(s), crop, p);
  if (kind == "jxl") return std::make_unique<JpegxlDecoder>(std::move(s), crop, p);
  cmsCloseProfile(p);
  throw std::runtime_error("unrecognized fixture");
}
Bytes render(BaseDecoder& d, Rect in, uint32_t sample) {
  Rect out = in.downsample(sample);
  need(out.width && out.height, "empty requested region");
  size_t n = static_cast<size_t>(out.width) * out.height;
  Bytes raw(n * 4, 0), rgba(n * 4, 0);
  d.decode(raw.data(), out, in, sample);
  if (d.useTransform) {
    need(d.transform != nullptr, "missing color transform");
    cmsDoTransform(d.transform, raw.data(), rgba.data(), static_cast<cmsUInt32Number>(n));
    if (d.inType == TYPE_GRAY_8 || d.inType == TYPE_CMYK_8 || d.inType == TYPE_CMYK_8_REV)
      for (size_t i = 0; i < n; ++i) rgba[4*i+3] = 255;
  } else {
    rgba = std::move(raw);
  }
  return rgba;
}
void color(const Bytes& data, uint32_t w, uint32_t x, uint32_t y, bool red) {
  size_t p = (static_cast<size_t>(y) * w + x) * 4;
  need(p + 3 < data.size(), "pixel outside decoded region");
  auto dominant = data[p+(red?0:2)], opposite = data[p+(red?2:0)];
  need(dominant >= 150 && opposite <= 105 && data[p+1] <= 115 &&
       dominant > opposite + 65 && data[p+3] >= 240,
       "unexpected decoded color or alpha");
}
int main(int argc, char** argv) {
  try {
    need(argc == 4, "pass fixture folder, image format and test case");
    std::string kind = argv[2], scenario = argv[3];
    std::string path = std::string(argv[1]) + "/image." + kind;
    std::ifstream input(path, std::ios::binary);
    Bytes data((std::istreambuf_iterator<char>(input)), {});
    need(!data.empty(), "missing fixture");
    if (scenario == "full") {
      auto d = make(kind, data, false);
      need(d->info.imageWidth == W && d->info.imageHeight == H &&
           !d->info.isAnimated, "wrong image metadata");
      auto pixels = render(*d, {0,0,W,H}, 1);
      color(pixels,W,16,20,true);
      color(pixels,W,48,20,false);
    } else if (scenario == "region") {
      auto d = make(kind, data, false);
      color(render(*d,{12,12,16,16},1),16,8,8,true);
    } else if (scenario == "sample") {
      auto d = make(kind, data, false);
      color(render(*d,{42,12,16,16},2),8,4,4,false);
    } else if (scenario == "crop") {
      need(kind == "webp" || kind == "heic" || kind == "avif" || kind == "jxl",
           "unexpected crop case");
      auto d = make(kind,data,true);
      Rect b = d->info.bounds;
      need(b.width > 0 && b.height > 0 && b.x < W && b.y < H &&
           b.width <= W-b.x && b.height <= H-b.y &&
           b.width < W && b.height < H, "invalid or missing crop bounds");
      need(b.x <= 12 && b.y <= 12 && b.x+b.width >= 28 && b.y+b.height >= 28,
           "crop discarded fixture content");
      color(render(*d,{12,12,16,16},1),16,8,8,true);
    } else if (scenario == "header") {
      need(kind == "webp" && data.size() >= 32, "WebP fixture prefix missing");
      Bytes prefix(data.begin(), data.begin()+32);
      auto d = std::make_unique<WebpDecoder>(
          std::make_shared<Stream>(prefix.data(),32),false,nullptr);
      need(!d->info.isAnimated && d->info.imageWidth == W &&
           d->info.imageHeight == H, "bounded WebP header probe");
    } else {
      throw std::runtime_error("unexpected test case");
    }
    std::cout << "IMAGE_HOST_CHECK_OK=" << kind << ":" << scenario << std::endl;
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "Image fixture failure: " << e.what() << std::endl;
    return 1;
  }
}
'''

# One exact target policy is used by the preflight and complete host build.
# Static codec archives retain PIC. Explicitly turn off CMake's executable
# POSITION_INDEPENDENT_CODE property so CMP0083 cannot append -pie.
LINKER_POLICY = r'''
include(CheckPIESupported)
check_pie_supported(OUTPUT_VARIABLE NIMIVUE_PIE_CHECK LANGUAGES CXX)
if(NOT CMAKE_CXX_LINK_NO_PIE_SUPPORTED)
  message(FATAL_ERROR "Host toolchain cannot link non-PIE sanitizer executable: ${NIMIVUE_PIE_CHECK}")
endif()
function(nimivue_host_executable target)
  set_property(TARGET ${target} PROPERTY POSITION_INDEPENDENT_CODE OFF)
  target_compile_options(${target} PRIVATE -include cstdint -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie)
  target_link_options(${target} PRIVATE -fsanitize=address,undefined -no-pie)
endfunction()
'''
# Host-only harness; use the exact already-patched per-codec build recipes.
HOST_CMAKE = r'''
cmake_minimum_required(VERSION 3.22)
project(nimivue_image_host LANGUAGES C CXX ASM)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
''' + LINKER_POLICY + r'''
include(FetchContent)
set(FETCHCONTENT_FULLY_DISCONNECTED ON)
set(FETCHCONTENT_BASE_DIR "${CMAKE_BINARY_DIR}/_deps")
set(a "${NIMIVUE_ADAPTERS}")
add_executable(imagedecoder
  "${CMAKE_CURRENT_SOURCE_DIR}/fixture.cpp"
  "${a}/borders.cpp" "${a}/row_convert.cpp"
  "${a}/decoder_jpeg.cpp" "${a}/decoder_png.cpp"
  "${a}/decoder_webp.cpp" "${a}/decoder_heif.cpp"
  "${a}/decoder_jxl.cpp")
target_include_directories(imagedecoder PRIVATE
  "${a}" "${CMAKE_CURRENT_SOURCE_DIR}/host-include"
  "${NIMIVUE_JAVA_HOME}/include" "${NIMIVUE_JAVA_HOME}/include/linux")
nimivue_host_executable(imagedecoder)
set(WITH_JPEG ON)
set(WITH_PNG ON)
set(WITH_WEBP ON)
set(WITH_HEIF ON)
set(WITH_AVIF ON)
set(WITH_JXL ON)
foreach(codec IN ITEMS lcms libjpeg-turbo libpng libwebp libheif libjxl)
  add_subdirectory("${a}/${codec}" "${CMAKE_BINARY_DIR}/${codec}")
endforeach()
'''

LOG_HEADER = r'''#pragma once
#include <cstdio>
#define ANDROID_LOG_VERBOSE 2
#define ANDROID_LOG_DEBUG 3
#define ANDROID_LOG_INFO 4
#define ANDROID_LOG_WARN 5
#define ANDROID_LOG_ERROR 6
#define ANDROID_LOG_FATAL 7
template<typename... Args>
inline int __android_log_print(int, const char*, const char* fmt, Args... args) {
  return std::fprintf(stderr,fmt,args...);
}
'''


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def run(*args, capture=False, timeout=1200, env=None):
    cmd = [str(x) for x in args]
    print("+", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, check=False, timeout=timeout, env=env, text=True,
                            stdout=subprocess.PIPE if capture else None,
                            stderr=subprocess.STDOUT if capture else None)
    if result.returncode:
        if capture and result.stdout:
            print(result.stdout[-12000:], flush=True)
        result.check_returncode()
    return result.stdout


def cmake_install(source, build, prefix, target, *extra):
    run(CMAKE, "-S", source, "-B", build, "-G", "Ninja",
        "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_POSITION_INDEPENDENT_CODE=ON",
        "-DCMAKE_INSTALL_PREFIX=" + str(prefix), "-DCMAKE_INSTALL_LIBDIR=lib",
        "-DCMAKE_C_COMPILER=clang", "-DCMAKE_CXX_COMPILER=clang++", *extra)
    run(CMAKE, "--build", build, "--target", target, "--parallel", "2")
    run(CMAKE, "--install", build)


FIXTURE_ARCHIVE_SHA = "5c72a2e5eff8d36056574f857fc8e25d01ddb1d3ab8e28f431bf590ef007285a"
FIXTURE_MANIFEST_SHA = "841f35e7a7f0d512a757e99c6b824d1de45351c9dde41e73332c69c84ce23479"

def fixtures(root, evidence, archive):
    root.mkdir()
    require(hash_file(archive) == FIXTURE_ARCHIVE_SHA, "Previous runtime evidence archive hash mismatch")
    with zipfile.ZipFile(archive) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "Duplicate fixture archive entries")
        manifest_bytes = z.read("IMAGE-HOST-FIXTURES.json")
        require(hashlib.sha256(manifest_bytes).hexdigest() == FIXTURE_MANIFEST_SHA,
                "Fixture manifest hash mismatch")
        manifest = json.loads(manifest_bytes)
        require(manifest["dimensions"] == [65,49] and set(manifest["files"]) == set(FORMATS),
                "Unexpected fixture inventory")
        for kind in FORMATS:
            name = "image." + kind
            info = z.getinfo(name)
            entry = manifest["files"][kind]
            require(0 < info.file_size <= 1024*1024 and info.file_size == entry["bytes"],
                    "Fixture size mismatch: " + name)
            payload = z.read(info)
            require(hashlib.sha256(payload).hexdigest() == entry["sha256"],
                    "Fixture checksum mismatch: " + name)
            (root / name).write_bytes(payload)
            shutil.copyfile(root / name, evidence / name)
    (evidence / "IMAGE-HOST-FIXTURES.json").write_bytes(manifest_bytes)
    print("Six exact archived image fixtures verified; no encoding or package download required.")


def sanitizer_env():
    return dict(os.environ, ASAN_OPTIONS="detect_leaks=1:halt_on_error=1",
                UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")


def verify_linker(build, evidence, label):
    binary = build / "imagedecoder"
    commands = run("ninja", "-C", build, "-t", "commands", "imagedecoder", capture=True, timeout=30)
    link = [line for line in commands.splitlines() if " -o imagedecoder " in line and " -c " not in line]
    require(len(link) == 1, "Cannot identify exact host executable link command")
    flags = shlex.split(link[0])
    require("-no-pie" in flags and "-fsanitize=address,undefined" in flags and
            not set(flags) & {"-pie", "-fPIE", "-fpie"}, "Contradictory host link flags")
    compiled = [shlex.split(line) for line in commands.splitlines()
                if "CMakeFiles/imagedecoder.dir/" in line and " -c " in line]
    require(compiled and all("-fno-pie" in row and "-fsanitize=address,undefined" in row and
                            not set(row) & {"-fPIE", "-fpie"} for row in compiled),
            "Contradictory host compiler flags")
    header = run("readelf", "-h", binary, capture=True, timeout=30)
    require(re.search(r"Type:\s+EXEC\b", header) and re.search(r"Machine:.*X86-64", header),
            "Host executable must be non-PIE x86_64 ELF")
    syms = run("nm", binary, capture=True, timeout=60)
    require("__asan_init" in syms and "__ubsan_handle_" in syms,
            "Host executable sanitizer runtime symbols missing")
    (evidence / (label + "-LINKER.txt")).write_text(link[0] + "\n\n" + header)
    return {"elf_type": "EXEC", "machine": "x86_64", "sanitizers_linked": True,
            "compiled_translation_units": len(compiled), "binary_sha256": hash_file(binary),
            "linker_policy_sha256": hashlib.sha256(LINKER_POLICY.encode()).hexdigest()}


def linker_preflight(evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nimivue-host-link-") as tmp:
        root = Path(tmp)
        (root / "CMakeLists.txt").write_text(r'''
cmake_minimum_required(VERSION 3.22)
project(nimivue_linker_preflight LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
''' + LINKER_POLICY + r'''
add_library(pinned_fixture STATIC fixture.cpp)
add_executable(imagedecoder main.cpp)
target_link_libraries(imagedecoder PRIVATE pinned_fixture)
nimivue_host_executable(imagedecoder)
''')
        (root / "fixture.cpp").write_text("int fixture_value(int n) { return n + 2; }\n")
        (root / "main.cpp").write_text(r'''
#include <memory>
#include <stdexcept>
#include <iostream>
#include <vector>
extern int fixture_value(int);
int main() {
  std::vector<int> values{40};
  try { throw std::runtime_error("preflight"); }
  catch(const std::runtime_error&) { if (fixture_value(values.at(0)) != 42) return 1; }
  std::cout << "NIMIVUE_HOST_LINKER_PREFLIGHT_OK\n";
}
''')
        run(CMAKE, "-S", root, "-B", root / "build", "-G", "Ninja",
            "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_C_COMPILER=clang",
            "-DCMAKE_CXX_COMPILER=clang++", timeout=90)
        run(CMAKE, "--build", root / "build", "--verbose", timeout=90)
        proof = verify_linker(root / "build", evidence, "IMAGE-HOST-PREFLIGHT")
        out = run(root / "build/imagedecoder", capture=True, timeout=30, env=sanitizer_env())
        require(out.strip() == "NIMIVUE_HOST_LINKER_PREFLIGHT_OK", "Host preflight execution failed")
        proof.update(passed=True, cmake_version=run(CMAKE, "--version", capture=True).splitlines()[0],
                     compiler_version=run("clang++", "--version", capture=True).splitlines()[0])
        (evidence / "IMAGE-HOST-LINKER-PREFLIGHT.json").write_text(json.dumps(proof, indent=2) + "\n")
        print(out, end="")


def test_cases(binary, fixture_dir, evidence):
    cases = [(kind, scenario) for kind in FORMATS for scenario in
             (("full", "region", "sample", "crop", "header") if kind == "webp"
              else ("full", "region", "sample", "crop") if kind in {"heic","avif","jxl"}
              else ("full", "region", "sample"))]
    require(len(cases) == 23 and len(set(cases)) == 23, "Unexpected runtime test inventory")
    rows = []
    logs = evidence / "host-runtime-cases"
    logs.mkdir(exist_ok=False)
    for kind, scenario in cases:
        label = kind + ":" + scenario
        try:
            proc = subprocess.run([str(binary), str(fixture_dir), kind, scenario],
                                  env=sanitizer_env(), text=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=90)
            output, code = proc.stdout, proc.returncode
        except subprocess.TimeoutExpired as error:
            output = (error.stdout or b"")
            if isinstance(output, bytes):
                output = output.decode("utf-8", "replace")
            output += "\nRuntime test timed out.\n"
            code = 124
        (logs / (kind + "-" + scenario + ".log")).write_text(output)
        marker = "IMAGE_HOST_CHECK_OK=" + label
        passed = code == 0 and output.splitlines().count(marker) == 1 and not re.search(
            r"AddressSanitizer|LeakSanitizer|UndefinedBehaviorSanitizer|runtime error:", output)
        rows.append({"format": kind, "case": scenario, "passed": passed, "exit_code": code})
        print(("PASS " if passed else "FAIL ") + label + "\n" + output, end="", flush=True)
    for kind in FORMATS:
        if all(row["passed"] for row in rows if row["format"] == kind):
            print("IMAGE_HOST_FORMAT_OK=" + kind, flush=True)
    print("IMAGE_HOST_CODEC_CHECKS=" + str(sum(row["passed"] for row in rows)) + "/23", flush=True)
    return rows

def test_codec_paths(root, src, evidence):
    # Reuse the pinned Linux archives. Only the extra client is instrumented.
    source = Path(__file__).resolve().with_name("nimivue_image_paths.cpp")
    build, prefix = root / "build", root / "prefix"
    heif, jxl = build / "libheif/build", build / "libjxl/build"
    inputs = [heif / "libheif/libheif.a", jxl / "lib/libjxl_dec.a",
              jxl / "third_party/brotli/libbrotlidec.a", jxl / "third_party/brotli/libbrotlicommon.a",
              jxl / "third_party/highway/libhwy.a", prefix / "lib/libde265.a",
              prefix / "lib/libdav1d.a", prefix / "lib/libz.a"]
    binary = root / "codec-paths"
    run("clang++", "-std=c++17", "-O1", "-fno-pie", "-no-pie", "-fno-omit-frame-pointer",
        "-fsanitize=address,undefined", "-I", src / "libheif/libheif/api", "-I", heif,
        "-I", jxl / "lib/include", "-I", prefix / "include", source, *inputs,
        "-pthread", "-lm", "-o", binary)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        media = [source.parent / "image_fixtures" / name for name in ("alpha.jxl", "square.hevc")]
        media.append(root / "fixtures/image.jxl")
        for path in media:
            shutil.copyfile(path, Path(tmp) / path.name)
        out = subprocess.run([binary], check=True, cwd=tmp, timeout=60, env=sanitizer_env(),
                             stdout=subprocess.PIPE, text=True).stdout
    print(out, end="")
    require(out.count("matched 6 frames") == 2 and out.count("pass offset") == 3 and
            out.count("pass alpha=") == 16 and out.strip().endswith("CODEC_PATHS_OK"),
            "Incomplete codec regression coverage")
    report = {"passed": True, "checks": 21, "results": out.splitlines(),
              "client_sha256": hash_file(source), "release_approved": False,
              "inputs": {p.name: hash_file(p) for p in [*media, *inputs]},
              "scope": "Ordinary synthetic Linux codec tests only. No advisory waiver."}
    (evidence / "IMAGE-CODEC-PATHS.json").write_text(json.dumps(report, indent=2) + "\n")


def main(work, evidence, fixture_archive):
    work, evidence = work.resolve(), evidence.resolve()
    src = work / "src"
    cpp = src / "image/library/src/main/cpp"
    root = work / "host-validation"
    root.mkdir(exist_ok=False)
    prefix = root / "prefix"
    prefix.mkdir()
    revisions = {}
    for name in ("image", *CODECS):
        revision = run("git", "-C", src / name, "rev-parse", "HEAD", capture=True).strip()
        require(revision == SOURCES[name][1], "Host source pin mismatch: " + name)
        revisions[name] = revision
    adapter = json.loads((evidence / "IMAGE-ADAPTER-CORRECTNESS.json").read_text())
    for name, digest in adapter["patched_source_sha256"].items():
        require(sha(cpp / name) == digest, "Host adapter differs from Android build: " + name)
    preflight = json.loads((evidence / "IMAGE-HOST-LINKER-PREFLIGHT.json").read_text())
    require(preflight.get("passed") is True and preflight["linker_policy_sha256"] ==
            hashlib.sha256(LINKER_POLICY.encode()).hexdigest(), "Missing matching linker preflight")
    fixtures(root / "fixtures", evidence, fixture_archive)
    # Same source pins and build recipes as Android, independent native build.
    cmake_install(src / "libjpeg-turbo", root / "jpeg-build", prefix, "jpeg-static",
                  "-DENABLE_SHARED=OFF", "-DENABLE_STATIC=ON", "-DWITH_JPEG8=ON",
                  "-DWITH_TURBOJPEG=OFF", "-DREQUIRE_SIMD=ON",
                  "-DWITH_TOOLS=OFF", "-DWITH_TESTS=OFF")
    cmake_install(src / "zlib", root / "zlib-build", prefix, "zlibstatic",
                  "-DZLIB_BUILD_SHARED=OFF", "-DZLIB_BUILD_STATIC=ON",
                  "-DZLIB_BUILD_TESTING=OFF")
    cmake_install(src / "libde265", root / "de265-build", prefix, "all",
                  "-DBUILD_SHARED_LIBS=OFF", "-DENABLE_SDL=OFF", "-DENABLE_ENCODER=OFF",
                  "-DENABLE_DECODER=ON")
    run("meson", "setup", root / "dav1d-build", src / "dav1d", "--prefix", prefix,
        "--libdir", "lib", "--buildtype", "release", "--default-library", "static",
        "-Db_staticpic=true", "-Denable_tools=false", "-Denable_tests=false")
    run("meson", "compile", "-C", root / "dav1d-build", "-j", "2")
    run("meson", "install", "-C", root / "dav1d-build", "--no-rebuild")
    host_inputs = ("libjpeg.a", "libz.a", "libde265.a", "libdav1d.a")
    require(all((prefix / "lib" / lib).is_file() for lib in host_inputs), "Missing host static library")
    (root / "fixture.cpp").write_text(CPP, encoding="utf-8")
    (root / "CMakeLists.txt").write_text(HOST_CMAKE, encoding="utf-8")
    logs = root / "host-include/android"
    logs.mkdir(parents=True)
    (logs / "log.h").write_text(LOG_HEADER, encoding="utf-8")
    opts = ["-DFETCHCONTENT_SOURCE_DIR_" + name.upper() + "=" + str(src / name)
            for name in CODECS if name not in ("libjpeg-turbo","zlib","libde265","dav1d")]
    java_home = Path(os.environ["JAVA_HOME"])
    require((java_home / "include/jni.h").is_file(), "Host JNI declarations unavailable")
    host_env = dict(os.environ, PKG_CONFIG_PATH=str(prefix / "lib/pkgconfig"))
    run(CMAKE, "-S", root, "-B", root / "build", "-G", "Ninja",
        "-DCMAKE_PREFIX_PATH=" + str(prefix),
        "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_C_COMPILER=clang",
        "-DCMAKE_CXX_COMPILER=clang++", "-DBUILD_SHARED_LIBS=OFF",
        "-DLCMS2_BUILD_SHARED=OFF", "-DLCMS2_BUILD_STATIC=ON",
        "-DLCMS2_BUILD_TESTS=OFF", "-DLCMS2_BUILD_TOOLS=OFF",
        "-DPNG_STATIC=ON", "-DJPEGXL_BUNDLE_LIBPNG=OFF",
        "-DJPEGXL_ENABLE_SKCMS=ON", "-DJPEGXL_ENABLE_TCMALLOC=OFF",
        "-DNIMIVUE_ADAPTERS=" + str(cpp), "-DNIMIVUE_JAVA_HOME=" + str(java_home),
        "-DNIMIVUE_JPEG_ARCHIVE=" + str(prefix / "lib/libjpeg.a"),
        "-DNIMIVUE_JPEG_INCLUDE=" + str(prefix / "include"),
        "-DZLIB_LIBRARY=" + str(prefix / "lib/libz.a"),
        "-DZLIB_INCLUDE_DIR=" + str(prefix / "include"),
        "-DLIBDE265_LIBRARY=" + str(prefix / "lib/libde265.a"),
        "-DLIBDE265_INCLUDE_DIR=" + str(prefix / "include"),
        "-DDAV1D_LIBRARY=" + str(prefix / "lib/libdav1d.a"),
        "-DDAV1D_INCLUDE_DIR=" + str(prefix / "include"), *opts, env=host_env)
    run(CMAKE, "--build", root / "build", "--target", "imagedecoder", "--parallel", "2")
    binary = root / "build/imagedecoder"
    linker = verify_linker(root / "build", evidence, "IMAGE-HOST-FINAL")
    linkage = run("ldd", binary, capture=True, timeout=30)
    (evidence / "IMAGE-HOST-LINKAGE.txt").write_text(linkage)
    require(not any(lib in linkage for lib in
                    ("libjpeg.so", "libpng", "libwebp", "libheif.so",
                     "libjxl.so", "libde265.so", "libdav1d.so", "liblcms2.so", "libz.so")),
            "Host regression accidentally linked distribution codec libraries")
    cases = test_cases(binary, root / "fixtures", evidence)
    ok = all(row["passed"] for row in cases)
    report = {
        "passed": ok, "checks": sum(row["passed"] for row in cases), "total_checks": 23,
        "cases": cases, "formats": list(FORMATS), "linker": linker,
        "fixture_archive_sha256": FIXTURE_ARCHIVE_SHA,
        "sources": revisions, "adapter_hashes": adapter["patched_source_sha256"],
        "host_binary_sha256": hash_file(binary),
        "host_static_inputs": {name: hash_file(prefix / "lib" / name) for name in host_inputs},
        "fixture_cpp_sha256": sha(root / "fixture.cpp"),
        "host_recipe_sha256": sha(root / "CMakeLists.txt"),
        "sanitizers": "ASan/UBSan instrumented actual adapters and harness; linked codec libraries not fully instrumented",
        "scope": "Linux host runtime with separately rebuilt pinned codecs; not Android ELF execution, JNI/device or vulnerability reproduction",
        "release_approved": False
    }
    (evidence / "IMAGE-HOST-DECODE.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    require(ok, "Host image runtime checks failed")
    test_codec_paths(root, src, evidence)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--linker-preflight":
        linker_preflight(Path(sys.argv[2]))
    elif len(sys.argv) == 4:
        main(*map(Path, sys.argv[1:]))
    else:
        raise SystemExit("Use --linker-preflight EVIDENCE or WORK EVIDENCE FIXTURE_ARCHIVE")
