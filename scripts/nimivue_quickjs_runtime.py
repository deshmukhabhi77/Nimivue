#!/usr/bin/env python3
"""Keep legacy exports using the real, current NDK runtime implementation.

Only visibility entries for three symbol names are restored in a private
copy of NDK28's libc++abi archive. This includes their definitions and
references. Every other ELF section and symbol is compared.
No instructions, relocations, function bodies or ELF load segments change.
The final Android library is linked normally with 16 KiB page settings.
"""
import hashlib
import json
import pathlib
import struct
import subprocess

RUNTIME_SHA256 = "da34de171d83e7e9fb0d7b99ce9b0ac88ce5368dd3b581efe13971ef6152edbe"
EXPORTS = (
    "_ZN10__cxxabiv119__getExceptionClassEPK17_Unwind_Exception",
    "_ZN10__cxxabiv119__setExceptionClassEP17_Unwind_Exceptionm",
    "_ZN10__cxxabiv121__isOurExceptionClassEPK17_Unwind_Exception",
)
BAD_FUNCTION_DELETE = "_ZNSt6__ndk117bad_function_callD0Ev"
LINKER_SCRIPT = '''SECTIONS {
  __bss_start = ADDR(.bss);
  __bss_start__ = ADDR(.bss);
  __bss_end__ = ADDR(.bss) + SIZEOF(.bss);
  _bss_end__ = ADDR(.bss) + SIZEOF(.bss);
  __end__ = ADDR(.bss) + SIZEOF(.bss);
  _end = ADDR(.bss) + SIZEOF(.bss);
  _edata = ADDR(.data) + SIZEOF(.data);
}
INSERT AFTER .bss;
'''


def run(*args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, timeout=90,
                          capture_output=True, **kwargs).stdout


def elf_sections(path):
    data = path.read_bytes()
    if data[:6] != b"\x7fELF\x02\x01" or len(data) < 64:
        raise ValueError("Expected an ELF64 little-endian runtime object")
    header = struct.unpack_from("<16sHHIQQQIHHHHHH", data)
    if header[1] != 1 or header[2] != 183 or header[11] != 64:
        raise ValueError("Expected a relocatable AArch64 runtime object")
    off, count, names = header[6], header[12], header[13]
    if not count or names >= count or off + count * 64 > len(data):
        raise ValueError("Malformed runtime section table")
    headers = [struct.unpack_from("<IIQQQQIIQQ", data, off + i * 64) for i in range(count)]
    def payload(h):
        if h[1] == 8: return b""  # SHT_NOBITS: size remains checked below.
        if h[4] + h[5] > len(data): raise ValueError("Truncated runtime section")
        return data[h[4]:h[4] + h[5]]
    strings = payload(headers[names])
    result = []
    for h in headers:
        end = strings.find(b"\0", h[0])
        if end < 0: raise ValueError("Malformed section name")
        result.append({"name": strings[h[0]:end].decode(), "header": h, "data": payload(h)})
    return result


def verify_visibility_only(before, after):
    old, new = elf_sections(before), elf_sections(after)
    if len(old) != len(new): raise ValueError("Runtime object section inventory changed")
    changes = []
    for a, b in zip(old, new):
        ha, hb = a["header"], b["header"]
        # Offsets can be rewritten by objcopy; semantic section metadata cannot.
        if a["name"] != b["name"] or ha[:4] + ha[5:] != hb[:4] + hb[5:]:
            raise ValueError("Runtime object section metadata changed")
        if a["data"] == b["data"]: continue
        if ha[1] != 2 or ha[9] != 24:  # SHT_SYMTAB / Elf64_Sym
            raise ValueError("Runtime instructions, data, strings or relocations changed")
        strings = old[ha[6]]["data"]
        for i in range(0, len(a["data"]), 24):
            x, y = a["data"][i:i+24], b["data"][i:i+24]
            if x == y: continue
            name = struct.unpack_from("<I", x)[0]
            end = strings.find(b"\0", name)
            symbol = strings[name:end].decode()
            if symbol not in EXPORTS or x[:5] != y[:5] or x[6:] != y[6:] or x[5] != 2 or y[5] != 0:
                raise ValueError("Unreviewed runtime symbol change: " + symbol)
            changes.append({"symbol": symbol, "defined": struct.unpack_from("<H", x, 6)[0] != 0})
    return changes


def prepare(ndk, work, evidence):
    ndk, work, evidence = map(pathlib.Path, (ndk, work, evidence))
    if "Pkg.Revision = 28.2.13676358\n" not in (ndk / "source.properties").read_text():
        raise ValueError("Unreviewed Android native toolchain")
    tool = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    original = tool.parent / "sysroot/usr/lib/aarch64-linux-android/libc++abi.a"
    if hashlib.sha256(original.read_bytes()).hexdigest() != RUNTIME_SHA256:
        raise ValueError("Current NDK C++ runtime differs from verified input")
    root = work / "runtime-exports"
    root.mkdir()
    candidate = root / "libc++abi-exports.a"
    run(tool / "llvm-objcopy", *("--set-symbol-visibility=" + s + "=default" for s in EXPORTS),
        original, candidate)
    objects = []
    for label, archive in (("original", original), ("restored", candidate)):
        directory = root / label
        directory.mkdir()
        names = run(tool / "llvm-ar", "t", archive).decode().splitlines()
        if len(names) != len(set(names)) or any(pathlib.PurePosixPath(n).name != n for n in names):
            raise ValueError("Unexpected runtime archive member names")
        run(tool / "llvm-ar", "x", archive, cwd=directory)
        objects.append({name: directory / name for name in names})
    if set(objects[0]) != set(objects[1]): raise ValueError("Runtime archive membership changed")
    changes = []
    for name in sorted(objects[0]):
        changes += [{"object": name, **x} for x in verify_visibility_only(objects[0][name], objects[1][name])]
    definitions = [x["symbol"] for x in changes if x["defined"]]
    if sorted(definitions) != sorted(EXPORTS): raise ValueError("Expected exactly three restored runtime definitions")
    script = root / "legacy-boundaries.ld"
    script.write_text(LINKER_SCRIPT)
    report = {"ndk_revision": "28.2.13676358", "input_sha256": RUNTIME_SHA256,
              "output_sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
              "visibility_changes": changes, "all_other_sections_and_symbols_identical": True,
              "object_count": len(objects[0]), "deleting_destructor": BAD_FUNCTION_DELETE,
              "linker_boundaries": "Real .data/.bss addresses; validated again after final link"}
    (evidence / "QUICKJS-RUNTIME-EXPORTS.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return candidate, script


def verify_boundaries(tool, binary):
    sections = run(tool / "llvm-readelf", "--sections", "--wide", binary).decode()
    symbols = run(tool / "llvm-nm", "--dynamic", "--defined-only", "--format=posix", binary).decode()
    import re
    found = {}
    for name in (".data", ".bss"):
        m = re.search(r"\]\s+" + re.escape(name) + r"\s+\S+\s+([0-9a-fA-F]+)\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)", sections)
        if not m: raise ValueError("Expected final ELF section: " + name)
        found[name] = tuple(int(x, 16) for x in m.groups())
    actual = {x[0]: int(x[2], 16) for line in symbols.splitlines() if len(x := line.split()) >= 3}
    start, size = found[".bss"]
    expected = {"__bss_start": start, "__bss_start__": start,
                "__bss_end__": start+size, "_bss_end__": start+size,
                "__end__": start+size, "_end": start+size,
                "_edata": sum(found[".data"])}
    if any(actual.get(k) != v for k,v in expected.items()):
        raise ValueError("Legacy runtime boundary export does not match real allocated section")
    if not set(EXPORTS + (BAD_FUNCTION_DELETE,)) <= set(actual):
        raise ValueError("Required real C++ runtime implementation not exported")
    return expected
