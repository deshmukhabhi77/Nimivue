#!/usr/bin/env python3
"""Relink the isolated image trial with selected original Little CMS functions.

Keep the unmodified 12.2.2 build as a control. Only the current implementation
is linked. The old headers are used exclusively in a separate ABI probe.
"""
import hashlib
import json
import nimivue_image_lcms_context as context
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from nimivue_16k_candidates import CMAKE, INPUTS, NDK, SOURCES, dump, hash_file, run
from nimivue_anet_compat import git_blob
from nimivue_native_integration import symbols
from nimivue_native_backports import checked_file, edit_exact
from nimivue_image_host_runtime import sanitizer_env
import nimivue_heif_public_abi as heif
import nimivue_jxl_public_abi as jxl

TOOL = NDK / "toolchains/llvm/prebuilt/linux-x86_64/bin"
LIB = "libimagedecoder.so"
OLD = "453bafeb85b4ef96498866b7a8eadcc74dff9223"  # lcms2.16
NEW = "7717fce0d85447ef3b2df0cca2e99207c15eeecd"  # lcms2.20
INTERNAL = "src/lcms2_internal.h"
HEADERS = {
    "include/lcms2.h": ("7c720477c6409372d44dc216ba0a94b53b425cca", "e2d8978cc07f4aa50649439959f4e26e62574bc1"),
    "include/lcms2_plugin.h": ("d232af3df806233b4ba5b741e91b73e8f5a4e192", "847e2c7e7eb6daa39b1833fb56a70ac4ea36be27"),
    INTERNAL: ("8e78a71e6e953cf4f3f28a7dea04c0acc1e8b97e", "954933a430d7e38a330da83d00d9dd6bfaeb25dd"),
}
# Only scalars, public structures and opaque handles. In particular the
# private context and ICC profile layouts changed between these revisions.
NAMES = frozenset("""
_cmsAdaptationMatrix _cmsBuildRGB2XYZtransferMatrix _cmsReadCHAD
_cmsReadMediaWhitePoint _cmsEndPointsBySpace _cmsFormatterIs8bit
_cmsFormatterIsFloat _cmsTagSignature2String _cmsGetTagTrueType
_cmsReadProfileSequence _cmsWriteProfileSequence _cmsCompileProfileSequence
_cmsStageAllocLabPrelin _cmsStageAllocLabV2ToV4curves _cmsStageClipNegatives
_cmsStageGetPtrToCurveSet _cmsStageNormalizeFromLabFloat
_cmsStageNormalizeFromXyzFloat _cmsStageNormalizeToLabFloat
_cmsStageNormalizeToXyzFloat _cmsBuildKToneCurve _cmsLinkProfiles
""".split())
PATCHED = ("cmslut.c", "cmsio1.c", "cmserr.c", "cmsplugin.c", "cmstypes.c")
FIELDS = {
    "cmsInterpParams": "ContextID dwFlags nInputs nOutputs nSamples Domain opta Table Interpolation",
    "cmsTagDescriptor": "ElemCount nSupportedTypes SupportedTypes DecideType",
    "cmsTagTypeHandler": "Signature ReadPtr WritePtr DupPtr FreePtr ContextID ICCVersion",
    "cmsStride": "BytesPerLineIn BytesPerLineOut BytesPerPlaneIn BytesPerPlaneOut",
    "_cmsTRANSFORM": "InputFormat OutputFormat dwOriginalFlags ContextID",
    "_cmsMemPluginChunkType": "MallocPtr MallocZeroPtr FreePtr ReallocPtr CallocPtr DupPtr",
    "_cmsSubAllocator": "ContextID h",
    "cmsVideoSignalType": "ColourPrimaries TransferCharacteristics MatrixCoefficients VideoFullRangeFlag",
    "cmsMHC2Type": "CurveEntries RedCurve GreenCurve BlueCurve MinLuminance PeakLuminance XYZ2XYZmatrix",
    "cmsMAT3": "v", "cmsVEC3": "n", "cmsCIEXYZ": "X Y Z", "cmsCIExyY": "x y Y",
    "cmsCIExyYTRIPLE": "Red Green Blue", "cmsSEQ": "n ContextID seq",
    "cmsPSEQDESC": "deviceMfg deviceModel attributes technology ProfileID Manufacturer Model Description",
}


def declarations(text):
    result = {}
    for name in sorted(NAMES):
        matches = re.findall(r"^\w+\*{0,2}[ \t]+" + name + r"\s*\([^;{}]*\);", text, re.M)
        if len(matches) != 1:
            raise ValueError("Expected one declaration for " + name)
        result[name] = matches[0]
    return result


def restore(old, new):
    before, after = declarations(old), declarations(new)
    for name, decl in after.items():
        if before[name].split() != decl.split():
            raise ValueError("Changed Little CMS declaration: " + name)
        new = new.replace(decl, '__attribute__((visibility("default"))) ' + decl, 1)
    return new


def layout(root, headers):
    for name, data in headers.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    expr = context.measurements()
    for typ, fields in FIELDS.items():
        expr.extend([f"sizeof({typ})", f"_Alignof({typ})"])
        expr.extend(f"offsetof({typ}, {field})" for field in fields.split())
    code = ('#include <stddef.h>\n#include <stdint.h>\n#include "src/lcms2_internal.h"\n'
            '__attribute__((used,section(".lcms_layout"))) const uint64_t layout[] = {\n'
            + ",\n".join(expr) + "\n};\n")
    (root / "probe.c").write_text(code)
    run(TOOL / "aarch64-linux-android21-clang", "-std=c11", "-Werror", "-Iinclude",
        "-c", "probe.c", "-o", "probe.o", cwd=root)
    run(TOOL / "llvm-objcopy", "--dump-section=.lcms_layout=layout.bin", "probe.o", cwd=root)
    data = (root / "layout.bin").read_bytes()
    if len(data) != 8 * len(expr):
        raise ValueError("Incomplete ARM64 Little CMS layout measurements")
    return data


def fix_ownership(source):
    # The stage constructor duplicates all three curves. Free the originals
    # even if allocation fails. The profile sequence already owns a copy of
    # each description before it merges the profile ID tag.
    original = "    return cmsStageAllocToneCurves(ContextID, 3, LabTable);"
    replacement = """    cmsStage* stage = NULL;
    if (LabTable[0] && LabTable[1] && LabTable[2])
        stage = cmsStageAllocToneCurves(ContextID, 3, LabTable);
    cmsFreeToneCurveTriple(LabTable);
    return stage;"""
    checked_file(source, "src/cmslut.c", "f34496cbbcd87d27f9a937bf75a39bd8441a0bb8",
                 lambda text: edit_exact(text, original, replacement))
    assignment = "            NewSeq ->seq[i].Description = cmsMLUdup(ProfileId ->seq[i].Description);"
    cleanup = "            cmsMLUfree(NewSeq ->seq[i].Description);\n"
    checked_file(source, "src/cmsio1.c", "09898262b9c9f51b7d100c97472042c9a9f84e24",
                 lambda text: edit_exact(text, assignment, cleanup + assignment))


def test_client(root, source):
    # Compile the client separately so only it sees the historical headers.
    client = Path(__file__).with_name("nimivue_image_lcms_test.c").resolve()
    flags = ("-O1", "-fno-pie", "-fno-omit-frame-pointer", "-fsanitize=address,undefined")
    run("clang", *flags, "-Iold/src", "-Iold/include", "-c", client, "-o", "client.o", cwd=root)
    imports = run("nm", "-u", "client.o", cwd=root, capture=True)
    groups = json.loads(client.with_name("nimivue_image_codec_exports.json").read_text())
    covered = NAMES.union(groups["lcms_data"], groups["lcms_plugins"])
    if not covered <= {line.split()[-1] for line in imports.splitlines() if line.strip()}:
        raise ValueError("Incomplete Little CMS client coverage")
    run("clang", *flags, "-no-pie", "-DHAVE_FUNC_ATTRIBUTE_VISIBILITY=1", "-fvisibility=hidden",
        "-I" + str(source / "include"), *sorted((source / "src").glob("*.c")),
        client.with_name("nimivue_image_lcms_header_test.c"), "client.o", "-lm", "-pthread", "-o", "client", cwd=root)
    output = run(root / "client", capture=True, env=sanitizer_env())
    if output.strip() != "LCMS_CLIENT_OK":
        raise ValueError("Little CMS client failed")
    print(output, end="")


def prepare(source, evidence):
    if SOURCES["lcms2"][1] != NEW or run("git", "rev-parse", "HEAD", cwd=source, capture=True).strip() != NEW:
        raise ValueError("Unexpected Little CMS revision")
    run("git", "fetch", "--no-tags", "--depth=1", "origin", OLD, cwd=source)
    old, new = {}, {}
    for name, pins in HEADERS.items():
        old[name] = subprocess.check_output(["git", "show", OLD + ":" + name], cwd=source)
        new[name] = (source / name).read_bytes()
        if (git_blob(old[name]), git_blob(new[name])) != pins:
            raise ValueError("Unexpected Little CMS header: " + name)
    new[INTERNAL] = context.context_header(restore(old[INTERNAL].decode(), new[INTERNAL].decode())).encode()
    with tempfile.TemporaryDirectory() as tmp:
        data = layout(Path(tmp) / "old", old)
        if data != layout(Path(tmp) / "current", new):
            raise ValueError("Little CMS ARM64 layouts differ")
        (source / INTERNAL).write_bytes(new[INTERNAL])
        context.patch(source)
        fix_ownership(source)
        test_client(Path(tmp), source)
    patch = run("git", "diff", "--", INTERNAL, *("src/" + n for n in PATCHED),
                cwd=source, capture=True)
    (evidence / "LCMS-EXPORTS.patch").write_text(patch)
    return data


def check_functions(path):
    table = run(TOOL / "llvm-readelf", "--dyn-syms", "--wide", path, capture=True)
    functions = {fields[7] for line in table.splitlines() if len(fields := line.split()) >= 8
                 and fields[3:6] == ["FUNC", "GLOBAL", "DEFAULT"] and fields[6].isdigit()
                 and int(fields[2]) > 0}
    if NAMES - functions:
        raise ValueError("Missing defined Little CMS functions: " + str(sorted(NAMES - functions)))


def check_delta(before, after):
    if before - after or after - before != NAMES:
        raise ValueError("Unexpected dynamic export changes during Little CMS relink")


def relink(work, evidence):
    original, candidate = (work / folder / LIB for folder in ("original", "candidate"))
    if hash_file(original) != INPUTS["image"][-1][LIB]:
        raise ValueError("Unexpected original image provider")
    check_functions(original)
    control_sha = hash_file(candidate)
    control = symbols(TOOL, candidate, True)
    if NAMES & control:
        raise ValueError("Little CMS control export inventory changed")
    source = work / "src/lcms2"
    measurements = prepare(source, evidence)
    build = work / "build"
    run(CMAKE, "--build", build, "--target", "imagedecoder", "--parallel", "2")
    rebuilt, = build.rglob(LIB)
    check_functions(rebuilt)
    check_delta(control, symbols(TOOL, rebuilt, True))
    heif.preflight(work / "src/libheif", build, work, evidence, TOOL)
    heif.verify(rebuilt, evidence, TOOL)
    jxl.verify(rebuilt, evidence, TOOL)
    candidate.write_bytes(rebuilt.read_bytes())
    dump(evidence / "LCMS-ABI.json", {
        "control_sha256": control_sha, "candidate_sha256": hash_file(candidate),
        "legacy_fixture_commit": OLD, "compiled_source_commit": NEW,
        "patched_header_sha256": hash_file(source / INTERNAL),
        "patched_sources": {name: hash_file(source / "src" / name) for name in PATCHED},
        "sanitized_host_client_passed": True,
        "android_layout_measurements": len(measurements) // 8,
        "android_layout_sha256": hashlib.sha256(measurements).hexdigest(),
        "restored_functions": sorted(NAMES), "release_approved": False,
    })
    print("Restored", len(NAMES), "Little CMS functions with no other export changes")


def self_test():
    import unittest

    class Tests(unittest.TestCase):
        header = "\n".join(f"int {name}(void);" for name in sorted(NAMES))

        def test_selective_visibility(self):
            header = self.header + "\nint _cmsUnreviewed(void);"
            patched = restore(header, header)
            self.assertEqual(patched.count('visibility("default")'), 22)
            self.assertIn("\nint _cmsUnreviewed(void);", patched)

        def test_reject_changed_or_ambiguous_declaration(self):
            for altered in (self.header.replace("int ", "void ", 1), "",
                            self.header + "\n" + self.header):
                with self.assertRaises(ValueError):
                    restore(self.header, altered)

        def test_exact_export_delta(self):
            expected = NAMES | {"preserved"}
            check_delta({"preserved"}, expected)
            for actual in (NAMES, expected | {"extra"}, expected - {"_cmsReadCHAD"}):
                with self.assertRaises(ValueError):
                    check_delta({"preserved"}, actual)

    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not result.wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif len(sys.argv) == 3:
        relink(*(Path(arg).resolve() for arg in sys.argv[1:]))
    else:
        raise SystemExit("Use --self-test or WORK EVIDENCE")
