#!/usr/bin/env python3
"""Restore real PPMd8 entry points without changing the current decoder.

Libarchive 3.8.8 made these functions static. The original Android 1.1.4
binary exported them. Only their linkage changes here; the new decoder,
current struct layouts, and all upstream fixes remain in use.
"""
import binascii
import hashlib
import io
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib

from nimivue_anet_compat import git_blob
from nimivue_native_backports import checked_file, edit_exact

HERE = pathlib.Path(__file__).resolve().parent
SOURCE = "libarchive/archive_ppmd8.c"
SOURCE_BLOB = "04b1c0c3e1657598ea4ab67f6de4cb54a12d7064"
SOURCE_COMMIT = "7219b0134d771dc4b51bf86b4d01761b87398b1b"
LEGACY_COMMIT = "b439d586f53911c84be5e380445a8a259e19114c"
DECLARATIONS = (
    "void Ppmd8_Construct(CPpmd8 *p)",
    "void Ppmd8_Free(CPpmd8 *p)",
    "Bool Ppmd8_Alloc(CPpmd8 *p, UInt32 size)",
    "void Ppmd8_Init(CPpmd8 *p, unsigned maxOrder, unsigned restoreMethod)",
    "CPpmd_See *Ppmd8_MakeEscFreq(CPpmd8 *p, unsigned numMasked1, UInt32 *escFreq)",
    "void Ppmd8_Update1(CPpmd8 *p)",
    "void Ppmd8_Update1_0(CPpmd8 *p)",
    "void Ppmd8_UpdateBin(CPpmd8 *p)",
    "void Ppmd8_Update2(CPpmd8 *p)",
    "Bool Ppmd8_RangeDec_Init(CPpmd8 *p)",
    "int Ppmd8_DecodeSymbol(CPpmd8 *p)",
)
EXPORTS = tuple(re.search(r"(Ppmd8_\w+)\(", value)[1] for value in DECLARATIONS)
HEADERS = {
    "archive_ppmd8_private.h": "f0493de04623208430e1af48ed57a256273ca04c",
    "archive_ppmd_private.h": "bc525b47e52b8860ade06e94fc2322e324fe5285",
}
LEGACY_HEADERS = {
    "archive_ppmd8_private.h": "454b75f41f2517578d1eda65f321ffe3a7eb9b6e",
    "archive_ppmd_private.h": "582803e5fd0f77064df9b0be577e12902d049fb5",
}
FIXTURES = {
    "test_read_format_zip_ppmd8.zipx.uu": "cdbf0f44899d15d19d7b88d93fdf4900547fb7d0",
    "test_read_format_zip_ppmd8_multi.zipx.uu": "6fadcea64931120509e72032d5bad405ffb6707f",
}


def restore_ppmd8_exports(text):
    for declaration in DECLARATIONS:
        text = edit_exact(text, "static " + declaration + "\n{", declaration + "\n{")
    return text


def require_blob(path, expected):
    content = path.read_bytes()
    if git_blob(content) != expected:
        raise ValueError("Unreviewed PPMd source or test fixture: " + str(path))
    return content


def patch(root):
    for name, expected in HEADERS.items():
        require_blob(root / "libarchive" / name, expected)
    checked_file(root, SOURCE, SOURCE_BLOB, restore_ppmd8_exports)


CONFIG = """#define HAVE_STDINT_H 1
#define HAVE_INTTYPES_H 1
#define HAVE_SYS_TYPES_H 1
#define HAVE_STDLIB_H 1
#define HAVE_STRING_H 1
#define HAVE_WCHAR_H 1
#define HAVE_DECL_SIZE_MAX 1
#define HAVE_DECL_SSIZE_MAX 1
#define HAVE_DECL_UINT32_MAX 1
#define HAVE_DECL_INT32_MAX 1
#define HAVE_DECL_INT32_MIN 1
#define HAVE_DECL_UINT64_MAX 1
#define HAVE_DECL_INT64_MAX 1
#define HAVE_DECL_INT64_MIN 1
#define HAVE_DECL_UINTMAX_MAX 1
#define HAVE_DECL_INTMAX_MAX 1
#define HAVE_DECL_INTMAX_MIN 1
"""

LAYOUT_FIELDS = {
    "CPpmd8": ("MinContext", "MaxContext", "FoundState", "OrderFall", "InitEsc",
               "PrevSuccess", "MaxOrder", "RunLength", "InitRL", "Size", "GlueCount",
               "Base", "LoUnit", "HiUnit", "Text", "UnitsStart", "AlignOffset",
               "RestoreMethod", "Range", "Code", "Low", "Stream", "Indx2Units",
               "Units2Indx", "FreeList", "Stamps", "NS2BSIndx", "NS2Indx",
               "DummySee", "See", "BinSumm"),
    "CPpmd8_Context": ("NumStats", "Flags", "SummFreq", "Stats", "Suffix"),
    "CPpmd_State": ("Symbol", "Freq", "SuccessorLow", "SuccessorHigh"),
    "CPpmd_See": ("Summ", "Shift", "Count"),
    "IByteIn": ("a", "Read"),
    "IByteOut": ("a", "Write"),
}

HARNESS = r'''
#include "archive_platform.h"
#include "archive_ppmd8_private.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct input {
    IByteIn stream;
    unsigned char data[65536];
    size_t size, position;
    int exhausted;
};
static Byte read_byte(void *opaque) {
    struct input *input = opaque;
    if (input->position == input->size) {
        input->exhausted = 1;
        return 0;
    }
    return input->data[input->position++];
}
int main(int argc, char **argv) {
    struct { uint64_t before; CPpmd8 context; uint64_t after; } guard;
    struct input input = {0};
    size_t expected, written = 0;
    unsigned parameters, order, memory, restore;
    int symbol;
    if (argc != 2) return 2;
    expected = strtoul(argv[1], NULL, 10);
    if (expected > 1048576) return 3;
    input.size = fread(input.data, 1, sizeof(input.data), stdin);
    if (input.size < 6 || input.size == sizeof(input.data)) return 4;
    parameters = input.data[0] | (input.data[1] << 8);
    order = (parameters & 15) + 1;
    memory = (((parameters >> 4) & 255) + 1) << 20;
    restore = parameters >> 12;
    if (order < 2 || restore > 1) return 5;
    memset(&guard, 0, sizeof(guard));
    guard.before = guard.after = UINT64_C(0x71b6fc8ed49a3205);
    input.position = 2;
    input.stream.Read = read_byte;
    Ppmd8_Construct(&guard.context);
    guard.context.Stream.In = &input.stream;
    if (!Ppmd8_Alloc(&guard.context, memory)) return 6;
    if (!Ppmd8_RangeDec_Init(&guard.context)) return 7;
    Ppmd8_Init(&guard.context, order, restore);
    while ((symbol = Ppmd8_DecodeSymbol(&guard.context)) >= 0) {
        if (written++ >= expected || input.exhausted) return 8;
        if (putchar(symbol) == EOF) return 9;
    }
    Ppmd8_Free(&guard.context);
    if (guard.context.Base != NULL || guard.context.Size != 0) return 10;
    if (guard.before != UINT64_C(0x71b6fc8ed49a3205) ||
        guard.after != UINT64_C(0x71b6fc8ed49a3205)) return 11;
    if (symbol != -1 || written != expected || input.exhausted) return 12;
    return 0;
}
'''


def command(*args, **kwargs):
    result = subprocess.run(list(map(str, args)), check=True, capture_output=True, **kwargs)
    return result.stdout


def layout_program():
    text = ('#include "archive_platform.h"\n#include "archive_ppmd8_private.h"\n'
            '#include <stddef.h>\n#include <stdio.h>\nint main(void) {\n')
    for typename, fields in LAYOUT_FIELDS.items():
        text += f'printf("{typename} %zu\\n", sizeof({typename}));\n'
        for field in fields:
            text += (f'printf("{typename}.{field} %zu %zu\\n", '
                     f'offsetof({typename}, {field}), sizeof((({typename} *)0)->{field}));\n')
    return text + 'return 0;\n}\n'


def decode_uu(data):
    lines = data.splitlines()
    if not lines[0].startswith(b"begin ") or lines[-1] != b"end":
        raise ValueError("Unexpected upstream uuencode fixture")
    return b"".join(binascii.a2b_uu(line) for line in lines[1:-1] if line)


def verify_source(root, evidence=None):
    """Build the actual patched source and execute a caller using 1.1.4 headers.

    This is a native LP64 test. Android ARM64 ELF and full-library ABI checks
    remain mandatory in the caller; this report never overrides those gates.
    """
    fixture_dir = HERE / "fixtures/archive_ppmd8_1_1_4"
    for name, expected in LEGACY_HEADERS.items():
        require_blob(fixture_dir / name, expected)
    for name, expected in HEADERS.items():
        require_blob(root / "libarchive" / name, expected)
    fixtures = {name: decode_uu(require_blob(root / "libarchive/test" / name, expected))
                for name, expected in FIXTURES.items()}
    if struct.calcsize("P") != 8:
        raise ValueError("PPMd8 compatibility verification requires a 64-bit host")
    compiler = shutil.which("cc")
    if compiler is None:
        raise ValueError("A host C compiler is required for PPMd8 compatibility verification")
    result = {"scope": "Real PPMd8 exports and legacy-header host decoding; no full ABI or Android runtime clearance.",
              "source_commit": SOURCE_COMMIT, "source_blob": SOURCE_BLOB,
              "legacy_header_commit": LEGACY_COMMIT, "exports": sorted(EXPORTS),
              "source_sha256_after": hashlib.sha256((root / SOURCE).read_bytes()).hexdigest(),
              "fixture_results": [], "passed": False}
    with tempfile.TemporaryDirectory(prefix="nimivue-ppmd8-") as temp_name:
        temp = pathlib.Path(temp_name)
        (temp / "config.h").write_text(CONFIG)
        (temp / "layout.c").write_text(layout_program())
        (temp / "caller.c").write_text(HARNESS)
        common = [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                  "-DHAVE_CONFIG_H", "-I" + str(temp)]
        current = ["-I" + str(root / "libarchive")]
        legacy = ["-I" + str(fixture_dir)] + current
        layouts = []
        for name, includes in (("current", current), ("legacy", legacy)):
            command(*common, *includes, temp / "layout.c", "-o", temp / name)
            layouts.append(command(temp / name).decode())
        if layouts[0] != layouts[1]:
            raise ValueError("PPMd8 legacy/current context layout changed")
        result["layout"] = dict(line.split(" ", 1) for line in layouts[0].splitlines())
        library = temp / "libppmd8-compat.so"
        command(*common, *current, "-shared", "-fPIC", "-flto", "-ffunction-sections",
                "-fdata-sections", "-Wl,--gc-sections", root / SOURCE, "-o", library)
        exported = {line.split()[-1] for line in command("nm", "-D", "--defined-only", library).decode().splitlines()}
        missing = sorted(set(EXPORTS) - exported)
        if missing:
            raise ValueError("PPMd8 entry points absent from actual shared library: " + str(missing))
        command(*common, *legacy, temp / "caller.c", "-L" + str(temp), "-lppmd8-compat",
                "-Wl,-rpath," + str(temp), "-o", temp / "caller")
        expected_crcs = {"vimrc": 0xBA8E3BAA, "smartd.conf": 0x8DD7379E, "ts.conf": 0x7AE59B31}
        for name, data in fixtures.items():
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for item in archive.infolist():
                    if item.compress_type != 98 or item.CRC != expected_crcs.get(item.filename):
                        raise ValueError("Unexpected upstream PPMd8 known-answer fixture")
                    offset = item.header_offset
                    filename_size, extra_size = struct.unpack_from("<HH", data, offset + 26)
                    start = offset + 30 + filename_size + extra_size
                    payload = data[start:start + item.compress_size]
                    output = command(temp / "caller", item.file_size, input=payload, timeout=10)
                    crc = zlib.crc32(output)
                    if len(output) != item.file_size or crc != item.CRC:
                        raise ValueError("PPMd8 legacy caller decoded incorrect bytes")
                    result["fixture_results"].append({"fixture": name, "entry": item.filename,
                                                       "length": len(output), "crc32": f"{crc:08x}"})
        result["passed"] = True
    if evidence is not None:
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "ARCHIVE-PPMD8-COMPATIBILITY.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def prepare(android_root, evidence):
    root = android_root / "library/src/main/jni/external/libarchive"
    patch(root)
    result = verify_source(root, evidence)
    print(f"PPMd8: restored {len(EXPORTS)} real exports; verified {len(result['fixture_results'])} legacy-header decodes.")


class Tests(unittest.TestCase):
    def test_exact_context_required(self):
        source = "\n".join("static " + value + "\n{\n}\n" for value in DECLARATIONS)
        patched = restore_ppmd8_exports(source)
        self.assertNotIn("static ", patched)
        for bad in (source + "static " + DECLARATIONS[0] + "\n{\n}\n",
                    source.replace(DECLARATIONS[-1], "int replacement(CPpmd8 *p)")):
            with self.assertRaises(ValueError):
                restore_ppmd8_exports(bad)

    def test_unreviewed_source_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root = pathlib.Path(name)
            (root / "libarchive").mkdir()
            for header in HEADERS:
                (root / "libarchive" / header).write_text("unreviewed header")
            with self.assertRaises(ValueError):
                patch(root)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv) == 4 and sys.argv[1] == "--verify-source":
        # Copy only for this standalone integration test. The production hook
        # patches the reviewed checkout once, before the Android build.
        source, evidence = map(pathlib.Path, sys.argv[2:])
        with tempfile.TemporaryDirectory(prefix="nimivue-ppmd8-source-") as name:
            root = pathlib.Path(name)
            shutil.copytree(source / "libarchive", root / "libarchive")
            patch(root)
            print(json.dumps(verify_source(root, evidence), indent=2, sort_keys=True))
    else:
        raise SystemExit("Usage: --self-test | --verify-source LIBARCHIVE_ROOT EVIDENCE_DIR")
