#!/usr/bin/env python3
"""Narrow source backports against independently reviewed upstream blobs."""
import pathlib
import sys
import unittest

from nimivue_anet_compat import git_blob


def edit_exact(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Expected exactly one upstream source context: " + old[:100])
    return text.replace(old, new, 1)


def checked_file(root, relative, expected, change):
    path = root / relative
    original = path.read_bytes()
    if git_blob(original) != expected:
        raise ValueError("Unexpected upstream source blob: " + relative)
    patched = change(original.decode("utf-8"))
    if patched == original.decode("utf-8"):
        raise ValueError("Backport made no source change")
    path.write_text(patched, encoding="utf-8")


def ffmpeg_hls(text):
    # Restore the existing opt-in MPEG-TS behavior on top of 7.1.6.
    text = edit_exact(text, "    int max_reload;\n    int http_persistent;",
                      "    int max_reload;\n    int force_mpegts;\n    int http_persistent;")
    old = ('            in_fmt = av_find_input_format(pls->audio_setup_info.codec_id == AV_CODEC_ID_AAC ? "aac" :\n'
           '                                          pls->audio_setup_info.codec_id == AV_CODEC_ID_AC3 ? "ac3" : "eac3");\n'
           '        } else {\n            pls->ctx->probesize')
    new = old.replace("        } else {\n", '        } else if (c->force_mpegts > 0) {\n'
                      '            in_fmt = av_find_input_format("mpegts");\n        } else {\n')
    text = edit_exact(text, old, new)
    old = ('    {"http_persistent", "Use persistent HTTP connections",\n'
           '        OFFSET(http_persistent), AV_OPT_TYPE_BOOL, {.i64 = 1}, 0, 1, FLAGS },')
    new = ('    {"force_mpegts", "Force use of mpegts format for hls segments",\n'
           '        OFFSET(force_mpegts), AV_OPT_TYPE_BOOL, {.i64 = 0}, 0, 1, FLAGS},\n' + old)
    return edit_exact(text, old, new)


def mpv_lua(text):
    # Adapt upstream c3096515 to the older playlist implementation.
    old = '                if not site:find("://") then\n                    -- youtube extractor provides only IDs,'
    new = ('                if type(site) ~= "string" then\n'
           '                    msg.error("Playlist entry does not have a unique URL, cannot add it.")\n'
           '                elseif site:find("%c") then\n'
           '                    msg.error("Playlist entry URL contains control characters, cannot add it.")\n'
           '                elseif not site:find("://") then\n'
           '                    -- youtube extractor provides only IDs,')
    return edit_exact(text, old, new)


def mpv_track_count(text):
    # Adapt upstream 6bdacac9, including the EDL metadata track.
    old = ('    int sc[STREAM_TYPE_COUNT] = {0};\n'
           '    for (int n = 0; n < mpctx->num_tracks; n++) {\n'
           '        if (!mpctx->tracks[n]->attached_picture)\n'
           '            sc[mpctx->tracks[n]->type]++;\n'
           '    }')
    new = ('    // EDL metadata tracks also use STREAM_TYPE_COUNT.\n'
           '    int sc[STREAM_TYPE_COUNT + 1] = {0};\n'
           '    for (int n = 0; n < mpctx->num_tracks; n++) {\n'
           '        unsigned int type = (unsigned int)mpctx->tracks[n]->type;\n'
           '        if (type <= STREAM_TYPE_COUNT && !mpctx->tracks[n]->attached_picture)\n'
           '            sc[type]++;\n'
           '    }')
    return edit_exact(text, old, new)


def mpv_abi(candidate, work, evidence, tool):
    from nimivue_native_integration import symbols, dynamic, command, file_hash, report
    old_dir = work / "original"
    old = old_dir / "libmpv.so"
    if not old.is_file() or not candidate.is_file():
        raise ValueError("Missing original or rebuilt MPV shared library")
    before, after = dynamic(tool, old), dynamic(tool, candidate)
    original = symbols(tool, old, True)
    rebuilt = symbols(tool, candidate, True)
    required = {s for s in original if s.split("@")[0].startswith("mpv_")}
    for other in sorted(old_dir.glob("*.so")):
        if other != old:
            required |= symbols(tool, other, False) & original
    if not required:
        raise ValueError("No original libmpv API exports found")
    missing = sorted(required - rebuilt)
    needed = sorted(set(after["needed"]) - set(before["needed"]))
    arm64 = "AArch64" in command(tool / "llvm-readelf", "-h", candidate)
    result = {"scope": "Separate source-built MPV candidate; no APK substitution or runtime clearance.",
              "old_sha256": file_hash(old), "candidate_sha256": file_hash(candidate),
              "before": before, "after": after, "required_exports": len(required),
              "missing_exports": missing, "new_needed": needed, "arm64": arm64}
    result["passed"] = arm64 and before["soname"] == after["soname"] and not missing and not needed
    report(evidence / "MPV-ABI-COMPATIBILITY.json", result)
    if not result["passed"]:
        raise SystemExit("MPV candidate ABI differences require wrapper review.")
    print("MPV candidate static ABI check passed; device compatibility remains unverified.")


class Tests(unittest.TestCase):
    def test_unique_context(self):
        self.assertEqual(edit_exact("a b c", "b", "d"), "a d c")
        for source in ("a c", "a b b c"):
            with self.assertRaises(ValueError):
                edit_exact(source, "b", "d")

    def test_mpv_control_character_gate(self):
        source = '                if not site:find("://") then\n                    -- youtube extractor provides only IDs,'
        result = mpv_lua(source)
        self.assertLess(result.index('site:find("%c")'), result.index('site:find("://")'))

    def test_mpv_safe_metadata_count(self):
        source = ('    int sc[STREAM_TYPE_COUNT] = {0};\n'
                  '    for (int n = 0; n < mpctx->num_tracks; n++) {\n'
                  '        if (!mpctx->tracks[n]->attached_picture)\n'
                  '            sc[mpctx->tracks[n]->type]++;\n    }')
        result = mpv_track_count(source)
        self.assertIn("STREAM_TYPE_COUNT + 1", result)
        self.assertIn("type <= STREAM_TYPE_COUNT", result)


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "--self-test":
        unittest.main(argv=[sys.argv[0]])
    elif mode == "ffmpeg":
        checked_file(pathlib.Path(args[0]), "libavformat/hls.c",
                     "aa2b7b51ba698c779d259a479dc28f76f0c68233", ffmpeg_hls)
    elif mode == "mpv":
        root = pathlib.Path(args[0])
        checked_file(root, "player/lua/ytdl_hook.lua", "fc2fbe40b5dcaa93b71c9bf67482ebf0a2b2ce18", mpv_lua)
        checked_file(root, "player/loadfile.c", "4f204c20e75fa30c7b6f304528bcc42fbf8436ab", mpv_track_count)
    elif mode == "mpv-abi":
        mpv_abi(*map(pathlib.Path, args))
    else:
        raise SystemExit("Unknown native backport command")
