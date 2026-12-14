#!/usr/bin/env python3
"""Restore the reviewed public JPEG XL decoder ABI, never internal exports.

Original headers are verification fixtures only. Only the current pinned
decoder implementation is compiled into the candidate. All existing whole
library ABI and advisory gates remain mandatory.
"""
import hashlib
import json
import pathlib
import re
import subprocess

OLD = "19bcd827dbf44bdc7ef30af8925696a5b82dcdf2"
NEW = "5a7da83447212fe4900fc29ce97430b881caa67e"
HEADERS = {
    "decode.h": ("599b8336f3fc2b695b7f9553b79dd5725fcaf634", "3c27bf251e7104411ac4790b9c8ecfbd670a9e93"),
    "types.h": ("9a97fa2b3d7edf993d1b2589edca0f20831772e7", "1844375f68dacd520fb2479004ad1dae878197cc"),
    "codestream_header.h": ("e60eb033554176b3821028425f4628cab444992b", "eb1dcea8807e5649c741dad29acc5b77b3d18b82"),
    "color_encoding.h": ("e6325dcb3029999107b968712335d99e7aecb057", "14dcdeb0a21233cfd46c61a84c2be42bcf872ecf"),
    "cms_interface.h": ("25c700867ac5c120e734275cd1dc2effcb9079d1", "137fb42d8ca9ea16fb20fdf35d9984fa6b722812"),
    "memory_manager.h": ("52640a8beba56bae44ee66a89107f3899756e93e", "05b4abe90b520ff40c263b9d54cc0d8fe3dc8849"),
    "parallel_runner.h": ("ea66685dbc0e7a45332dee9a7fc6bcaf18206d9c", "742f9598e90a52623da409236a37b16f723c02e1"),
}
FIELDS = {
    "JxlPixelFormat": "num_channels data_type endianness align",
    "JxlBitDepth": "type bits_per_sample exponent_bits_per_sample",
    "JxlPreviewHeader": "xsize ysize",
    "JxlAnimationHeader": "tps_numerator tps_denominator num_loops have_timecodes",
    "JxlBasicInfo": ("have_container xsize ysize bits_per_sample exponent_bits_per_sample "
                     "intensity_target min_nits relative_to_max_display linear_below uses_original_profile "
                     "have_preview have_animation orientation num_color_channels num_extra_channels "
                     "alpha_bits alpha_exponent_bits alpha_premultiplied preview animation "
                     "intrinsic_xsize intrinsic_ysize padding"),
    "JxlExtraChannelInfo": "type bits_per_sample exponent_bits_per_sample dim_shift name_length alpha_premultiplied spot_color cfa_channel",
    "JxlHeaderExtensions": "extensions",
    "JxlBlendInfo": "blendmode source alpha clamp",
    "JxlLayerInfo": "have_crop crop_x0 crop_y0 xsize ysize blend_info save_as_reference",
    "JxlFrameHeader": "duration timecode name_length is_last layer_info",
    "JxlColorEncoding": ("color_space white_point white_point_xy primaries primaries_red_xy "
                         "primaries_green_xy primaries_blue_xy transfer_function gamma rendering_intent"),
    "JxlColorProfile": "icc icc.data icc.size color_encoding num_channels",
    "JxlCmsInterface": "set_fields_data set_fields_from_icc init_data init get_src_buf get_dst_buf run destroy",
    "JxlMemoryManager": "opaque alloc free",
}


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def checked(data, expected):
    if git_blob(data) != expected:
        raise ValueError("Unexpected JPEG XL header blob: " + expected)
    return data.decode("utf-8")


def declarations(text, decode=False):
    text = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", text)
    text = re.sub(r"(?m)^[ \t]*#.*$", "", text)
    if decode:
        # Opaque tag rename and one additive, unsubscribed event. Neither
        # changes legacy type layouts or values. No other changes accepted.
        text = re.sub(r"\bJxlDecoderStruct\b", "JxlDecoder", text)
        text = re.sub(r"\bJXL_DEC_BOX_COMPLETE\s*=\s*0x10000,\s*", "", text)
    return " ".join(text.split())


def public_names(text):
    return sorted(set(re.findall(r"\bJXL_EXPORT\s+[^;{}]*?\b(Jxl\w+)\s*\([^;{}]*?\)\s*;",
                                 declarations(text, True))))


def restore_declarations(text):
    changed, count = re.subn(r"(?m)^JXL_EXPORT\b",
                             '__attribute__((visibility("default")))', text)
    if count != 52:
        raise ValueError("Unexpected number of public decoder declarations")
    return changed


def run(*args):
    return subprocess.run([str(x) for x in args], check=True, timeout=180,
                          stdout=subprocess.PIPE).stdout


def layout_expressions(old):
    expressions = {}
    for name, fields in FIELDS.items():
        expressions[name + ".size"] = "sizeof(" + name + ")"
        expressions[name + ".align"] = "_Alignof(" + name + ")"
        for field in fields.split():
            expressions[name + "." + field + ".offset"] = "offsetof(" + name + ", " + field + ")"
            expressions[name + "." + field + ".size"] = "sizeof(((" + name + "*)0)->" + field + ")"
    for header in old.values():
        for body, typ in re.findall(r"typedef enum\s*\{([^{}]*)\}\s*(\w+);", declarations(header)):
            expressions[typ + ".size"] = "sizeof(" + typ + ")"
            expressions[typ + ".align"] = "_Alignof(" + typ + ")"
            for item in body.split(","):
                if item.strip():
                    name = item.split("=")[0].strip()
                    if not re.fullmatch(r"[A-Za-z_]\w*", name):
                        raise ValueError("Unexpected enum declaration: " + name)
                    expressions[name] = name
    for name in ("JXL_TRUE", "JXL_FALSE", "JXL_PARALLEL_RET_RUNNER_ERROR"):
        expressions[name] = name
    expressions["JXL_BOOL.size"] = "sizeof(JXL_BOOL)"
    expressions["JxlBoxType.size"] = "sizeof(JxlBoxType)"
    return expressions


def compile_layout(tool, root, headers, expressions):
    include = root / "include" / "jxl"
    include.mkdir(parents=True)
    for name, text in headers.items():
        (include / name).write_text(text)
    # Generated headers contain no public data layout; the ABI probe needs
    # only the declaration macro. No fixture headers enter the real build.
    (include / "jxl_export.h").write_text("#define JXL_EXPORT\n")
    (include / "version.h").write_text("/* Layout-only fixture. */\n")
    source = root / "layout.c"
    source.write_text("#include <jxl/decode.h>\n#include <stdint.h>\n#include <stddef.h>\n"
                      '__attribute__((used,section(".nimivue_abi"))) const uint64_t abi[] = {\n'
                      + ",\n".join("(uint64_t)(" + v + ")" for v in expressions.values()) + "\n};\n")
    obj, raw = root / "layout.o", root / "layout.bin"
    run(tool / "aarch64-linux-android21-clang", "-std=c11", "-Wall", "-Werror",
        "-I" + str(include.parent), "-c", source, "-o", obj)
    run(tool / "llvm-objcopy", "--dump-section=.nimivue_abi=" + str(raw), obj)
    data = raw.read_bytes()
    if len(data) != 8 * len(expressions):
        raise ValueError("Unexpected Android layout evidence size")
    return data


def prepare(source, work, evidence, tool, original_library):
    from nimivue_native_integration import symbols
    source, work, evidence, tool = map(pathlib.Path, (source, work, evidence, tool))
    if run("git", "-C", source, "rev-parse", "HEAD").decode().strip() != NEW:
        raise ValueError("Unexpected JPEG XL source commit")
    # Retrieve only the pinned old header fixture; do not check out/build it.
    run("git", "-C", source, "-c", "protocol.file.allow=never", "-c", "protocol.ext.allow=never",
        "fetch", "--no-tags", "--depth=1", "origin", OLD)
    if run("git", "-C", source, "rev-parse", "FETCH_HEAD").decode().strip() != OLD:
        raise ValueError("Unexpected JPEG XL original fixture revision")
    old, new = {}, {}
    for name, (old_blob, new_blob) in HEADERS.items():
        path = "lib/include/jxl/" + name
        old[name] = checked(run("git", "-C", source, "show", OLD + ":" + path), old_blob)
        new[name] = checked((source / path).read_bytes(), new_blob)
        if declarations(old[name], name == "decode.h") != declarations(new[name], name == "decode.h"):
            raise ValueError("Unreviewed public declaration change: " + name)
    names = public_names(old["decode.h"])
    if len(names) != 52 or names != public_names(new["decode.h"]):
        raise ValueError("Unexpected original decoder API inventory")
    if not set(names) <= symbols(tool, original_library, True):
        raise ValueError("Original image library does not export the reviewed JPEG XL API")
    expressions = layout_expressions(old)
    root = work / "jxl-public-abi"
    a = compile_layout(tool, root / "old", old, expressions)
    b = compile_layout(tool, root / "new", new, expressions)
    if a != b:
        changed = [k for i, k in enumerate(expressions) if a[i*8:(i+1)*8] != b[i*8:(i+1)*8]]
        raise ValueError("Android JPEG XL data/enum ABI differs: " + ", ".join(changed))
    header = source / "lib/include/jxl/decode.h"
    header.write_text(restore_declarations(new["decode.h"]))
    patch = run("git", "-C", source, "diff", "--", "lib/include/jxl/decode.h")
    (evidence / "JXL-PUBLIC-EXPORTS.patch").write_bytes(patch)
    report = {
        "status": "headers_and_android_layout_verified_pending_link",
        "legacy_fixture_commit": OLD, "compiled_source_commit": NEW,
        "verified_header_blobs": HEADERS, "api_names": names,
        "android_layout_measurements": len(expressions),
        "android_layout_sha256": hashlib.sha256(a).hexdigest(),
        "patched_header_sha256": hashlib.sha256(header.read_bytes()).hexdigest(),
        "allowed_declaration_differences": ["opaque decoder struct tag", "additive BOX_COMPLETE enum"],
        "release_approved": False,
    }
    (evidence / "JXL-PUBLIC-ABI.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    # Require each real current implementation at final link; no stubs or aliases.
    return "\n# Nimivue: retain the 52 checked public decoder entry points.\n" + "\n".join(
        'target_link_options(imagedecoder PRIVATE "-Wl,-u,' + name + '")' for name in names
    ) + "\n"


def verify(candidate, evidence, tool):
    from nimivue_native_integration import symbols
    path = pathlib.Path(evidence) / "JXL-PUBLIC-ABI.json"
    report = json.loads(path.read_text())
    missing = sorted(set(report["api_names"]) - symbols(tool, candidate, True))
    report.update(status="passed" if not missing else "failed",
                  missing_public_exports=missing,
                  candidate_sha256=hashlib.sha256(candidate.read_bytes()).hexdigest())
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if missing:
        raise ValueError("Reviewed JPEG XL export restoration failed: " + ", ".join(missing))
