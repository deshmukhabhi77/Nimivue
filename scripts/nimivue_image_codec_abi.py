#!/usr/bin/env python3
"""Recover selected ARM64 image functions using the current codec objects."""
import json
import os
from pathlib import Path
import re
import shlex
import struct
import subprocess
import sys

from nimivue_16k_candidates import INPUTS, SOURCES, dump, hash_file, run
from nimivue_image_lcms_abi import TOOL, LIB, check_functions
from nimivue_anet_compat import git_blob
from nimivue_native_integration import dynamic, symbols
from nimivue_quickjs_runtime import elf_sections
import nimivue_heif_public_abi as heif
import nimivue_jxl_public_abi as jxl

HERE = Path(__file__).resolve().parent
PINS = {
    "libjpeg-turbo": "7b4993786d856cbccabfc0ed2f923ba000e326cc",
    "libde265": "ba62bf4cfb3242f3bf0a45617ff09e35236e4d82",
    "lcms2": "7717fce0d85447ef3b2df0cca2e99207c15eeecd",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def inventory():
    groups = json.loads((HERE / "nimivue_image_codec_exports.json").read_text())
    require({k: len(v) for k, v in groups.items()} ==
            {"libde265": 117, "libjpeg": 53, "lcms": 2, "compat": 46, "jpeg_compat": 53,
             "cabac": 42, "cabac_inline": 22, "cabac_rtti": 12,
             "lcms_data": 15, "lcms_plugins": 47, "hevc_pixels": 8, "hevc_tables": 3,
             "hevc_state": 31}, "Incorrect codec inventory")
    names = [s for group in groups.values() for s in group]
    require(len(set(names)) == len(names) and all(re.fullmatch(r"\w+", s, re.ASCII) for s in names),
            "Duplicate or invalid codec symbol")
    return {k: set(v) for k, v in groups.items()}


def objects(groups):
    return groups["cabac_rtti"] | groups["lcms_data"] | groups["hevc_tables"]


def protected(name, groups):
    # Keep internal references to virtual tables and default plug-in storage
    # bound to this library even when a consumer defines the same name.
    return (name.startswith(("_ZTV", "_Z21add_residual_fallback")) or
            name in groups["lcms_data"] or name in groups["hevc_tables"])


def compare_objects(original, patched, names, groups):
    # Reconstruct the expected symbol table, changing only STV_HIDDEN bits.
    # objcopy may relocate sections in the file but all section contents,
    # flags, symbol bindings, types, sizes and relocations must match.
    data = objects(groups)
    weak = groups["cabac_inline"] | groups["hevc_pixels"]
    old, new = elf_sections(original), elf_sections(patched)
    require(len(old) == len(new), "Changed section count")
    definitions = []
    for a, b in zip(old, new):
        x, y = a["header"], b["header"]
        require(a["name"] == b["name"] and x[:4] + x[5:] == y[:4] + y[5:],
                "Changed section metadata")
        expected = bytearray(a["data"])
        if x[1] == 2:
            require(x[9] == 24, "Unexpected ELF symbol size")
            strings = old[x[6]]["data"]
            for i in range(0, len(expected), 24):
                off, info, other, section, _, size = struct.unpack_from("<IBBHQQ", expected, i)
                name = strings[off:strings.index(0, off)].decode()
                if name not in names:
                    continue
                if section:
                    kind = 0x11 if name in data else (0x22 if name in weak else 0x12)
                    require(info == kind and other == 2 and size > 0,
                            "Unexpected symbol type, binding or visibility: " + name)
                    definitions.append(name)
                if not section:
                    require(other in (0, 2), "Unexpected import visibility: " + name)
                if other == 2 or protected(name, groups):
                    expected[i+5] = 3 if protected(name, groups) else 0
        require(expected == b["data"], "Unexpected object changes in " + a["name"])
    return definitions


def extract(archive, dest):
    dest.mkdir()
    members = run(TOOL / "llvm-ar", "t", archive, capture=True).splitlines()
    require(len(members) == len(set(members)) and
            all(Path(name).name == name and name.endswith(".o") for name in members),
            "Invalid codec archive inventory")
    run(TOOL / "llvm-ar", "x", archive, cwd=dest)
    return members


def restore(archive, directory, names, groups):
    directory.mkdir()
    output = directory / archive.name
    # The constructors address the virtual tables directly. STV_PROTECTED
    # keeps these references local while making the tables externally visible.
    flags = ["--set-symbol-visibility=" + n + ("=protected" if protected(n, groups) else "=default")
             for n in sorted(names)]
    subprocess.run([TOOL / "llvm-objcopy", *flags, archive, output], check=True, timeout=120)
    before, after = directory / "before", directory / "after"
    members = extract(archive, before)
    require(members == extract(output, after), "Changed codec archive members")
    definitions = []
    for member in members:
        definitions.extend(compare_objects(before / member, after / member, names, groups))
    require(sorted(definitions) == sorted(names), "Expected one real definition per restored name")
    return output


def link_command(build, archives, adapters, dest, names):
    # Reuse the configured NDK link, including its SONAME, library order and
    # 16 KiB flags. Never run the Ninja output through a shell.
    lines = run("ninja", "-C", build, "-t", "commands", "imagedecoder", capture=True).splitlines()
    argv = shlex.split(lines[-1])
    require(argv[:2] == [":", "&&"] and argv[-2:] == ["&&", ":"], "Unexpected link rule")
    argv = argv[2:-2]
    require(Path(argv[0]).resolve() == (TOOL / "clang++").resolve() and "-shared" in argv
            and argv.count("-o") == 1 and argv[argv.index("-o")+1] == LIB,
            "Expected a single Android decoder link")
    argv[argv.index("-o")+1] = str(dest)
    for src, replacement in archives.items():
        indexes = [i for i, arg in enumerate(argv) if arg.endswith(".a") and (build / arg).resolve() == src]
        require(len(indexes) == 1, "Missing or repeated static archive: " + str(src))
        argv[indexes[0]] = str(replacement)
    return [argv[0], *adapters, *("-Wl,-u," + s for s in sorted(names)), *argv[1:]]


def verify_delta(before, after, wanted):
    require(not before & wanted and after == before | wanted,
            "Unexpected export delta: missing " + str(sorted((before | wanted) - after)) +
            ", extra " + str(sorted(after - before - wanted)))


def fetch_headers(src, old, blobs, headers, prefix=""):
    run("git", "fetch", "--depth=1", "--no-tags", "origin", old, cwd=src)
    headers.mkdir(parents=True)
    for name, digest in blobs.items():
        data = subprocess.check_output(["git", "show", old + ":" + prefix + name], cwd=src)
        require(git_blob(data) == digest, "Changed historical header: " + name)
        (headers / name).parent.mkdir(parents=True, exist_ok=True)
        (headers / name).write_bytes(data)


def private_jpeg_dispatch(archive, expected):
    # Modern callers use private function pointers that old callers never
    # initialized. Rename definitions and every internal reference together.
    collisions = sorted(n for n in expected if n.startswith(
        ("jsimd_h1v", "jsimd_h2v", "jsimd_idct_", "jsimd_huff_encode_one_block_neon")))
    require(len(collisions) == 14, "Unexpected JPEG dispatch surface")
    return private_symbols(archive, collisions)


def private_symbols(archive, collisions):
    mapping = {name: "nimivue_" + name for name in collisions}
    output = archive.with_name("private.a")
    reverse = archive.with_name("roundtrip.a")
    for src, dst, renames in ((archive, output, mapping.items()),
                              (output, reverse, [(b, a) for a, b in mapping.items()])):
        flags = ["--redefine-sym=" + a + "=" + b for a, b in renames]
        run(TOOL / "llvm-objcopy", *flags, src, dst)
    require(hash_file(archive) == hash_file(reverse), "Codec archive rename is not reversible")

    def globals_by_member(path):
        lines = run(TOOL / "llvm-nm", "-g", "--no-sort", "--format=posix", path, capture=True)
        return [line.split() for line in lines.splitlines() if line.strip()]

    before = globals_by_member(archive)
    require(sorted(row[0] for row in before if len(row) > 1 and row[1] == "T"
                   and row[0] in mapping) == collisions, "Missing private codec definitions")
    require(all(row[0] not in mapping.values() for row in before), "Private codec name collision")
    renamed = [[mapping.get(name, name), *rest] for name, *rest in before]
    require(renamed == globals_by_member(output), "Codec internal references changed unexpectedly")
    return output, mapping


def pixel_runtime(root, archive, expected):
    caller, exe = root / "pixel.o", root / "pixel-test"
    run(TOOL / "aarch64-linux-android21-clang++", "-O1", "-std=c++17", "-c",
        HERE / "nimivue_image_hevc_pixels.cpp", "-o", caller)
    imports = run(TOOL / "llvm-nm", "-u", "--format=posix", caller, capture=True)
    require(expected == {line.split()[0] for line in imports.splitlines()},
            "Incomplete ARM64 HEVC pixel client")
    run("aarch64-linux-gnu-gcc", "-static", "-Wl,--gc-sections", caller, archive, "-o", exe)
    subprocess.run(["qemu-aarch64", exe], check=True, timeout=30)
    return {"caller_sha256": hash_file(caller), "archive_sha256": hash_file(archive),
            "arm64_imports": sorted(expected), "qemu_passed": True}


def jpeg_runtime(work, root, obj, archive, expected):
    client = root / "jpeg-caller.o"
    exe = root / "jpeg-test"
    run(TOOL / "aarch64-linux-android21-clang", "-I", root / "legacy",
        "-I", work / "jpeg-build", "-std=c11", "-Wall", "-Werror", "-O1",
        "-c", HERE / "nimivue_image_jpeg_test.c", "-o", client)
    imports = run(TOOL / "llvm-nm", "-u", "--format=posix", client, capture=True)
    require({line.split()[0] for line in imports.splitlines() if line.startswith("jsimd_")}
            == expected, "Incomplete historical ARM64 JPEG client")
    # Only the test binary uses a Linux C runtime. The two inputs below
    # are the same NDK objects used by the Android link.
    run("aarch64-linux-gnu-gcc", "-static", "-Wl,--gc-sections", client, obj, archive, "-o", exe)
    for mode in ("0", "1"):
        env = dict(os.environ, JSIMD_FORCENONE=mode, JSIMD_NOHUFFENC="0")
        args = ["disabled"] if mode == "1" else []
        subprocess.run(["qemu-aarch64", exe, *args], env=env, check=True, timeout=30)
    return {"caller_sha256": hash_file(client), "archive_sha256": hash_file(archive),
            "adapter_sha256": hash_file(obj), "qemu_neon": True, "qemu_simd_disabled": True}


def jpeg_probe(work, root, expected):
    src = work / "src/libjpeg-turbo"
    old = "fd93d98a959ac3700e2da07310a44867c9c46f03"
    blobs = {"jsimd.h": "6ae021a651df17ce325df78506d901d4e9c68d9d",
             "jsimddct.h": "55ee8cf67f56a03a105cf46d3e7500c77c278287",
             "jchuff.h": "21f17b89b098742f891c431b77b7673e55ec697c",
             "simd/arm/jchuff.h": "2fbd252b9b86b3c7cf5049a400b06dc8bd5a763a",
             "simd/jsimd.h": "a28754adb9d06fdb8fcd4e1ccb303780689ef665",
             "jdct.h": "0411a79bc0b9a86294b0dd75ea27b878e2d09e74",
             "jsamplecomp.h": "6594480f980e743c9cf512e3766ad2796e87668a",
             "jpeglib.h": "8c813097378e2a91e44579c0a6a55e5bb8f389fc",
             "jmorecfg.h": "89c7842c87169b5797b6750ba8c9d694cb2c1662"}
    fetch_headers(src, old, blobs, root / "legacy")
    # Isolate the historical declarations so their quoted jchuff.h include
    # resolves to the current table types for the adapter only.
    (root / "dispatch.h").write_bytes((root / "legacy/jsimd.h").read_bytes())
    flags = [TOOL / "aarch64-linux-android21-clang", "-I", root, "-I", work / "jpeg-build",
             "-I", src, "-I", src / "src", "-std=c11", "-Wall", "-Werror"]
    source = HERE / "nimivue_image_jpeg_compat.c"
    run(*flags, "-DLEGACY_LAYOUT", "-fsyntax-only", source)
    obj = root / "jpeg.o"
    run(*flags, "-Wmissing-prototypes", "-fPIC", "-O2", "-fstack-protector-strong",
        "-D_FORTIFY_SOURCE=2", "-c", source, "-o", obj)
    out = run(TOOL / "llvm-nm", "-g", "--defined-only", "--format=posix", obj, capture=True)
    require({row.split()[0] for row in out.splitlines()} == expected, "JPEG adapter exports differ")
    return obj, {"revision": old, "headers": blobs, "arm64_prototypes": sorted(expected)}


def probe(work, root, expected):
    # Fetch declarations only for the client. No historical implementation
    # is built into either the test or the Android shared object.
    from nimivue_image_host_runtime import sanitizer_env

    src = work / "src/libde265"
    old = "b578ae56eb2eb257e19158282c2af9d552565c1c"
    blobs = {"de265.h": "0016238e2725583bfb718acec9ad2151c553a3d7",
             "cabac.h": "e28aeeb7c43db9cc70c2719fb8da775469a7746d",
             "contextmodel.h": "cde83e1107c73982a520bbb6ef77970f9d2ab379",
             "threads.h": "2c743bcd66c6c7794cc450301ec38fee7c73aba8",
             "bitstream.h": "3100b431b73d2abefed670a5910db3b3ae03e367",
             "fallback-motion.h": "353ff772c5f5a43f281fb6fec295a962c4bb78fa"}
    blobs.update({"nal.h": "2bd85db1fd3b5e905898ab422a512aa3c8a1c0f7",
                  "nal-parser.h": "a63a7fd36511f035dc4610a61d5953da89bf5871",
                  "sei.cc": "978f7fb7f17e511f7f81506284e230a526d45079",
                  "decctx.h": "b2b63dea280da65ee67748cbd41981c6b27bb58f"})
    headers = root / "client/libde265"
    fetch_headers(src, old, blobs, headers, "libde265/")
    # Extract declarations only. In particular never compile the 1.0.9
    # parser, motion code or decoder as part of the current image.
    declarations = ['#define LIBDE265_CHECK_RESULT [[nodiscard]]', '#include "libde265/de265.h"', '#include "libde265/threads.h"',
                    '#include "libde265/nal.h"', '#include <vector>']
    for file, cls in (("nal-parser.h", "NAL_unit"), ("sei.cc", "raw_hash_data"),
                      ("decctx.h", "error_queue")):
        text = (headers / file).read_text()
        if cls == "error_queue":
            require("#define MAX_WARNINGS 20" in text, "Changed historical warning queue")
            declarations.append("#define MAX_WARNINGS 20")
        start = text.index("class " + cls + (" {" if cls == "NAL_unit" else "\n{"))
        declarations.append(text[start:text.index("\n};", start) + 3])
    (headers / "legacy-state.h").write_text("\n".join(declarations) + "\n")
    client = ["-std=c++17", "-I", headers.parent, "-I", work / "libde265-build",
              "-c", HERE / "nimivue_image_hevc_test.cpp", "-o"]
    arm = root / "consumer.o"
    run(TOOL / "aarch64-linux-android21-clang++", *client, arm)
    imports = run(TOOL / "llvm-nm", "-u", "--format=posix", arm, capture=True)
    require(expected <= {line.split()[0] for line in imports.splitlines()},
            "Historical ARM64 caller does not reference every adapter")
    constructor = HERE / "nimivue_image_hevc_state.cpp"
    ctor_flags = ["-fvisibility-inlines-hidden", "-fno-exceptions", "-I", headers.parent, "-I", work / "libde265-build", "-c", constructor, "-o"]
    run(TOOL / "aarch64-linux-android21-clang++", "-std=c++17", "-fPIC", "-O2",
        *ctor_flags, root / "table.o")
    flags = ["-O1", "-g", "-fno-omit-frame-pointer", "-fno-pie", "-fsanitize=address,undefined"]
    host, exe = root / "host.o", root / "test"
    run("clang++", *flags, *client, host)
    run("clang++", *flags, "-std=c++17", *ctor_flags, root / "host-table.o")
    run("clang++", *flags, "-std=c++17", "-no-pie", "-pthread", "-I", src,
        "-I", src / "libde265", "-I", work / "libde265-build", host, root / "host-table.o",
        HERE / "nimivue_image_hevc_compat.cpp", src / "libde265/fallback-motion.cc",
        src / "libde265/cabac.cc", src / "libde265/contextmodel.cc", "-o", exe)
    subprocess.run([exe], env=sanitizer_env(), timeout=30, check=True)
    return {"client_revision": old, "headers": blobs, "arm64_imports": sorted(expected),
            "host_asan_ubsan_passed": True}


def virtual_slots(path):
    rows = run(TOOL / "llvm-readelf", "--dyn-syms", "--wide", path, capture=True)
    addresses = {f[7]: int(f[1], 16) for line in rows.splitlines()
                 if len(f := line.split()) >= 8 and f[6].isdigit() and "CABAC_encoder" in f[7]}
    tables = {k: v for k, v in addresses.items() if k.startswith("_ZTV")}
    require(len(tables) == 4, "Missing CABAC virtual table")
    # The two bitstream destructor symbols are aliases. Different compiler
    # versions may use either name for the same non-deleting destructor.
    dtor = "_ZN23CABAC_encoder_bitstreamD"
    require(addresses[dtor + "1Ev"] == addresses[dtor + "2Ev"], "Destructor alias changed")
    relocs = run(TOOL / "llvm-readelf", "--relocations", "--wide", path, capture=True)
    names = {int(f[0], 16): f[4] for line in relocs.splitlines()
             if len(f := line.split()) >= 7 and f[2] == "R_AARCH64_ABS64" and f[5:7] == ["+", "0"]}
    return {name: [names[addr+i].replace(dtor+"2Ev", dtor+"1Ev") for i in range(8, 184, 8)]
            for name, addr in tables.items()}


def main(work, evidence):
    root, build = work / "codec-relink", work / "build"
    root.mkdir()
    groups = inventory()
    wanted = set.union(*groups.values())
    original, candidate = (work / part / LIB for part in ("original", "candidate"))
    control = hash_file(candidate)
    require(hash_file(original) == INPUTS["image"][-1][LIB] and
            control == json.loads((evidence / "LCMS-ABI.json").read_text())["candidate_sha256"],
            "Unexpected reference or control binary")
    require(wanted <= symbols(TOOL, original, True), "Target absent in original image")
    for codec, revision in PINS.items():
        require(SOURCES[codec][1] == revision == run("git", "-C", work / "src" / codec,
                "rev-parse", "HEAD", capture=True).strip(), "Codec pin changed: " + codec)
    tests = probe(work, root, groups["compat"] | groups["hevc_state"])
    jpeg, tests["jpeg"] = jpeg_probe(work, root, groups["jpeg_compat"])
    prefix = work / "image-static-prefix/lib"
    inputs = {"libde265": prefix / "libde265.a", "libjpeg": prefix / "libjpeg.a",
              "lcms": build / "lcms/build/liblcms2.a"}
    selected = {key: groups[key] for key in inputs}
    selected["lcms"] = groups["lcms"] | groups["lcms_plugins"] | groups["lcms_data"]
    selected["libde265"] = (groups["libde265"] | groups["cabac"] | groups["cabac_inline"] |
                             groups["cabac_rtti"] | groups["hevc_pixels"] | groups["hevc_tables"])
    archives = {src: restore(src, root / key, selected[key], groups) for key, src in inputs.items()}
    # Isolate the modern methods whose C++ names survived a layout change.
    current = inputs["libde265"]
    new_adapters = ("_ZN11error_queueC", "_ZN13raw_hash_dataC", "_ZN8NAL_unitC",
                    "_ZN8NAL_unit5clear", "_ZN8NAL_unit19insert", "_ZNK8NAL_unit24num")
    overlaps = sorted(n for n in groups["hevc_state"] if not n.startswith(new_adapters))
    require(len(overlaps) == 22, "Unexpected HEVC state collisions")
    archives[current], tests["private_state"] = private_symbols(archives[current], overlaps)
    tests["pixels"] = pixel_runtime(root, archives[current],
                                    groups["hevc_pixels"] | groups["hevc_tables"])
    src = inputs["libjpeg"]
    archives[src], tests["jpeg"]["private_dispatch"] = private_jpeg_dispatch(
        archives[src], groups["jpeg_compat"])
    tests["jpeg"]["runtime"] = jpeg_runtime(work, root, jpeg, archives[src], groups["jpeg_compat"])
    adapter = root / "compat.o"
    run(TOOL / "aarch64-linux-android21-clang++", "-std=c++17", "-fPIC", "-O2",
        "-fstack-protector-strong", "-D_FORTIFY_SOURCE=2", "-Wall", "-Werror",
        "-fno-exceptions", "-I", work / "src/libde265", "-I", work / "libde265-build",
        "-I" + str(work / "src/libde265/libde265"), "-c", HERE / "nimivue_image_hevc_compat.cpp",
        "-o", adapter)
    exported = set()
    for obj in (adapter, root / "table.o"):
        out = run(TOOL / "llvm-readelf", "--symbols", "--wide", obj, capture=True)
        for row in out.splitlines():
            f = row.split()
            if len(f) < 8 or not f[6].isdigit() or f[4] == "LOCAL":
                continue
            if f[4:6] == ["WEAK", "HIDDEN"] and "__throw_" in f[7]:
                continue  # Inline libc++ allocation helpers in the caller's vector.
            require(f[3] == "FUNC" and f[4] in ("GLOBAL", "WEAK") and f[5] == "DEFAULT",
                    "Unexpected adapter symbol: " + f[7])
            exported.add(f[7])
    expected = groups["compat"] | groups["hevc_state"]
    require(exported == expected, "Adapter exports differ: " + str(sorted(exported ^ expected)))
    rebuilt = root / LIB
    cmd = link_command(build, archives, [adapter, jpeg, root / "table.o"], rebuilt, wanted)
    subprocess.run(cmd, check=True, cwd=build, timeout=180)
    verify_delta(symbols(TOOL, candidate, True), symbols(TOOL, rebuilt, True), wanted)
    table = run(TOOL / "llvm-readelf", "--dyn-syms", "--wide", rebuilt, capture=True)
    functions = {f[7] for row in table.splitlines() if len(f := row.split()) >= 8 and
                 f[3] == "FUNC" and f[4] in ("GLOBAL", "WEAK") and f[5] == ("PROTECTED" if protected(f[7], groups) else "DEFAULT")
                 and f[6].isdigit() and int(f[2]) > 0}
    metadata = objects(groups)
    def exported_objects(path):
        rows = run(TOOL / "llvm-readelf", "--dyn-syms", "--wide", path, capture=True)
        return {f[7]: int(f[2]) for line in rows.splitlines() if len(f := line.split()) >= 8
                and f[7] in metadata and f[3] == "OBJECT" and f[5] in ("DEFAULT", "PROTECTED") and
                f[6].isdigit() and int(f[2]) > 0}

    original_objects = exported_objects(original)
    require(set(original_objects) == metadata and exported_objects(rebuilt) == original_objects,
            "Codec object missing or changed size")
    slots = virtual_slots(original)
    require(virtual_slots(rebuilt) == slots, "CABAC dispatch changed")
    require(wanted - metadata <= functions and dynamic(TOOL, candidate) == dynamic(TOOL, rebuilt),
            "Function exports or dynamic dependencies changed")
    check_functions(rebuilt)
    heif.preflight(work / "src/libheif", build, work, evidence, TOOL)
    heif.verify(rebuilt, evidence, TOOL)
    jxl.verify(rebuilt, evidence, TOOL)
    candidate.write_bytes(rebuilt.read_bytes())
    dump(evidence / "CODEC-ABI.json", {
        "control_sha256": control, "candidate_sha256": hash_file(candidate),
        "sources": PINS, "restored": sorted(wanted),
        "cabac_objects": {n: original_objects[n] for n in groups["cabac_rtti"]},
        "hevc_tables": {n: original_objects[n] for n in groups["hevc_tables"]},
        "lcms_objects": {n: original_objects[n] for n in groups["lcms_data"]},
        "cabac_slots": slots, "release_approved": False,
        "archives": {src.name: [hash_file(src), hash_file(dst)] for src, dst in archives.items()},
        "adapter_sha256": [hash_file(adapter), hash_file(jpeg), hash_file(root / "table.o")], "tests": tests,
    })
    print("Restored", len(wanted), "additional exports. All control exports retained.")


if __name__ == "__main__":
    main(*(Path(a).resolve() for a in sys.argv[1:]))
