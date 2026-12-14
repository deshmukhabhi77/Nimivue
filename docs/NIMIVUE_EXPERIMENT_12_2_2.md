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
