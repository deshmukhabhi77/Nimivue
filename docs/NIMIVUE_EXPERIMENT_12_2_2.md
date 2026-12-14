# Experiment 12.2.2 — runtime linker correction

The [12.2.1 run](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49227351357)
successfully compiled the Android image candidate, restored all five genuine
Stream symbols, added no missing exports, and passed 15 row checks. It still
had 880 original exports missing and four raw source findings. The host
codec build reached its final link (473/473) but failed: CMake appended
-fPIE -pie after the explicit -fno-pie/-no-pie settings. No decoding case
executed.

## Corrective changes

- Keep the existing Android source recipe, adapter corrections, JNI and
  public codec ABI checks unchanged.
- Set POSITION_INDEPENDENT_CODE OFF for the host executable target only.
  Static codec archives remain PIC. Check CMake's non-PIE link support and
  use one shared target function for both the small preflight and full
  host binary. Keep address/undefined behavior sanitizers enabled.
- Before the full compile, link and execute an actual sanitized C++ fixture
  using the same function and a PIC static library. Check Ninja's generated
  compile/link commands, ELF type, sanitizer symbols and execution marker.
  Repeat command, ELF and sanitizer checks on the final host binary.
- Reuse the six original encoded fixtures from exact 12.2.1 evidence
  artifact 16723168500. Verify its archive hash, manifest hash and each
  image's size and digest. No regeneration drift or encoder installation.
- Execute all 23 original scenarios individually. Record every result and
  diagnostic so a failure in one format cannot hide subsequent tests.
  Reject sanitizer findings, timeouts, and missing success markers.
- Verify the recovered five exports against 12.2.1's exact ABI and
  comparison reports, not merely a count. Continue raw source-advisory
  review with the original strict acceptance functions.

The shared CMake non-PIE target policy was locally compile/run tested with
Clang 17.0.0 and CMake 3.31.6, confirming ET_EXEC, PIC static library,
ASan/UBSan symbols and successful execution. The actual CI uses the reviewed
Android SDK CMake 3.22.1 and runner Clang; its preflight is authoritative
for that environment. No claim of successful full host decode tests is
made until their run finishes.

All prior branches, SQLite/QuickJS integrations, application implementations,
dependency pins and signing settings remain unchanged. No image AAR
replacement or APK publication is authorized. Host runtime checks are not
Android-device or JNI tests, and linked codec libraries are not fully
sanitizer-instrumented. Remaining 880 private/other native exports and four
source advisories remain production blockers; this correction does not
resolve them by itself.

## Follow-up on the image linker

[Run 49229924120](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49229924120)
passed the non-PIE preflight, all 15 row checks and all 23 host image cases.
The ARM64 decoder still lacked 880 exports. The four libheif and libjxl
source findings also blocked integration.

The follow-up keeps that build as a control. Little CMS 2.20 builds with
hidden visibility. The relink makes 22 existing C functions visible after
checking the original library, pinned 2.16 and 2.20 declarations and 36 ARM64
size, alignment and offset measurements. The selected functions use public
types and opaque handles. Private context and profile layouts changed,
so the trial excludes functions requiring those layouts and all global data.
The candidate must gain exactly the selected functions and lose no exports.

A Linux client compiled against the 2.16 headers calls every selected function
with the current implementation under ASan and UBSan. Its first run exposed
two ownership errors. The trial frees the three temporary tone curves after
the stage duplicates them and frees the copied profile description before
replacing it. Both edits require exact upstream source hashes. Only the 2.20
implementation is built. The same patched sources are used for Android and
the six-format host test.

The full export and raw advisory checks remain required. The client covers
ordinary sRGB conversions, profile sequences and stage lifetimes. It exercises
the RGB rejection path for the CMYK-only black curve. It does not establish
compatibility for arbitrary callers or replace Android device tests.
