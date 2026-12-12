# Experiment 11.4.2 — targeted build corrections and security modernization

Base: 93ce7a3cb3bb1ff05f23b4a0a419ed97db1701e8. Independent audit ZIP hashes matched the five Build #1 artifact hashes. No full replacement candidate passed in 11.4.1; libarchive's candidate did pass all 16 KiB PT_LOAD checks but lacked 78 of 1,576 original dynamic exports. No signing or app distribution.

## Corrected build blockers
- QuickJS: exact upstream Context.h blob 1da2eaeff9915d542be7b23dd1a3ee654b9e4a3a uses std::function without <functional>. Add the correct standard header and record the patch. Embedded 2021-03-27 engine remains a separate modernization blocker; no security clearance from wrapper-only OSV results.
- SQLite: exact Application.mk overrides NDK_APP_LIBS_OUT with ../jniLibs. Remove this conflicting output override and explicitly pass the intended absolute install path. Retain official archive SHA3-256, original JNI wrapper, SQLite 3.55.0 compile flags and strict export checks.
- FFmpegKit: upstream scripts/function-android.sh defines integer FFMPEG_KIT_BUILD_DATE as date +%Y%m%d. Supply UTC build date, record metadata, retain the two source-built wrapper libraries, original ABI, FFmpeg 7.1.6 and SAF/HLS behavior. Existing libxml2 findings remain subject to source review; no security result suppression.
- Image: build dav1d directly with an explicit Android Meson cross-file and absolute build/install paths, rather than the old FetchContent relative directory. Build static libde265 and zlib separately, then pass exact archives and includes into maintained libheif and libpng recipes. Verify configured six formats, HEVC/AV1 decoders and reviewed static dependency link inputs before compilation.
- LibArchive: update exact upstream Mbed TLS gitlink from 068ff080b369adfac81509f9b57b2afabaf82dc5 to 3.6.8 (82e69999f91126589a28b70dd75b69fbcabe2711). Upstream advisory notes fix CVE-2026-115489 and CVE-2026-115493 in 3.6.8. The prior 78 missing PPMd/legacy crypto symbols are not treated as waived. No dummy exports, insecure crypto resurrection or relaxed ABI gate. Record missing JNI, Mbed TLS, PPMd and other export families separately for future compatibility review.

## Image source upgrades
| Component | Candidate version |
|---|---|
| Little CMS | 2.20 |
| libheif | 1.23.7 |
| libjpeg-turbo | 3.2.1 |
| libjxl | 0.13.0 |
| libpng | 1.6.59 |
| libwebp | 1.6.0 |
| libde265 | 1.1.3 |
| dav1d | 1.5.5 |
| zlib | 1.4 |
| libjxl Brotli gitlink | 1.2.1 |

All source revisions pinned; exact gitlink overrides recorded for libjxl PNG/zlib and archive Mbed TLS. Modern official LCMS CMake replaces the obsolete permissive patch command. Static JPEG XL uses its maintained decoder and skcms configuration; no new image format removed. Do not silently resolve host libraries. The original JNI and all previous dynamic exports remain the acceptance contract. Modern API removal may require further source-level compatibility work; no incompatible binary is integrated.

References: https://github.com/strukturag/libheif/releases/tag/v1.23.7 ; https://github.com/libjxl/libjxl/releases/tag/v0.13.0 ; https://www.libpng.org/pub/png/libpng.html ; https://mbed-tls.readthedocs.io/en/latest/security-advisories/mbedtls-security-advisory-2026-11-spectre-aes-gcm/ ; https://mbed-tls.readthedocs.io/en/latest/security-advisories/mbedtls-security-advisory-2026-11-mbedtls_x509_dn_gets-empty-sequence/ .

## Validation
Five independent trials. Before compilation: exact AAR/native hash verification, Python/bash syntax, ELF regression fixtures, source pin and gitlink consistency, actual NDK C/C++ 16 KB shared-library probes, source blob checks and image CMake format/linkage verification. After compilation: every original dynamic export, SONAME, DT_NEEDED, ELF segments and effective source commit advisory review. The same strict gates as 11.4.1 apply. No signed or unsigned APK, native binary, signing secret, stable tag or release is uploaded. Audit evidence only.

Remaining obligations: full corresponding-source/license package, old QuickJS engine, MPV/libxml2 and Go graph-only advisory review, runtime and 16 KB physical-device testing, all ABIs, complete APK integration and permanent owner signing. No production approval. Main and existing signing workflow untouched.
