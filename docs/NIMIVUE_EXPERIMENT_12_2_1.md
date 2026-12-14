# Experiment 12.2.1 — image ABI recovery and real decoding tests

Parent: [Experiment 12.2](https://github.com/deshmukhabhi77/Nimivue/commit/67894ed7a1de97785012d7e4c0ffb09c29c830bd), [run 49225357991](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49225357991). Its native build passed 459 targets and the 15 row checks, retained 5 JNI exports, and preserved the 52 JXL and 23 reviewed HEIF APIs. It still lacked 885 of the original 4,147 exports and retained four raw source findings. The successful two-component hybrid remains on its existing branch.

## ABI review

Five newly missing exports demangle to the destructors, RTTI, type name and
vtable of the actual libc++ `shared_ptr<Stream>` control block. The previous
WebP correction removed its last JNI-header call site. This experiment uses
the genuine original Stream/WebpDecoder path with **only the copied 32-byte
prefix** as its length, retaining bounded parsing and not recreating an
out-of-range buffer claim. It requires all five exports to return and no
additional missing exports. No dummy definitions or forced aliases.

The previous complete export diff was independently read. It has no missing
named JXL or HEIF C exports, and demangling finds no missing public
`heif::` or first-party decoder-class methods. The remaining families
include implementation-private C++/LCMS/PNG/JPEG SIMD names. The two
remaining HEVC names, `de265_alloc_image_plane` and
`de265_free_image_plane`, are absent from both the original
[libde265 v1.0.9 public header](https://github.com/strukturag/libde265/blob/b578ae56eb2eb257e19158282c2af9d552565c1c/libde265/de265.h)
and the [current pinned public header](https://github.com/strukturag/libde265/blob/ba62bf4cfb3242f3bf0a45617ff09e35236e4d82/libde265/de265.h).
The supported allocation interface includes
`de265_set_image_allocation_functions` and `de265_set_image_plane`.
Neither missing implementation symbol is assumed safe to alias or restore.

All 4,147 original exports remain required by the existing full gate. The
target of this phase is five genuine Stream exports, not a blanket ABI waiver.

## Source-security provenance

Re-queried the GitHub compare endpoint on 2026-12-14. Each comparison
returned status ahead, behind_by = 0, and merge_base_commit.sha equal
to the historical verified fixed-build revision listed below.

| Finding / dependency | Verified fixed-build revision | Selected pin | Commits ahead |
| --- | --- | --- | ---: |
| OSV-2020-2308 | [8bec5d2](https://github.com/strukturag/libheif/compare/8bec5d258e1e6a1a9a6b04fd15716925cceadd17...12a259a5882dd99d45ec5fc77e296a3b620d1e2e) | 12a259a | 3579 |
| OSV-2023-1129 | [7b6c39c](https://github.com/strukturag/libheif/compare/7b6c39c2427f711f15c3d332e6ed6245d180fc43...12a259a5882dd99d45ec5fc77e296a3b620d1e2e) | 12a259a | 2802 |
| OSV-2022-608 | [26816e8](https://github.com/libjxl/libjxl/compare/26816e85f7751512484316bd4177ef6e92fc2963...5a7da83447212fe4900fc29ce97430b881caa67e) | 5a7da83 | 2246 |
| OSV-2022-725 | [0103e5a](https://github.com/libjxl/libjxl/compare/0103e5a901b776c46b55081fd6b647fbdd618472...5a7da83447212fe4900fc29ce97430b881caa67e) | 5a7da83 | 2183 |
| libde265 dependency from 2020-2308 verified build | [0b1752a](https://github.com/strukturag/libde265/compare/0b1752abff97cb542941d317a0d18aa50cb199b1...ba62bf4cfb3242f3bf0a45617ff09e35236e4d82) | ba62bf4 | 334 |

Ancestry supports provenance but is not proof of current-path security or
a disposition of the raw OSV findings. The earlier JXL changes are already
in upstream history; no speculative backport or dependency downgrade is
authorized. All raw matches remain blocking. See
[NIMIVUE_IMAGE_BUILD_REVIEW.md](NIMIVUE_IMAGE_BUILD_REVIEW.md) for the
official fixed-build issue references and limitations.

## Runtime verification

The isolated Android candidate is rebuilt and compared to the exact
12.2 artifact, not only to a historical count. Independently build the
same pinned codec revisions and patched adapters for Linux, using the
same per-codec CMake recipes, then run 23 ordinary image fixture checks:
six full decodes, six region decodes, six sampled region decodes, four
crop-border checks and the bounded WebP header check. The six synthetic
encoded files represent JPEG, PNG, WebP, HEIF, AVIF and JPEG XL. Host
ASan/UBSan instruments the adapter and harness code; codec libraries are
not fully sanitizer-instrumented. No exploit reproducer or arbitrary
external image is used.

The host test is not Android binary execution, app JNI or device
coverage. Integration of the image AAR remains blocked by the unchanged
full ABI and source review gates, and still needs device validation.
No release or signing changes; 18/23 libraries remain the confirmed
combined hybrid result.
