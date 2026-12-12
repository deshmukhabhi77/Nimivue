#!/usr/bin/env python3
"""Inspect every packaged ARM64 ELF PT_LOAD segment; never modify binaries."""
import hashlib
import json
import pathlib
import re
import struct
import sys
import unittest
import zipfile

PAGE = 16384
EH = struct.Struct("<HHIQQQIHHHHHH")
PH = struct.Struct("<IIQQQQQQ")


def inspect_elf(data):
    if len(data) < 64 or data[:7] != b"\x7fELF\x02\x01\x01":
        raise ValueError("Not a little-endian ELF64")
    typ, machine, version, _, phoff, _, _, ehsize, entsize, count, _, _, _ = EH.unpack_from(data, 16)
    if typ != 3 or machine != 183 or version != 1 or ehsize != 64:
        raise ValueError("Expected AArch64 shared ELF")
    if entsize != PH.size or not count or count == 65535 or phoff < ehsize or phoff + entsize * count > len(data):
        raise ValueError("Invalid ELF program header table")
    loads = []
    for index in range(count):
        kind, flags, offset, vaddr, _, filesz, memsz, align = PH.unpack_from(data, phoff + index * entsize)
        if kind != 1:
            continue
        ok = (align >= PAGE and not align & (align - 1) and
              offset % align == vaddr % align and
              offset % PAGE == vaddr % PAGE and filesz <= memsz and
              offset + filesz <= len(data))
        loads.append({"index": index, "offset": offset, "vaddr": vaddr,
                      "filesz": filesz, "memsz": memsz, "flags": flags,
                      "alignment": align, "passed": bool(ok)})
    if not loads:
        raise ValueError("No PT_LOAD segments")
    return loads


def inspect_apk(apk, output):
    report = {"apk_sha256": hashlib.file_digest(apk.open("rb"), "sha256").hexdigest(),
              "page_size": PAGE, "scope": "Static ELF alignment only; 16 KB runtime still requires device testing",
              "libraries": [], "passed": False}
    try:
        with zipfile.ZipFile(apk) as archive:
            entries = [i for i in archive.infolist() if i.filename.startswith("lib/") and i.filename.endswith(".so")]
            names = [i.filename for i in entries]
            if len(names) != 23 or len(set(names)) != 23 or not all(re.fullmatch(r"lib/arm64-v8a/[^/]+\.so", n) for n in names):
                raise ValueError("Unexpected ARM64 native inventory")
            for entry in sorted(entries, key=lambda e: e.filename):
                data = archive.read(entry)
                row = {"entry": entry.filename, "sha256": hashlib.sha256(data).hexdigest()}
                try:
                    row["segments"] = inspect_elf(data)
                    row["passed"] = all(s["passed"] for s in row["segments"])
                except (ValueError, struct.error) as exc:
                    row.update(passed=False, error=str(exc))
                report["libraries"].append(row)
            report["passed"] = all(r["passed"] for r in report["libraries"])
    finally:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2) + "\n")
    failed = [r["entry"] for r in report["libraries"] if not r["passed"]]
    print("16 KB ELF alignment:", len(report["libraries"]) - len(failed), "/", len(report["libraries"]), "passed")
    if not report["passed"]:
        raise SystemExit("ELF gate failed: " + ", ".join(failed))


class Tests(unittest.TestCase):
    def sample(self, align=PAGE, offset=0, vaddr=0, machine=183, size=128):
        ident = b"\x7fELF\x02\x01\x01" + b"\0" * 9
        header = EH.pack(3, machine, 1, 0, 64, 0, 0, 64, PH.size, 1, 0, 0, 0)
        program = PH.pack(1, 5, offset, vaddr, 0, size, size, align)
        return (ident + header + program).ljust(256, b"\0")

    def test_valid(self):
        self.assertTrue(inspect_elf(self.sample())[0]["passed"])

    def test_4k(self):
        self.assertFalse(inspect_elf(self.sample(4096))[0]["passed"])

    def test_incongruent(self):
        self.assertFalse(inspect_elf(self.sample(vaddr=4096))[0]["passed"])

    def test_bad_alignment(self):
        self.assertFalse(inspect_elf(self.sample(24576))[0]["passed"])

    def test_bad_extent(self):
        self.assertFalse(inspect_elf(self.sample(size=300))[0]["passed"])

    def test_invalid_elf(self):
        for data in (b"", self.sample(machine=62), self.sample()[:90]):
            with self.assertRaises(ValueError):
                inspect_elf(data)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv) == 3:
        inspect_apk(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
    else:
        raise SystemExit("Usage: nimivue_elf_alignment.py APK REPORT | --self-test")
