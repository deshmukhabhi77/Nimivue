# Experiment 11.4.4 results

## Run 5: confirmed repairs and remaining gates

[Run 48995341603](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48995341603)
completed on 12 December 2026 for exact commit
[`90c65b377afc631a8407e19af90591a335cf302c`](https://github.com/deshmukhabhi77/Nimivue/commit/90c65b377afc631a8407e19af90591a335cf302c).
The overall result is **failure**, with one of five component jobs completing
all isolated gates. It is not an APK build or production approval.

All five jobs passed the 29-test offline preflight, original pinned-artifact
checks, and actual Android C/C++ toolchain probes. Four components completed
native compilation; image stopped at a generated-header path guard.

| Component | Verified result | Remaining failure |
| --- | --- | --- |
| SQLite | Compiled; all 316 original exports retained; all load segments aligned to 16 KiB; isolated readiness recorded. | None in this isolated job. Whole-APK integration, device behavior, complete source/version/license clearance and signing are separate. |
| QuickJS | Compiled with the updated engine and original Java interface; 393 of 393 original exports retained; unchanged SONAME/dependency set; all load segments aligned; 52 behavioral assertions passed. | Readiness rejected legacy 2021 bytecode. The host JNI report also records 22 unchecked-exception diagnostics; behavioral success and JNI cleanliness are separate fields. |
| Archive | Compiled; all load segments aligned; all eleven repaired PPMd functions retained. The actual PPMd compatibility test passed. | 67 legacy Mbed TLS exports remain absent. The separate structure/layout review also demonstrates real incompatibilities behind some retained crypto names. |
| FFmpegKit | Both wrappers compiled and passed strict ABI/ELF checks: 402 original exports for `libffmpegkit.so`, 37 for `libffmpegkit_abidetect.so`, no missing exports, no new native dependencies. The former libiconv configuration error is gone. | `libxml2.so` fails its strict ABI and source-advisory checks. |
| Image | Original input and toolchain checks passed. | The public generated-header check used the relative FetchContent binary directory from CMake 3.22.1; four source-advisory findings also remain unresolved. |

### XML ABI interpretation

The Android XML candidate retains the original SONAME and dependency set and
passes the 16 KiB segment check, but **1,526 exact export entries differ** from
the original contract. Of those missing exact entries, 1,516 are versioned
names. This is not a claim that 1,526 distinct function implementations were
removed: changed symbol versioning contributes to the result, alongside
removed interfaces. The earlier host comparison reported 246 missing base
names under its different comparison scope. The strict Android report is
the authoritative result for this trial.

The source query returns nine unresolved XML findings:
`CVE-2026-137067`, `CVE-2026-137068`, `CVE-2026-137069`,
`CVE-2026-137072`, `CVE-2026-137073`, `CVE-2026-137075`,
`CVE-2026-137082`, `OSV-2021-777`, and `OSV-2024-698`.
The [XML source review](NIMIVUE_XML_SOURCE_REVIEW.md) separately demonstrates
why reverting to the older ABI-compatible source without a complete
backport set would not establish security.

### Image follow-up

The actual CMake 3.22.1 `FetchContent_Populate` path is different when
`FETCHCONTENT_SOURCE_DIR_LIBHEIF` is supplied: its explicit relative
`BINARY_DIR build` is preserved. The generated file exists in the nested
configured tree, but the original guard checks `build/libheif/heif_version.h`
from another scope.

The follow-up uses absolute binary and subbuild paths. It retains each
public-header check and prints the exact source, binary and missing paths
on a failure. A negative control using the complete original Android recipe
reproduced the path error. The corrected complete Android configure, all six
actual adapter objects and the complete 459-target Android build passed
locally with NDK 28.2.13676358 and CMake 3.22.1.

The resulting image library passes all three 16 KiB load-segment checks,
retains its SONAME and all five original JNI entry points, and introduces no
new native dependency. The full original-export comparison still rejects
965 missing names from the 4,147-entry original contract. This is a separate
compatibility finding now exposed by the successful build. The candidate
SHA-256 is `17e3f3b6591892a728b6d07a7e01bb1c24bad6006ee6d1efc42aa392cc3c93eb`.
Of those 965 missing exports, 534 are present only in the candidate's full
symbol table, 261 are present in current static archives but were not retained
in the shared library, and 170 are absent from both. Symbol presence alone
does not establish compatibility of old function signatures or data layouts;
no unverified visibility change or substitute export was applied. The next
Actions run must still be recorded from its actual result.

### QuickJS JNI follow-up

The wrapper's unchecked reflection calls, partial proxy publication, converter
reference lifetimes and callback-cause ownership were repaired with a readable
patch guarded by all eight exact intermediate source blobs. The original
52 assertions plus 65 focused exception/lifetime assertions now pass with
zero JNI warnings. The tests retain the original Java classes and verify
failed-bind retry, nested conversion failures, catch/rethrow cause identity,
and collection of causes after clearing an error or closing a context.

The actual NDK 28.2 ARM64 build preserves all 393 original exports, unchanged
SONAME and dependencies, and all three 16 KiB-aligned load segments. Its
SHA-256 is `9e8096c71604266445a5135b0b88d97111888e17fa41b438f9b23c4b7fb56a2b`.
These results are linked to the exact tested source and header hashes in the
[host JNI report](evidence/experiment-11.4.4/quickjs-jni/QUICKJS-HOST-JNI.json),
[Android ABI report](evidence/experiment-11.4.4/quickjs-jni/QUICKJS-JNI-ANDROID-ABI.json),
[source manifest](evidence/experiment-11.4.4/quickjs-jni/QUICKJS-JNI-WRAPPER-SOURCES.json)
and [guarded application check](evidence/experiment-11.4.4/quickjs-jni/QUICKJS-JNI-PATCH-APPLICATION.json).
Legacy bytecode and Android device validation remain unresolved.

## Verified evidence

Every run-5 artifact was independently downloaded and checked against the
SHA-256 digest returned by GitHub. The [artifact manifest](evidence/experiment-11.4.4/build-5/MANIFEST.json)
records all five identities and digests. It contains no signed download URLs.
The same directory retains the ABI, source-review, PPMd, QuickJS behavior and
SQLite readiness reports. No native binaries or APKs are published there.
The separate [local image validation manifest](evidence/experiment-11.4.4/image-android/LOCAL-VALIDATION-MANIFEST.json)
and QuickJS reports above record the follow-up work before the next CI run.

## Preservation

The repair branch is separate from `main`. The preserved main baseline is
`97414446b8a95994c72dd33c41c971a89d4d25b8`.
Application source and production signing configuration are unchanged; no
stable tag or release APK has been created. An experiment job's partial
success is never used to override an unresolved gate.
