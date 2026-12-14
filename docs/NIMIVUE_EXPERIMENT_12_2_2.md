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

## Follow-up on the 858 remaining exports

[Run 49233384881](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49233384881)
recovered the 22 Little CMS functions. The next link uses that intermediate
binary as its control and checks both steps against the original AAR.

| Provider | Current definitions | Compatibility functions |
| --- | ---: | ---: |
| libde265 | 117 | 33 |
| libjpeg-turbo | 53 | 23 |
| Little CMS | 2 | 0 |

The selection in `scripts/nimivue_image_codec_exports.json` comes from an
offline ARM64 comparison of the 1.0.9, 2.1.90 (JPEG8) and 2.16 reference
builds against the selected pins. For the 172 existing implementations,
the comparison used compiler debug information for result and parameter
types, scalar widths, enums, array extents and accessible record fields and
offsets. It excluded unresolved layouts and mismatched types such as the
Huffman table arguments to `jsimd_huff_encode_one_block_neon`. Matching
types alone cannot establish equivalent behavior. The workflow pins the
sources and requires one hidden global function definition per selected name.
It checks every archive member and compares section contents, including
relocations, allowing only the selected visibility bits to change.

The HEVC client compiles against pinned historical declarations. It references
all 33 functions on ARM64 and exercises pthread synchronization, bit reading
and 8/10-bit motion prediction under ASan and UBSan on Linux. The JPEG
adapter uses the current SIMD selectors and NEON kernels. Compilation checks
the original declarations, color values and public field offsets. NEON
execution on Android remains untested. No historical codec is linked.

The comparison requires the exact 228 additional functions, all previous
exports, unchanged dynamic dependencies and matching intermediate and final
hashes. The 4,147-name gate still applies. Private decoder objects, internal
dispatch state and removed PNG routines need separate compatibility work.

`SOURCE-ANCESTRY.json` records independent Git ancestry tests for all four
[OSS-Fuzz verified builds](NIMIVUE_IMAGE_BUILD_REVIEW.md), the associated
libde265 revision and the JXL alpha lifetime change. This check binds the
source checkouts to the live scan. It cannot establish whether a refactored
code path is safe. The raw OSV results still control source readiness.

## JPEG dispatch follow-up

[Run 49237507737](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49237507737)
left 630 missing names. This change adds 30 JPEG functions to the 228
recovered above. It keeps the 4,147-name comparison and raw source scan.

The 3.2.1 sampling and inverse DCT dispatchers expect function pointers in
private codec state. A 2.1.90 caller does not supply them. A private copy of
the archive gives 13 dispatchers and the NEON Huffman kernel distinct names.
All internal references follow the same renames. The test checks the symbol
list in each member, then undoes the renames and requires a byte-identical
archive. Only the original names of the adapters become visible to callers.

ARM64 compilation checks the offsets used by both sets of headers. The
current Huffman kernel accepts two untyped pointers and casts each back to
the same derived table type. The adapters keep the original typed arguments.
The checks cover the table layout, bit buffer and free-bit counter.

A separate C caller uses the historical headers and references all 53 JPEG
adapters. QEMU runs the Android objects linked with a static Linux test
runtime. It checks sampling, color conversion, inverse transforms, coefficient
preparation and the bit pattern for two Huffman-coded blocks. A second run
disables SIMD to check the capability queries. No Linux runtime is included
in the Android candidate. This does not cover device execution. The four
historical ARM64 floating-point SIMD routines had empty bodies and remain
excluded. The capability queries must report them as unsupported.

## HEVC entropy coding follow-up

[Run 49240071035](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49240071035)
left 600 missing symbols. This ARM64 trial restores 89 CABAC exports. The
pinned library supplies 42 global functions, 22 weak functions and 12 virtual
table and type information objects. Eleven decoder adapters use the current
methods. Two constructors implement the original two-pointer initialization
using the historical declaration. No historical implementation is linked.

The verifier checks each binding and all four original virtual tables,
including the type information and 21 dispatch slots per table. It accepts
the two bitstream destructor spellings only when both resolve to the same
address in each binary. The tables have protected ELF visibility so direct
references inside the codec keep their original targets.

This is a one-way ARM64 binary compatibility trial. Original callers discard
the new Boolean results from start-code writing and two buffer helpers.
The client checks initialization, decoding, table ownership and bitstream
output under ASan and UBSan. It does not establish source compatibility,
support for third-party subclasses, or device runtime safety. The progress
lock changed synchronization types and remains excluded. The full original
export gate and raw OSV gate remain in force.

## Follow-up on the 511 remaining names

[Run 49242880870](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49242880870)
is the preceding control. This trial adds 47 Little CMS functions and 15
plug-in objects. The 2.20 header plug-in now stores its pointer after the
2.16 allocator. The private context and profile retain trailing extensions.
Current code owns modern allocations. The probe compares 175 ARM64 layout
values and exercises an old client and a current header plug-in under
ASan and UBSan. It covers context copying, registration, profile headers,
interpolation, channel copying, tag duplication and color transforms.
The MHC2 copy routine checks allocation and byte-count overflow.

The HEVC trial adds eight pixel functions and three constant tables. A
separate NDK caller exercises 8-bit and 10-bit prediction, inverse transforms
and residual clipping under QEMU using the relinked archive and a Linux
test runtime. Protected visibility keeps local references bound to the
codec for the data objects and both residual function pointers. The tests
do not establish Android device behavior. The complete export and raw
source gates remain required.

## Caller-owned HEVC objects and source-review tests

A further 31 entry points handle historical progress locks, warnings, hash
rows, NAL headers and NAL units. The client and compatibility code use
declarations from the pinned 1.0.9 files. The archive isolates 22 colliding
modern definitions and their internal references. A reverse rename must
recreate the input archive byte for byte. Modern decoder objects must stay
within the modern decoder. The legacy progress reset remains a caller-side
inline operation that requires quiescent workers.

The Linux build runs 21 extra checks on ordinary synthetic inputs. Six
lossless 96×64 HEVC frames of a moving square must match the expected YUV
samples with zero and two worker threads. Three HEIF overlays must match
their source pixels at positive, zero and cropped horizontal offsets.
JPEG XL buffer and callback output must agree for four sample types, two
alpha settings and two fixtures, including an associated-alpha ramp.
The small additional fixtures are in scripts/image_fixtures. The host
client uses the same static archives as the Linux decoder. These tests
exercise the affected components without establishing a security disposition.
All four raw advisory matches remain blocking.
