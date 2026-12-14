#!/usr/bin/env python3
"""Host regression tests of the actual patched adapters and pinned codecs.

Rebuild the reviewed codec sources for Linux in a separate build tree.
The Android ELF is not executed on the host. Distribution encoder tools
generate ordinary synthetic fixtures only; none is a production dependency.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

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
    need(argc == 2, "pass fixture folder");
    int checks = 0;
    for (const std::string kind : {"jpeg","png","webp","heic","avif","jxl"}) {
      std::string path = std::string(argv[1]) + "/image." + kind;
      std::ifstream input(path, std::ios::binary);
      Bytes data((std::istreambuf_iterator<char>(input)), {});
      need(!data.empty(), "missing fixture");
      {
        auto d = make(kind, data, false);
        need(d->info.imageWidth == W && d->info.imageHeight == H &&
             !d->info.isAnimated, "wrong image metadata");
        auto pixels = render(*d, {0,0,W,H}, 1);
        color(pixels,W,16,20,true);
        color(pixels,W,48,20,false);
        ++checks;
      }
      {
        auto d = make(kind, data, false);
        auto pixels = render(*d,{12,12,16,16},1);
        color(pixels,16,8,8,true);
        ++checks;
      }
      {
        auto d = make(kind, data, false);
        auto pixels = render(*d,{42,12,16,16},2);
        color(pixels,8,4,4,false);
        ++checks;
      }
      if (kind == "webp" || kind == "heic" || kind == "avif" || kind == "jxl") {
        auto d = make(kind,data,true);
        Rect b = d->info.bounds;
        need(b.width > 0 && b.height > 0 && b.x < W && b.y < H &&
             b.width <= W-b.x && b.height <= H-b.y &&
             b.width < W && b.height < H, "invalid or missing crop bounds");
        need(b.x <= 12 && b.y <= 12 && b.x+b.width >= 28 && b.y+b.height >= 28,
             "crop discarded fixture content");
        color(render(*d,{12,12,16,16},1),16,8,8,true);
        ++checks;
      }
      if (kind == "webp") {
        // Exercise the same bounded 32-byte, non-owning Stream and genuine
        // WebpDecoder type-detection path as the JNI header inspection.
        need(data.size() >= 32, "WebP fixture prefix missing");
        Bytes prefix(data.begin(), data.begin()+32);
        auto d = std::make_unique<WebpDecoder>(
            std::make_shared<Stream>(prefix.data(),32),false,nullptr);
        need(!d->info.isAnimated && d->info.imageWidth == W &&
             d->info.imageHeight == H, "bounded WebP header probe");
        ++checks;
      }
      std::cout << "IMAGE_HOST_FORMAT_OK=" << kind << std::endl;
    }
    need(checks == 23, "fixture check inventory");
    std::cout << "IMAGE_HOST_CODEC_CHECKS=" << checks << std::endl;
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "Image fixture failure: " << e.what() << std::endl;
    return 1;
  }
}
'''

# Host-only harness; use the exact already-patched per-codec build recipes.
HOST_CMAKE = r'''
cmake_minimum_required(VERSION 3.22)
project(nimivue_image_host LANGUAGES C CXX ASM)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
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
target_compile_options(imagedecoder PRIVATE
  -include cstdint -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie)
target_link_options(imagedecoder PRIVATE -fsanitize=address,undefined -no-pie)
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


def fixtures(root, evidence):
    root.mkdir()
    # RGB synthetic two-color image with a white border; no third-party
    # media, malformed test inputs, or vulnerability reproduction corpus.
    script = """from PIL import Image
import sys
from pathlib import Path
root = Path(sys.argv[1])
im = Image.new("RGB", (65,49), (255,255,255))
for y in range(6,43):
    for x in range(6,59):
        im.putpixel((x,y), (220,35,35) if x < 32 else (35,35,220))
im.save(root / "image.png")
im.save(root / "image.jpeg", quality=95, subsampling=0)
im.save(root / "image.webp", lossless=True)
"""
    run("/usr/bin/python3", "-c", script, root, timeout=30)
    for tool in ("heif-enc", "cjxl"):
        require(shutil.which(tool), "Missing fixture encoder: " + tool)
    run("heif-enc", "-q", "95", "-o", root / "image.heic", root / "image.png",
        timeout=120, capture=True)
    run("heif-enc", "-A", "-q", "95", "-o", root / "image.avif", root / "image.png",
        timeout=120, capture=True)
    run("cjxl", root / "image.png", root / "image.jxl", "-d", "0", "-e", "3",
        timeout=120, capture=True)
    files = {kind: root / ("image." + kind) for kind in FORMATS}
    require(all(0 < p.stat().st_size <= 1024*1024 for p in files.values()),
            "Unexpected encoded fixture size")
    (evidence / "IMAGE-HOST-FIXTURES.json").write_text(json.dumps({
        "dimensions": [65,49], "origin": "synthetic two-color image with white borders",
        "files": {name: {"sha256": sha(path), "bytes": path.stat().st_size}
                  for name,path in files.items()},
        "fixture_generation_tools": "Distribution Pillow, heif-enc and cjxl; not production decoder inputs"
    }, indent=2) + "\n")
    for path in files.values():
        shutil.copyfile(path, evidence / path.name)


def main(work, evidence):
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
    fixtures(root / "fixtures", evidence)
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
    linkage = run("ldd", binary, capture=True, timeout=30)
    (evidence / "IMAGE-HOST-LINKAGE.txt").write_text(linkage)
    require(not any(lib in linkage for lib in
                    ("libjpeg.so", "libpng", "libwebp", "libheif.so",
                     "libjxl.so", "libde265.so", "libdav1d.so", "liblcms2.so", "libz.so")),
            "Host regression accidentally linked distribution codec libraries")
    env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1:halt_on_error=1",
               UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
    proc = subprocess.run([str(binary), str(root / "fixtures")], env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    (evidence / "IMAGE-HOST-DECODE.log").write_text(proc.stdout)
    print(proc.stdout, end="")
    lines = proc.stdout.splitlines()
    ok = proc.returncode == 0 and "IMAGE_HOST_CODEC_CHECKS=23" in lines and all(
        lines.count("IMAGE_HOST_FORMAT_OK=" + name) == 1 for name in FORMATS)
    report = {
        "passed": ok, "checks": 23 if ok else None, "formats": list(FORMATS),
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


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
