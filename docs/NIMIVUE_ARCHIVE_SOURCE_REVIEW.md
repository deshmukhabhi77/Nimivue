# LibArchive ABI repair findings

## Production change ready for integration

Commit `2c74965` on `work-1144-archive` restores the eleven real PPMd8 entry points in reviewed libarchive 3.8.8. It changes their linkage only; the current decoder implementation and its fixes stay intact. It adds a hash-pinned patch helper, original-header fixtures, and an archive-only build hook.

The helper compiles the actual patched decoder as a shared library using LTO, function/data sections, and linker garbage collection. It checks all eleven exports, compares every PPMd context field's size and offset against original 1.1.4 headers, and links a caller compiled against those original headers. That caller decodes the upstream single-file and multi-file PPMd8 ZIPX fixtures, producing four expected files/CRC32 values. Two fail-closed helper tests pass as well.

- PPMd evidence: [PPMd evidence](evidence/experiment-11.4.4/ARCHIVE-PPMD8-COMPATIBILITY.json)
- Full Android ARM64 ABI and ELF gates remain required and unchanged.

## Exact failure baseline

Run 4 (`48992238596`, archive job `150689225497`) successfully built a 16 KiB-aligned library but failed the strict export comparison: original 1,576 exports, missing 78, comprising eleven PPMd8 names and 67 legacy Mbed TLS names. Artifact `16624207684` was downloaded and SHA-256 verified as `dc52da10f3411db8900c43f959a5a3760375c54a620986a1c262b8a3ecdc2107`.

The original Maven 1.1.4 AAR was downloaded independently and verified:

- URL: https://repo.maven.apache.org/maven2/me/zhanghai/android/libarchive/library/1.1.4/library-1.1.4.aar
- AAR SHA-256: `3114a48941b832c153da2bbe5005f587b1db31b2600810c159ed2a90d5bcdb62`
- ARM64 libarchive-jni.so SHA-256: `c7fb053fa75c6b051d9bfd642ca84fe536327eb988fcf6e11c48749e5e8fbdf0`
- Original Mbed TLS source: 2.28.9, commit `5e146adef63b326b04282252639bebc2730939c6`
- Current reviewed Mbed TLS source: 3.6.8, commit `82e69999f91126589a28b70dd75b69fbcabe2711`

The exact original binary exports 329 Mbed TLS symbols. It has no PSA, RSA, ECC, PK, or PEM implementation exports. It does expose generic MPI, legacy constant-time helpers, cipher APIs, ARC4 and Blowfish, so those interfaces cannot simply be removed or aliased over incompatible types.

## The remaining crypto problem is a real ABI change

Restoring names over 3.6.8 would not be sufficient. Compiled LP64 measurements show:

| Public type | Original 2.28.9 size | 2.28.10 size | 3.6.8 size | Additional concern |
|---|---:|---:|---:|---|
| MPI | 24 | 24 | 16 | Pointer, sign and limb-count field layout changes |
| AES context | 288 | 288 | 288 | Pointer becomes offset; equal size does not imply compatibility |
| SHA256 context | 108 | 108 | 108 | Field order changes |
| CCM context | 88 | 88 | 176 | New multipart state |
| GCM context | 416 | 416 | 424 | Field arrangement changes |
| Digest metadata | 16 | 16 | 8 | Name pointer removed |
| ChaCha20 context | 136 | 136 | 136 | Fields match for these versions |
| ChaChaPoly context | 240 | 240 | 240 | Fields match for these versions |

All 29 measured legacy crypto structures and 141 size/alignment/field-offset measurements match 2.28.9 versus 2.28.10. The modern ChaCha20, Poly1305 and ChaChaPoly context layouts also match. These are native LP64 measurements, not an Android runtime clearance.

Evidence: [LP64 layout evidence](evidence/experiment-11.4.4/ARCHIVE-MBED-LAYOUTS.json).

## Exploratory compatibility build, explicitly not a release candidate

A scratch-only experiment used the ABI-preserving 2.28.10 base plus unchanged 3.6.8 ChaCha20/ChaChaPoly sources, selected 3.6.8 GCD/inverse functions, and the official PKCS5 iteration limit. No production source pin or CMake build was changed for it, and it is not committed.

Its normal host build demonstrates feasibility: all 329 original crypto names resolve; all 16 upstream primitive selftests pass. A normal linker map identifies 23 old objects, including x86-specific AESNI, and three modern donor objects. No PSA/RSA/ECC/PK/PEM implementation object is pulled in. The interface between the old MPI context and the modern core is raw limb arrays, avoiding mixed-version context pointers.

This does not establish security equivalence. In particular, the preliminary GCD transplant still calls the legacy least-significant-bit helper, so the reviewed official dependency closure is incomplete. Passing ordinary math/selftests cannot prove constant-time behavior. The end-of-life 2.28 branch also needs an explicit, maintainable security-backport policy before it can be treated as a production dependency.

Evidence: [Exploratory ordinary-test evidence](evidence/experiment-11.4.4/ARCHIVE-MBED-EXPLORATORY-VALIDATION.json).
The exploratory link map was inspected; its object-scope result is recorded in that evidence. The exploratory fork is not included in this branch.

## Official fixes and remaining review scope

These are official-source review requirements, not an assertion of clearance:

1. PKCS5 encoded iteration limits: original exported PKCS5 entry points are in scope. Official current fix is in 3.6.8; associated commit `a14f7732e03493262b6829a2753b7fd20a3e3a28` supplies the cap. https://mbed-tls.readthedocs.io/en/latest/security-advisories/mbedtls-security-advisory-2026-11-pkcs5-pkcs12-iteration-count/
2. ChaCha20 counter exhaustion: legacy ChaCha20 and ChaChaPoly are exposed. Current 3.6.8 sources retain the old context layout after upstream revised the fix to avoid a new field. https://mbed-tls.readthedocs.io/en/latest/security-advisories/mbedtls-security-advisory-2026-07-chacha20-counter-overflow-keystream-reuse/
3. MPI GCD/inverse timing behavior: direct legacy MPI exports make the primitive relevant even though RSA/ECC implementations are absent. All dependencies of the official 3.6.8 implementation must be reviewed and brought over coherently. https://mbed-tls.readthedocs.io/en/latest/security-advisories/mbedtls-security-advisory-2025-10-ssbleed-mstep/
4. Compiler-induced conditional branches: the original 2.28 constant-time helpers do not use the newer assembly selection primitives. Compile and LTO settings require explicit validation under the actual NDK/Clang toolchain. https://mbed-tls.readthedocs.io/en/latest/security-advisories/mbedtls-security-advisory-2026-03-compiler-induced-constant-time-violations/
5. The vendor identifies the invalid-padding error translation issue in the PSA path; legacy cipher-finish/crypt helpers are described as constant-time. Excluding that advisory from this object set requires final production link-map evidence, not only a symbol-name audit. https://mbed-tls.readthedocs.io/en/latest/security-advisories/mbedtls-security-advisory-2025-10-invalid-padding-error/
6. The later cipher Spectre advisory refers to CCM-star/no-tag, NIST-KW and PSA branches. The exact original 2.28 configuration lacks those linked branches; this must be re-established for any proposed fork. https://mbed-tls.readthedocs.io/en/latest/security-advisories/mbedtls-security-advisory-2026-11-spectre-cipher-ccm/
7. 2.28.10 is the final release of an end-of-life upstream branch. Empty automated vulnerability results for its commit are not security clearance. https://github.com/Mbed-TLS/mbedtls/releases/tag/mbedtls-2.28.10

## Concrete prerequisites before a crypto production change

- Finish the complete official patch/dependency review for all 329 exposed APIs, including direct MPI and legacy constant-time helpers.
- Package a fail-closed, hash-pinned source transformation with proper license/provenance and no feature reduction.
- Repeat structure/prototype compatibility checks under Android ARM64, not only host LP64.
- Compile with the actual NDK; verify compiler mitigation settings at both compilation and LTO link stages.
- Inspect the final production link map and reject any newly reachable unreviewed module.
- Pass the unchanged original-export and 16 KiB ELF gates, then run ordinary archive read/write/encryption compatibility checks on the production binary.

Until those prerequisites are complete, keep the current reviewed 3.6.8 pin and strict gate. PPMd commit `2c74965` is the only production repair supplied by this investigation. No dummy functions, gate exceptions, or crypto downgrade have been committed.
