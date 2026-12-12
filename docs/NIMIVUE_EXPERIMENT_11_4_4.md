# Experiment 11.4.4 — verified native build repairs

Baseline: `4ae85efd9311a4ee8bcf37dc78a3553d50bbf44a` on
`experiment-11.4.3.1-preflight-correction`.
The preceding [Actions run 48992238596](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48992238596)
passed its offline preflight, but four of five component jobs failed later.
SQLite was the only component that completed every isolated gate.

This branch preserves application source, main, production signing, required
formats and the strict original-export/security/readiness gates. It publishes
build evidence only. An isolated library build is not an approved APK.

## Concrete repairs

| Failure | Repair | Verification before Actions |
| --- | --- | --- |
| QuickJS original artifact HTTP 429 | Try both official Maven Central endpoints for the identical size/SHA-256-pinned bytes. Retain bounded retries and reject corrupt responses. Apply the same policy to original-consumer and integration downloads. | Both real endpoints returned the exact original 1,505,720-byte AAR and expected digest. Nine downloader tests pass, including exhausted 429 fallback and corrupt-fallback rejection. |
| libxml2 fails before its patched configure call | Run `autogen.sh` with `NOCONFIGURE=1`, then exactly one complete configure invocation. Preserve XPointer queries and the original no-iconv/no-Python settings. Handle clean and repeated builds explicitly. | Twelve probe tests pass. A control using the complete pinned upstream recipe reproduces the original libiconv failure; the repaired first and repeated builds receive the intended arguments. |
| Missing libheif public headers | Export its actual source public-header root and generated-header root to consumers, with exact layout checks. Compile the real JNI and all five decoder adapters immediately after configuration. | The original consumer failed and the corrected consumer compiled. The unchanged HEIF and JXL adapters pass host API syntax checks. Android linking/exports still require the actual trial. |
| Eleven missing PPMd8 entry points | Change only the linkage of the real current decoder functions. Retain current implementation and all original headers as test fixtures. | All eleven exports verified; complete PPMd context layout matches; an original-header caller decodes four upstream entries to expected sizes and CRCs. |
| Eleven missing QuickJS runtime/linker exports | Restore visibility of three real current-NDK exception helpers in a private runtime archive; select the existing out-of-line deleting destructor; define seven symbols at actual `.data`/`.bss` boundaries. | Actual ARM64 build preserves all 393 original exports, original SONAME and dependency list. All three load segments satisfy 16 KiB alignment. Every runtime object section and symbol is compared: only visibility for the three reviewed symbol names may change. Final boundary addresses are checked against real sections. |
| Existing JNI string and deallocation defects | Preserve explicit UTF-8 lengths through evaluation, compilation, results and callbacks; check allocation failures; replace mismatched `delete[]` on `strdup` memory with `free`. | Fifty-two behavioral assertions pass through the unmodified original Java `classes.jar` and actual JNI wrapper, including Unicode, embedded nulls, callbacks, errors, bytecode compilation/execution and repeated context lifetimes. |

The QuickJS runtime uses the current, verified Android NDK 28.2.13676358.
Its original AArch64 `libc++abi.a` SHA-256 is
`da34de171d83e7e9fb0d7b99ce9b0ac88ce5368dd3b581efe13971ef6152edbe`.
The copy changes eight visibility entries for three symbol names (three
definitions and five references); its instructions, relocation data,
constant data and all other symbols remain identical. The final shared object
is linked normally with the required 16 KiB settings. No dummy functions,
compiler downgrade, or load-segment header adjustment is used.

The host JNI check retains the original Java API. Its `-Xcheck:jni` diagnostic
log still reports 22 existing wrapper exception-check warnings; the 52 passing
behavioral assertions are not a claim that every JNI error path is clean.
The report separates behavioral success from clean JNI diagnostics, and the
readiness gate requires both. Correct error propagation needs coordinated
proxy-construction and cleanup changes; warning-only suppression is excluded.
The original Java exception parser also retains location text inside its
filename field. Android device testing remains necessary.

## Checks retained and blockers exposed

The offline preflight now has 29 tests: 12 FFmpeg build-control cases, two
PPMd patch guards, six ELF parser cases and nine downloader cases, plus source
pin validation and syntax checks. The complete QuickJS host and ARM64 build
adds real source/ABI verification; these are not fixture-only checks.

### Archive crypto

Restoring the PPMd functions does not fix the separate Mbed TLS ABI change.
There are 67 missing legacy names, and some retained names accept incompatible
structures. For example, the legacy MPI context is 24 bytes whereas the
current context is 16 bytes on the measured LP64 host. Same-size AES and
SHA256 contexts also changed fields. An incomplete legacy-ABI crypto fork was
investigated but is not included: ordinary selftests do not establish that
the security patch dependency closure or constant-time behavior is correct.
See [the archive source review](NIMIVUE_ARCHIVE_SOURCE_REVIEW.md).

### XML

The libiconv build-control bug is repaired. The selected libxml2 2.15.4 still
removes 246 names from the 1,582-export original XML interface in the host
comparison. The older 2.13.9 interface retains those names but lacks later
security fixes, including some findings missed by a raw commit-only OSV
query. Neither a version downgrade nor merely getting configure to succeed
clears this component. Source pins and all gates remain unchanged. See
[the read-only XML source review](NIMIVUE_XML_SOURCE_REVIEW.md) for the
37-CVE applicability matrix and dependent-fix requirements.

### Image findings

Four raw source findings remain blocking: `OSV-2020-2308`, `OSV-2023-1129`,
`OSV-2022-608` and `OSV-2022-725`. Official upstream records identify verified
fixed builds and the current pins descend from those revisions. The precise
current code/dependency disposition was not completed. No ID suppression is
included. See [the image build and source review](NIMIVUE_IMAGE_BUILD_REVIEW.md).

### QuickJS serialized bytecode

The modern engine evaluates JavaScript and executes its own compiled
bytecode through the original Java API. It rejects the separately generated
2021-engine bytecode fixture with exit 20. The existing readiness gate keeps
this incompatibility blocking until the migration/extension contract has
been explicitly resolved. The app's `JavaScriptEngine` evaluates source text,
but that fact alone does not establish every external extension's behavior.

## Security-validation limits

Automated safety controls stopped part of the vulnerability-reproducer work.
Subsequent investigation was limited to ordinary compilation/selftests,
interface measurements, official advisory text, source history and patch
provenance. No incomplete security fork is integrated and no finding is
cleared on the strength of an empty commit scan alone.

## Actions and preservation

The five-component Actions trial is enabled for
`experiment-11.4.4-native-completion`. Its preflight runs before toolchain
installation; component-specific real-source checks run before or during
compilation. Documentation-only pushes do not spend another native-build
cycle. Workflow artifacts remain evidence-only.

The protected baseline for main is
`97414446b8a95994c72dd33c41c971a89d4d25b8`.
No main update, stable tag, APK publication, production approval, signing
secret access, or signing configuration change is part of this repair.
Actions results must be recorded separately after the exact pushed commit
finishes; this document does not assert a successful CI run in advance.
