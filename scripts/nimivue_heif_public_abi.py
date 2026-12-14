#!/usr/bin/env python3
"""Restore selected real libheif public exports by retaining their objects.

No legacy implementation is compiled or shipped. Exclude plugin registration,
encoding options and depth-representation structs from this narrow trial.
The full original-export, security and integration gates remain unchanged.
"""
import hashlib
import json
import pathlib
import re
import subprocess

OLD = "5fb52b6134d5e034b51637a86c6e8a7418b35df1"
NEW = "12a259a5882dd99d45ec5fc77e296a3b620d1e2e"
OLD_HEADER = "464581f8f218942961b0a3672a67dcaf1a601abd"
NEW_HEADERS = {
    "heif.h": "f7048b812b1663558789c3d5367ec6b31a70c3b3",
    "heif_library.h": "ee7c1c50941db69e39f39637430d3bd035474eae",
    "heif_aux_images.h": "ad239e63fc061182b0f1962944cf4ca6a196d144",
    "heif_metadata.h": "2f901aa57894b18ec8b7e22f9d7ebc7a75a3c4ce",
    "heif_error.h": "dca7b1d5aea8d74645976fe24200cd0920f79c99",
    "heif_export.h": "fe442f37a6555bbb5d94c5f51e7204f4877d9500",
}
NAMES = tuple(sorted("""
heif_get_version
heif_get_version_number
heif_get_version_number_major
heif_get_version_number_minor
heif_get_version_number_maintenance
heif_image_handle_has_depth_image
heif_image_handle_get_number_of_depth_images
heif_image_handle_get_list_of_depth_image_IDs
heif_image_handle_get_depth_image_handle
heif_image_handle_get_number_of_thumbnails
heif_image_handle_get_list_of_thumbnail_IDs
heif_image_handle_get_thumbnail
heif_image_handle_get_number_of_auxiliary_images
heif_image_handle_get_list_of_auxiliary_image_IDs
heif_image_handle_get_auxiliary_type
heif_image_handle_free_auxiliary_types
heif_image_handle_get_auxiliary_image_handle
heif_image_handle_get_number_of_metadata_blocks
heif_image_handle_get_list_of_metadata_block_IDs
heif_image_handle_get_metadata_type
heif_image_handle_get_metadata_content_type
heif_image_handle_get_metadata_size
heif_image_handle_get_metadata
""".split()))


def run(*args):
    return subprocess.run([str(x) for x in args], check=True, timeout=180,
                          stdout=subprocess.PIPE).stdout


def checked(data, expected):
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    if blob != expected:
        raise ValueError("Unexpected libheif header blob: " + expected)
    return data.decode("utf-8")


def clean(text):
    return re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", text)


def contracts(old_header):
    text = clean(old_header)
    found = {}
    for m in re.finditer(r"(?m)^LIBHEIF_API[ \t\r\n]+([^;{}]*?)\b(heif_\w+)\s*(\([^;{}]*?\))\s*;", text):
        ret, name, args = m.groups()
        if name in NAMES:
            if name in found:
                raise ValueError("Duplicate original libheif declaration: " + name)
            found[name] = (" ".join(ret.split()), " ".join(args.split()))
    if set(found) != set(NAMES) or len(found) != 23:
        raise ValueError("Unexpected original libheif API inventory")
    # Every old error code is measured by the real compiler. The updated
    # library can add values but may not alter any original numeric value.
    enums = {}
    for name, value in re.findall(r"\b(heif_(?:sub)?error_\w+)\s*=\s*(\d+)", text):
        if name in enums:
            raise ValueError("Duplicate original libheif error enum")
        enums[name] = int(value)
    if len(enums) != 63:
        raise ValueError("Unexpected original error enumeration inventory")
    return found, enums


def probe_source(old_header):
    funcs, enums = contracts(old_header)
    lines = ["#include <libheif/heif.h>", "#include <stdint.h>", "#include <stddef.h>"]
    for name in sorted(funcs):
        ret, args = funcs[name]
        alias = "nimivue_type_" + name
        lines.append("typedef " + ret + " " + alias + args + ";")
        lines.append('_Static_assert(__builtin_types_compatible_p(__typeof__(' + name + '), '
                     + alias + '), "ABI type differs: ' + name + '");')
    for name, value in sorted(enums.items()):
        lines.append('_Static_assert(' + name + ' == ' + str(value) + ', "Enum changed: ' + name + '");')
    expr = ["sizeof(heif_item_id)", "_Alignof(heif_item_id)",
            "sizeof(enum heif_error_code)", "_Alignof(enum heif_error_code)",
            "sizeof(enum heif_suberror_code)", "_Alignof(enum heif_suberror_code)",
            "sizeof(struct heif_error)", "_Alignof(struct heif_error)"]
    for field in ("code", "subcode", "message"):
        expr.extend(["offsetof(struct heif_error, " + field + ")",
                     "sizeof(((struct heif_error*)0)->" + field + ")"])
    expr.extend(["LIBHEIF_AUX_IMAGE_FILTER_OMIT_ALPHA", "LIBHEIF_AUX_IMAGE_FILTER_OMIT_DEPTH"])
    lines.append('__attribute__((used,section(".nimivue_heif_abi"))) const uint64_t abi[] = {')
    lines.extend("(uint64_t)(" + value + ")," for value in expr)
    lines.append("};")
    return "\n".join(lines) + "\n", len(expr), len(enums)


def prepare(source, work, evidence, tool, original_library):
    from nimivue_native_integration import symbols
    if run("git", "-C", source, "rev-parse", "HEAD").decode().strip() != NEW:
        raise ValueError("Unexpected current libheif revision")
    for name, sha in NEW_HEADERS.items():
        checked((source / "libheif/api/libheif" / name).read_bytes(), sha)
    run("git", "-C", source, "-c", "protocol.file.allow=never", "-c", "protocol.ext.allow=never",
        "fetch", "--no-tags", "--depth=1", "origin", OLD)
    if run("git", "-C", source, "rev-parse", "FETCH_HEAD").decode().strip() != OLD:
        raise ValueError("Unexpected old libheif fixture revision")
    old = checked(run("git", "-C", source, "show", OLD + ":libheif/heif.h"), OLD_HEADER)
    if not set(NAMES) <= symbols(tool, original_library, True):
        raise ValueError("The original image ELF lacks a selected libheif export")
    root = work / "heif-public-abi"
    inc = root / "old" / "libheif"
    inc.mkdir(parents=True)
    (inc / "heif.h").write_text(old)
    # The original generated version header does not control declarations.
    # This header is for the offline compiler fixture only, never production.
    (inc / "heif_version.h").write_text("#define LIBHEIF_NUMERIC_VERSION 0x010d0000\n")
    code, measurements, enums = probe_source(old)
    (root / "probe.c").write_text(code)
    (evidence / "HEIF-PUBLIC-ABI-PROBE.c").write_text(code)
    report = {"status": "original_and_candidate_pins_verified",
              "legacy_fixture_commit": OLD, "compiled_source_commit": NEW,
              "original_header_blob": OLD_HEADER, "candidate_header_blobs": NEW_HEADERS,
              "selected_public_exports": list(NAMES),
              "prototype_checks_per_header": len(NAMES),
              "legacy_enum_value_checks_per_header": enums,
              "android_layout_measurements": measurements,
              "excluded": ["plugin registration", "encoding and write APIs",
                           "depth-representation struct APIs"],
              "release_approved": False}
    save(evidence, report)
    return "\n# Retain only reviewed existing libheif C ABI entry points.\n" + "\n".join(
        'target_link_options(imagedecoder PRIVATE "-Wl,-u,' + name + '")' for name in NAMES
    ) + "\n"


def save(evidence, report):
    (evidence / "HEIF-PUBLIC-ABI.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def preflight(source, build, work, evidence, tool):
    root = work / "heif-public-abi"
    # Use the generated version header from the configured Android build.
    generated = build / "libheif/build"
    if not (generated / "libheif/heif_version.h").is_file():
        raise ValueError("Missing configured libheif version header")
    measurements = []
    for variant, dirs in (
        ("old", [root / "old"]),
        ("new", [source / "libheif/api", generated]),
    ):
        obj, raw = root / (variant + ".o"), root / (variant + ".bin")
        run(tool / "aarch64-linux-android21-clang", "-std=c11", "-Wall", "-Werror",
            *("-I" + str(d) for d in dirs), "-c", root / "probe.c", "-o", obj)
        run(tool / "llvm-objcopy", "--dump-section=.nimivue_heif_abi=" + str(raw), obj)
        measurements.append(raw.read_bytes())
    path = evidence / "HEIF-PUBLIC-ABI.json"
    report = json.loads(path.read_text())
    if len(measurements[0]) != 8 * report["android_layout_measurements"] or measurements[0] != measurements[1]:
        raise ValueError("Original and updated Android libheif layout differs")
    report.update(status="android_prototype_enum_layout_verified_pending_link",
                  layout_sha256=hashlib.sha256(measurements[0]).hexdigest())
    save(evidence, report)


def verify(candidate, evidence, tool):
    from nimivue_native_integration import symbols
    report = json.loads((evidence / "HEIF-PUBLIC-ABI.json").read_text())
    if report["status"] != "android_prototype_enum_layout_verified_pending_link":
        raise ValueError("Missing completed libheif Android preflight")
    missing = sorted(set(NAMES) - symbols(tool, candidate, True))
    report.update(status="passed" if not missing else "failed",
                  missing_public_exports=missing,
                  candidate_sha256=hashlib.sha256(candidate.read_bytes()).hexdigest())
    save(evidence, report)
    if missing:
        raise ValueError("Reviewed libheif API retention failed: " + ", ".join(missing))
