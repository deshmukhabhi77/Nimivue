# Experiment 11.4.4 results

## Run 6: all five native builds compile; integration remains blocked

[Run 48997225576](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48997225576)
completed on 12 December 2026 at exact source commit
[`3d83d7fa8f6db09678ea31afc690063a90b18a15`](https://github.com/deshmukhabhi77/Nimivue/commit/3d83d7fa8f6db09678ea31afc690063a90b18a15).
**All five ARM64 native compilation steps succeeded.** The overall workflow
conclusion is **failure**: SQLite completed every isolated gate, while the
other four components stopped at compatibility, bytecode or source-review
requirements. No APK integration or release is approved by this result.

All five jobs passed the 29-test offline preflight, exact original-artifact
checks, and real Android C/C++ linker probes. The [complete job-status record](evidence/experiment-11.4.4/build-6/JOB-RESULTS.json)
distinguishes compilation from each subsequent acceptance step.

| Component | Verified CI result | Remaining gate |
| --- | --- | --- |
| SQLite | Compiled; all 316 original exports retained; every load segment passes 16 KiB alignment; isolated readiness passed. | Whole-APK integration, source/license clearance and device verification remain separate. |
| QuickJS | Compiled; 52 original plus 65 exception/lifetime assertions pass, zero JNI warnings; all 393 original exports retained; unchanged SONAME/dependencies; all three load segments aligned. Consumer and source-review steps passed. | The sole failed step is readiness: legacy 2021 bytecode is incompatible, exit 20. |
| Archive | Compiled; all eleven repaired PPMd exports are present; every load segment aligned. | 67 legacy Mbed TLS exports remain absent, with separately measured structure/layout incompatibilities. |
| Image | Correct header paths; all six adapters compile; all 459 main-build targets complete. Five original JNI exports retained; all three load segments aligned; unchanged SONAME and no new dependencies. | 965 of 4,147 original exports missing; four unresolved source findings. |
| FFmpegKit | Compiled; both wrappers pass strict compatibility: 402 original exports for `libffmpegkit.so`, 37 for `libffmpegkit_abidetect.so`, none missing. All four load segments in each wrapper align to 16 KiB. | XML still fails the original export contract and has nine raw source findings. |

XML itself retains its SONAME and dependency set and passes every load-segment
alignment check. Its 1,526 missing exact export entries include 1,516 versioned
names and ten unversioned names. This measures exported-name/version
differences, not 1,526 removed function implementations. Source review reports
nine distinct findings across eight source rows, all nine on the pinned XML
source. The [raw XML reports](evidence/experiment-11.4.4/build-6/FFMPEGKIT-SOURCE-SECURITY-REVIEW.json)
and [ABI report](evidence/experiment-11.4.4/build-6/FFMPEGKIT-CANDIDATE-ABI-16K.json)
remain unchanged evidence.

### Reproducibility and source scope

The QuickJS CI report matches the locally verified native sources, headers,
original AAR/classes JAR and both Java test sources exactly. The guarded
wrapper patch and intermediate blobs also match. CI preserves the reviewed
runtime object sections and symbols except for the previously verified
visibility entries. Its candidate SHA-256 is
`eb62a2de807fd4cc4289fdd3a8d2105795dc0d656bd8cf2ab5dd81baa9bcdefa`.
See the [QuickJS CI verification](evidence/experiment-11.4.4/build-6/QUICKJS-CI-VERIFICATION.json).

The image CI run records all 20 source revisions, all ten JXL submodules and
the three declared reviewed gitlink updates. Its 965 missing-export names,
ELF segment report and dynamic-dependency report exactly match the local
result. Its candidate SHA-256 is
`b15280c038b9f8d611e1c55a752410f60a589a44c5e23ed688d4b20782e2f83c`.
Source provenance consistency does not clear the four unresolved advisories
or replace a complete license review. See the [image CI verification](evidence/experiment-11.4.4/build-6/IMAGE-CI-VERIFICATION.json).

All five artifact ZIPs were independently checked against GitHub's sizes and
SHA-256 digests. They contain evidence, not APKs, AARs or native binaries. The
[manifest](evidence/experiment-11.4.4/build-6/MANIFEST.json) records their exact
identities. The [source preservation record](evidence/experiment-11.4.4/build-6/PRESERVATION.json)
confirms that this repair changes trial scripts, the isolated trial workflow
and evidence; application/core/domain/Gradle and signing configuration are
unchanged. Main remains at the preserved baseline below.

### Work that remains

Further work must establish actual old/new interface compatibility for the
crypto, XML and image libraries, and a supported legacy-bytecode migration or
compatibility contract. Source findings require source-bound resolution;
their IDs are not suppressed to make a job pass. Full APK integration,
corresponding-source/license clearance, Android runtime/device behavior and
production signing verification follow only after those component gates.

Automated safety controls blocked part of the vulnerability-reproducer
testing as a possible cybersecurity risk. Ordinary compilation, upstream
selftests, interface measurements, source review and benign JNI tests
continued. No security clearance is inferred from the unavailable testing.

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
no unverified visibility change or substitute export was applied. Run 6,
recorded above, subsequently confirmed the compilation and compatibility
outcomes using complete CI source checkouts.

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
and QuickJS reports above record the local follow-up before run 6.

## Preservation

The repair branch is separate from `main`. The preserved main baseline is
`97414446b8a95994c72dd33c41c971a89d4d25b8`.
Application source and production signing configuration are unchanged; no
stable tag or release APK has been created. An experiment job's partial
success is never used to override an unresolved gate.
