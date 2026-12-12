# Image candidate build and advisory evidence

Reviewed on 2026-12-12 for the isolated Experiment 11.4.4 image candidate.
This note records a build correction and upstream research. It does not clear
security, ABI, runtime, licensing, or release gates.

## Build correction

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

After configuration, the build compiles the actual JNI wrapper and the JPEG,
PNG, WebP, HEIF/AVIF, and JXL adapter objects before the complete dependency
build. Ninja reuses these objects for final linking. Successful compilation
produces `IMAGE-ADAPTER-PREFLIGHT.json`. All six required format switches and
the HEVC/AV1 backend checks remain enabled.

### Local verification

The local machine has no Android SDK or NDK. Host checks therefore establish
header/API compilation only, with Android linking, ELF alignment, exported
symbols, and device decoding left to their existing gates.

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

No vulnerability reproducer was executed during this review. The sanitizer
compilations started during investigation were interrupted. No reproducer,
executable, disposition helper, advisory suppression, or gate exception is
part of this change.

All four raw findings remain unresolved in the source review. Clearing any
one requires an approved, source-bound review of the relevant current code
and adequate regression evidence. A later dependency revision or changed OSV
record requires fresh review. The existing raw-finding and strict ABI gates
remain authoritative.
