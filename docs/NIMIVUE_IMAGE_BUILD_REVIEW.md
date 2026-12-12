# Image candidate build and advisory evidence

Reviewed on 2026-12-12 for the isolated Experiment 11.4.4 image candidate.
This note records a build correction and upstream research. It does not clear
security, ABI, runtime, licensing, or release gates.

## Build corrections

Build 4 stopped while compiling `java_wrapper.cpp`, which includes
`decoder_heif.h`: `<libheif/heif.h>` was not found. The original adapter remains
pinned to [image-decoder 41c059e5405c1d982c937767707270ee96c32614](https://github.com/tachiyomiorg/image-decoder/tree/41c059e5405c1d982c937767707270ee96c32614).

The selected [libheif 12a259a5882dd99d45ec5fc77e296a3b620d1e2e CMake recipe](https://github.com/strukturag/libheif/blob/12a259a5882dd99d45ec5fc77e296a3b620d1e2e/libheif/CMakeLists.txt)
exports `${PROJECT_SOURCE_DIR}/include/libheif` and
`${PROJECT_SOURCE_DIR}/include` to build-tree consumers. Its public source
headers actually reside in `libheif/api/libheif`, and CMake generates
`libheif/heif_version.h` below the libheif binary directory. The library's
private include paths already account for these locations; its consumer
interface does not.

The candidate recipe now adds those two real public include roots to the
`heif` target's build interface. It first requires the C header, C++ wrapper,
and generated version header to exist. This retains the split public header
tree and original adapter calls. It does not copy a subset of declarations or
substitute system headers.

Build 5 then stopped at the new version-header guard. This exposed a CMake
3.22.1 scope problem that the earlier standalone host consumer did not cover.
When `FETCHCONTENT_SOURCE_DIR_LIBHEIF` is supplied, that version of
[FetchContent.cmake](https://github.com/Kitware/CMake/blob/v3.22.1/Modules/FetchContent.cmake)
keeps an explicitly declared relative `BINARY_DIR build` unchanged. The
library is configured below the caller's binary directory, but the exported
`libheif_BINARY_DIR` remains the relative string `build`. Consequently, the
guard requested `build/libheif/heif_version.h` even though the generated file
existed at `<image-build>/libheif/build/libheif/heif_version.h`.

The declaration now uses `${CMAKE_CURRENT_BINARY_DIR}/build` and the matching
absolute subbuild path. All three header checks remain; each reports the
exact missing filename, FetchContent source/binary directories, and caller
binary directory on failure. The successful configure also reports both
public include roots. This changes path resolution, not the selected source,
format flags, codec features, or advisory/ABI gates.

After configuration, the build compiles the actual JNI wrapper and the JPEG,
PNG, WebP, HEIF/AVIF, and JXL adapter objects before the complete dependency
build. Ninja reuses these objects for final linking. Successful compilation
produces `IMAGE-ADAPTER-PREFLIGHT.json`. All six required format switches and
the HEVC/AV1 backend checks remain enabled.

### Earlier host verification

An Android SDK/NDK was not available for the first review. Its checks
established host header/API compilation only and did not cover the complete
FetchContent directory scope. The Android checks below supersede that build
limitation; neither set of checks establishes device decoding behavior.

- A native CMake consumer of the exact pinned libheif target reproduced the
  missing-header error without the correction. The same C++20 consumer passed
  with the exact correction extracted from the candidate recipe. It included
  both `heif.h` and `heif_cxx.h` and compiled the context, image-handle, decode,
  plane, and ICC APIs used by the adapter.
- The unchanged pinned `decoder_heif.cpp` and `decoder_jxl.cpp` passed GNU
  C++20 syntax checks against their actual upstream public/generated headers,
  pinned Little CMS headers, and public AOSP JNI/log declarations. The host
  command preincluded `<cstdint>` because glibc `sys/types.h` does not provide
  the integer declarations supplied by Bionic. That host accommodation is not
  a production code change.
- The Python candidate script passed bytecode compilation and its existing
  input-pin self-test. No Android runtime result is inferred from these checks.

### Complete Android verification after Build 5

The corrected production `build_modern_image` function was run locally with
NDK **28.2.13676358 (r28c)**, CMake **3.22.1**, Ninja
**1.11.1.git.kitware.jobserver-1**, and Meson **1.3.2**, targeting
**arm64-v8a / Android API 21**. The harness reused exact Git checkouts in place
of downloading them again. It used the unchanged production build options,
static dependency builds, full decoder CMake tree, format guards, static-input
guards, and adapter targets. The three populated JXL production submodules
(Brotli, Highway, and skcms) matched the pinned gitlinks. Disabled tool/test
submodules were not populated locally; full CI source provenance is still a
separate requirement.

The following checks completed:

- Dav1d, libjpeg-turbo, zlib, and libde265 were cross-compiled and installed
  with the production static-library recipes.
- The complete Android decoder configuration passed the repaired header
  guards and all eight format/backend cache checks.
- All six actual adapter objects compiled: `java_wrapper.cpp`,
  `decoder_jpeg.cpp`, `decoder_png.cpp`, `decoder_webp.cpp`,
  `decoder_heif.cpp`, and `decoder_jxl.cpp`. Each object was independently
  identified as an AArch64 ELF relocatable.
- A separate copy of the complete decoder recipe, with only the two old
  relative FetchContent directory declarations restored, reproduced the
  failure. It reported `libheif_BINARY_DIR=build`; the actual generated
  header at the absolute configured location was present. This was not a
  standalone native-consumer test.
- All **459** main-build targets completed, including the final
  `libimagedecoder.so` link.

Candidate SHA-256:
`17e3f3b6591892a728b6d07a7e01bb1c24bad6006ee6d1efc42aa392cc3c93eb`.

The original AAR and its ARM64 library were independently downloaded and
verified against the existing pins. The strict ABI/ELF comparison produced:

| Check | Result |
| --- | --- |
| Full Android configure and link | Passed |
| Six actual decoder/JNI adapter objects | Passed; AArch64 verified |
| Three ELF load segments | All passed 16 KiB alignment |
| SONAME | Unchanged: libimagedecoder.so |
| New DT_NEEDED dependencies | None |
| Existing libz.so dependency | Removed because zlib is now linked statically |
| Original JNI exports | All five retained |
| Original complete dynamic-export set | **Failed: 965 of 4,147 original names missing** |

The missing names were classified using the candidate's complete symbol
table and the current compiled static archives:

| Location of a missing dynamic export | Count | Main families |
| --- | ---: | --- |
| Present only in the candidate's complete symbol table | 534 | 369 C++ names, 79 LCMS, 21 PNG, 13 JXL C API, one JPEG, 51 other C/data |
| Present in current static archives but not in the candidate | 261 | 160 C++ names, 39 JXL C API, 33 HEIF C API, four LCMS, 25 other C/data |
| Absent from candidate and current static archives | 170 | 111 C++ names, 13 PNG internals, two libde265 names, 44 other C/data |

The last group includes `de265_alloc_image_plane`, `de265_free_image_plane`,
old PNG colorspace helpers, and JPEG SIMD/internal helper names. Absence from
compiled outputs alone does not distinguish source removal, changed
signatures, inlining, and changed build configuration. Likewise, presence in
a symbol table does not prove old prototype or structure-layout compatibility.
There is no justified blanket visibility or link-retention correction that
clears this result. No names were restored through aliases, stubs, old source
downgrades, or unreviewed visibility changes. The full ABI gate remains
blocking; retaining the JNI entry points does not waive it.

The [local validation manifest](evidence/experiment-11.4.4/image-android/LOCAL-VALIDATION-MANIFEST.json)
binds the result to the tested production function and candidate hashes.
The [complete build log](evidence/experiment-11.4.4/image-android/BUILD.log),
[negative-control log](evidence/experiment-11.4.4/image-android/BASELINE-SCOPE-CHECK.log),
[Android ABI report](evidence/experiment-11.4.4/image-android/CANDIDATE-ABI-16K.json),
[missing-export classification](evidence/experiment-11.4.4/image-android/IMAGE-MISSING-EXPORT-CLASSIFICATION.json)
and [local submodule scope](evidence/experiment-11.4.4/image-android/LOCAL-JXL-SUBMODULE-SCOPE.json)
are retained alongside it.

The local evidence directory also contains `IMAGE-ADAPTER-PREFLIGHT.json`,
`IMAGE-ANDROID-ADAPTER-OBJECTS.json`, `IMAGE-FETCHCONTENT-SCOPE-CHECK.json`,
`IMAGE-FORMAT-BUILD.json`, `CANDIDATE-ABI-16K.json`, and
`IMAGE-MISSING-EXPORT-CLASSIFICATION.json`, together with the complete build
log and the baseline scope-failure log.

## Upstream advisory evidence: all four still blocking

The published OSV records below contain introduced events without fixed
events. Their underlying public OSS-Fuzz issues separately display
**Fixed (Verified)**. The following links were inspected directly, including
the verification comments and their component revision tables. A verified
fuzz-build endpoint is a bounded upstream observation; it is not automatically
an identified fix commit for every affected code path.

| OSV finding | Official verification comment | Verified fixed build endpoint | Candidate commit |
| --- | --- | --- | --- |
| [OSV-2020-2308](https://osv.dev/vulnerability/OSV-2020-2308) | [OSS-Fuzz 42492835, comment 6](https://issues.oss-fuzz.com/issues/42492835#comment6), 2023-05-04 | libheif `8bec5d258e1e6a1a9a6b04fd15716925cceadd17` | `12a259a5882dd99d45ec5fc77e296a3b620d1e2e` |
| [OSV-2023-1129](https://osv.dev/vulnerability/OSV-2023-1129) | [OSS-Fuzz 42529955, comment 5](https://issues.oss-fuzz.com/issues/42529955#comment5), 2024-06-27 | libheif `7b6c39c2427f711f15c3d332e6ed6245d180fc43` | `12a259a5882dd99d45ec5fc77e296a3b620d1e2e` |
| [OSV-2022-608](https://osv.dev/vulnerability/OSV-2022-608) | [OSS-Fuzz 42513614, comment 2](https://issues.oss-fuzz.com/issues/42513614#comment2), 2022-07-20 | libjxl `26816e85f7751512484316bd4177ef6e92fc2963` | `5a7da83447212fe4900fc29ce97430b881caa67e` |
| [OSV-2022-725](https://osv.dev/vulnerability/OSV-2022-725) | [OSS-Fuzz 42514746, comment 3](https://issues.oss-fuzz.com/issues/42514746#comment3), 2022-09-02 | libjxl `0103e5a901b776c46b55081fd6b647fbdd618472` | `5a7da83447212fe4900fc29ce97430b881caa67e` |

### Fixed-build revision ranges and ancestry

For each GitHub comparison below, the API returned `status: ahead` and a
`merge_base_commit.sha` equal to the fixed-build endpoint. These are immutable
commit comparisons, independently of release labels.

- **OSV-2020-2308:** the [verified build range](https://oss-fuzz.com/revisions?job=libfuzzer_asan_libheif&range=202304260617:202305040626)
  advances libheif from `c242822ab5f6919a823bec08ba8dff77252394bb` to
  `8bec5d258e1e6a1a9a6b04fd15716925cceadd17`. The table holds libde265 at
  `0b1752abff97cb542941d317a0d18aa50cb199b1` across the range.
  [Candidate ancestry](https://github.com/strukturag/libheif/compare/8bec5d258e1e6a1a9a6b04fd15716925cceadd17...12a259a5882dd99d45ec5fc77e296a3b620d1e2e)
  is 3,579 commits ahead. The reported stack is in libde265 motion-vector
  derivation; a complete disposition must account for that decoder dependency,
  not only libheif's ancestry.
- **OSV-2023-1129:** the [verified build range](https://oss-fuzz.com/revisions?job=afl_asan_libheif&range=202406260621:202406270626)
  advances libheif from `4b8ab5f92ece873c9344a8641ce00ed3b52fe250` to
  `7b6c39c2427f711f15c3d332e6ed6245d180fc43`.
  [Candidate ancestry](https://github.com/strukturag/libheif/compare/7b6c39c2427f711f15c3d332e6ed6245d180fc43...12a259a5882dd99d45ec5fc77e296a3b620d1e2e)
  is 2,802 commits ahead. The reported overlay read needs a precise current
  code-path review; the broad build interval is not itself such a review.
- **OSV-2022-608:** the [verified build range](https://oss-fuzz.com/revisions?job=libfuzzer_asan_libjxl&range=202207190601:202207200602)
  advances libjxl from `eafb38fb4f3d2e00f9402a0c09ac592ebfd6a795` to
  `26816e85f7751512484316bd4177ef6e92fc2963`.
  [Candidate ancestry](https://github.com/libjxl/libjxl/compare/26816e85f7751512484316bd4177ef6e92fc2963...5a7da83447212fe4900fc29ce97430b881caa67e)
  is 2,246 commits ahead. Within that verified interval,
  [66afb51bb4f132f205ba16d236993ebf8fdba89f](https://github.com/libjxl/libjxl/commit/66afb51bb4f132f205ba16d236993ebf8fdba89f)
  removes use of row pointers to an `ImageF` temporary after its scope ends and
  moves alpha unpremultiplication into the output buffer path. The current
  output stage has since been substantially refactored.
- **OSV-2022-725:** the [verified build range](https://oss-fuzz.com/revisions?job=libfuzzer_asan_libjxl&range=202209010609:202209020602)
  advances libjxl from `54bf3b20b3854c6d88a7826e1dcf0e70718574f6` to
  `0103e5a901b776c46b55081fd6b647fbdd618472` in a single commit, which changes
  low-memory rendering for callback output data types.
  [Candidate ancestry](https://github.com/libjxl/libjxl/compare/0103e5a901b776c46b55081fd6b647fbdd618472...5a7da83447212fe4900fc29ce97430b881caa67e)
  is 2,183 commits ahead. Compiler success does not validate its bounds behavior.

The [upstream OSV synchronization discussion](https://github.com/google/oss-fuzz-vulns/issues/51#issuecomment-4994521202)
also names these four records. It is corroborating context, not an exception
to the project's security gate.

### Remaining disposition work

The current pins are descendants of all four official verified fixed-build
endpoints. This does not establish a new dependency pin or patch that should
be applied merely to change an OSV result:

| Finding | Current source-bound disposition | Additional pin or upstream-only patch |
| --- | --- | --- |
| OSV-2020-2308 | Verified fixed libheif snapshot is an ancestor; the reported stack involves libde265 and still needs dependency-specific current-path review. **Blocked.** | No additional reviewed update or patch identified. The fixed-build range did not change its libde265 revision. |
| OSV-2023-1129 | Verified fixed libheif snapshot is an ancestor; the precise current overlay path has not been fully reviewed against the report. **Blocked.** | No additional reviewed update or missing upstream patch identified from the available evidence. |
| OSV-2022-608 | The official verified interval contains the identified upstream lifetime fix 66afb51bb4f132f205ba16d236993ebf8fdba89f, and the pin descends from the fixed endpoint. Later rendering refactors require current-path validation. **Blocked.** | The historical upstream fix is already in the pin's history; replaying it against refactored code is not a justified new backport. |
| OSV-2022-725 | The official verified interval contains the single upstream change 0103e5a901b776c46b55081fd6b647fbdd618472, and the pin descends from that commit. Current bounds behavior remains unverified by this review. **Blocked.** | The identified upstream change is already ancestral; no additional reviewed patch or pin change is established. |

No vulnerability reproducer was executed during this review. The sanitizer
compilations started during investigation were interrupted. No reproducer,
executable, disposition helper, advisory suppression, or gate exception is
part of this change.

All four raw findings remain unresolved in the source review. Clearing any
one requires an approved, source-bound review of the relevant current code
and adequate regression evidence. A later dependency revision or changed OSV
record requires fresh review. The existing raw-finding and strict ABI gates
remain authoritative.
