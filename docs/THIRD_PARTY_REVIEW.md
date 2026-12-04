# Third-party review — release gate

Status: **INCOMPLETE — no public production distribution until resolved.**

The application source is inherited under Apache-2.0, with retained original credits and license. The native AARs and their linked libraries have independent terms. The in-app third-party list is useful but not sufficient to certify native compliance.

## Verified source-level findings (1 December 2026)

| Dependency from gradle/aniyomi.versions.toml | Source review | Action |
|---|---|---|
| com.github.aniyomiorg:aniyomi-mpv-lib:1.18.n | [Tag LICENSE](https://github.com/aniyomiorg/aniyomi-mpv-lib/blob/1.18.n/LICENSE) is MIT for the wrapper. [JitPack recipe](https://github.com/aniyomiorg/aniyomi-mpv-lib/blob/1.18.n/jitpack.yml) points at a prebuilt 1.17.n AAR from jmir1/mpv-android. The repository's [FFmpeg script](https://github.com/aniyomiorg/aniyomi-mpv-lib/blob/1.18.n/buildscripts/scripts/ffmpeg.sh) enables GPL and version3, but that alone does not prove the exact AAR configuration. | Identify the resolved AAR hash, matching mpv/native library revisions, actual build flags, complete corresponding sources and GPL/LGPL compatibility. |
| com.github.jmir1:ffmpeg-kit:1.18 | [Tag LICENSE](https://github.com/jmir1/ffmpeg-kit/blob/1.18/LICENSE) is LGPL-3.0; [release build](https://github.com/jmir1/ffmpeg-kit/blob/1.18/.github/workflows/android-release.yml) uses the LTS configuration. GPL-enabled configurations have different obligations. | Verify the exact downloaded AAR and bundled binary configurations, provide required source, license and relinking materials. See [FFmpeg legal guidance](https://ffmpeg.org/legal.html). |
| io.github.secozzi:torrserver:0.1.1 | Exact native source and license not established. | Identify Maven metadata, source revisions, notices and binary obligations. |
| Other transitive Java/Kotlin and native dependencies | Not fully audited. | Resolve releaseRuntimeClasspath, inventory APK native .so files, validate actual licenses and versions. |

The copied MIT wrapper, LGPL-3.0 and GPL-3.0 license texts are in app/src/main/assets/licenses. These copies alone are not a complete compliance package.

## Required before release

1. Resolve and record exact dependency checksums, native source commits, build flags, and all transitive component licenses for every distributed ABI.
2. Obtain and provide corresponding source/build/relinking materials as required by each applicable license. Resolve any license incompatibilities with qualified advice.
3. Confirm rights to all app/store artwork, name and content; keep external sources optional and lawful. No content authorization is implied by the code license.
4. Verify tracker service terms, separate app identity/client credentials where required, and registered OAuth redirect URIs. The beta retains inherited callback compatibility; if Aniyomi is also installed, Android may present a chooser.
5. Finalize the privacy notice, contact and permissions review. Review broad storage, package visibility, extension installation and all applicable platform policies before any store submission.
6. Record the completed review against a specific source commit and artifact hashes. Do not set NIMIVUE_RELEASE_APPROVED until that review, device testing and CI pass.

No production release or Play Store approval is claimed. See [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0.html), [FFmpeg legal considerations](https://ffmpeg.org/legal.html), and [Google Play intellectual-property policy](https://support.google.com/googleplay/android-developer/answer/9888072).

## Experiment 07 audit evidence

The optimized beta and production-candidate workflows generate NATIVE-LIBRARIES.tsv (APK filename, native ZIP entry, uncompressed byte length and SHA-256) and DEPENDENCIES.txt (resolved Gradle dependency graph). Match these actual binary hashes to the applicable source revisions and license obligations. The native inventory reports what is present, not a legal determination; a failed or incomplete graph must be resolved before release. Production signing also requires an exact owner-approved source commit. License clearance remains pending.

## Experiment 09 — actual ARM64 binary findings (3 December 2026)

[Audit evidence](audit/EXP08_ARM64.md) was obtained by downloading the completed Experiment 08 Actions artifact and inspecting the APK without executing it. The APK SHA-256 matches the build checksum and all 23 native ARM64 entries match the native inventory hashes. The dependency report resolves the three native components listed above.

**Confirmed GPL build:** libavcodec.so and libavutil.so contain GPL version 3 or later license strings and embedded configure flags --enable-gpl and --enable-version3; libavutil identifies FFmpeg n7.1. This resolves the prior uncertainty for the inspected ARM64 binary. Its wrapper's LGPL/MIT license does not change that binary's license. See [FFmpeg legal guidance](https://ffmpeg.org/legal.html) and [GPLv3 section 6](https://www.gnu.org/licenses/gpl-3.0.en.html#section6). Determine the applicable licensing for the combined distribution with qualified review; do not silently relicense third-party code.

**TorrServer provenance:** go version -m reports server/bridge, module server (devel), vcs.revision 0b03be8e9cbd6330a5f75397d8856efc1bd35376, vcs.modified=true. The exact modified tree and bridge code have not been obtained. Upstream YouROK/TorrServer identifies GPL-3.0; do not assume the published upstream tree alone corresponds to the modified binary.

Experiment 09 creates a report-only release preflight that records the external module artifacts and hashes, native binaries and clues, and manifest/permission data for every production APK variant. The production build requires exact approved native and external artifact manifest hashes and the reviewed commit before signing. These reports are supporting evidence, not a complete SBOM, vulnerability audit, or legal clearance.

**Status remains INCOMPLETE.** Obtain exact source and patches/build configuration or replace/rebuild affected components from known compliant source, verify license compatibility, document all third-party obligations, and complete security/privacy/device review. No production publication is authorized yet.


## Experiment 09.2 — source provenance and production signing preparation (4 December 2026)

Status: **OPEN — not cleared for distribution.** Review base: b9f06169a88e7e04454a1551c59db7268767f66a. This documentation-only review branch is isolated from experiment-ui so CI run [#15](https://github.com/deshmukhabhi77/aniyomi-lab/actions/runs/47295861549) is not superseded. Reconcile these findings against the eventual successful production preflight before merging.

### Source recovery ledger

| Component | Evidence verified in this review | Outstanding evidence |
|---|---|---|
| MPV wrapper 1.18.n | [Tagged JitPack recipe](https://github.com/aniyomiorg/aniyomi-mpv-lib/blob/1.18.n/jitpack.yml) downloads the prebuilt [1.17.n AAR](https://github.com/jmir1/mpv-android/releases/download/1.17.n/aniyomi-mpv-lib-1.17.n.aar), rather than compiling native code from the wrapper tag. | Download/hash original release asset; compare with resolved artifact and packaged native libraries; establish exact native source revisions, patches, toolchain and build flags. The downstream 1.17.n source ref could not be independently resolved in this review. |
| FFmpeg-kit 1.18 | [Tag commit 0f1bfb5](https://github.com/jmir1/ffmpeg-kit/commit/0f1bfb5d9ca2711e723406b25f0aa6a0c1500826); [JitPack recipe](https://github.com/jmir1/ffmpeg-kit/blob/1.18/jitpack.yml) fetches the [published AAR](https://github.com/jmir1/ffmpeg-kit/releases/download/1.18/aniyomi-ffmpeg-kit-1.18.aar). [Release workflow](https://github.com/jmir1/ffmpeg-kit/blob/1.18/.github/workflows/android-release.yml) runs `./android.sh --lts --disable-arm-v7a-neon --enable-cpu-features`. | Match downloaded AAR and each packaged native binary to its actual build source and linked libraries. Experiment 08 observed GPL-enabled FFmpeg; wrapper release flags alone do not establish the configuration of every binary. |
| TorrServer 0.1.1 | Experiment 08 reports vcs.revision 0b03be8e9cbd6330a5f75397d8856efc1bd35376, vcs.modified=true, server/bridge and Go 1.26.4. Public Maven index lists GPL; the purported Secozzi/torrserver repository and v0.1.1 tag returned 404 during this review. | Recover authoritative Maven POM, AAR, sources archive, exact modified Go source including bridge, module checksums and build instructions. If unavailable, seek corresponding source from publisher or replace/rebuild from auditable source; do not treat an unmodified upstream checkout as sufficient. |

For each distributed ABI, compare AAR and embedded .so SHA-256s to preflight reports; retain exact source snapshots, patches, build instructions, license texts, notices and any required relinking materials. Document which dependency supplied each native library, including duplicate-library resolution. Review GPL/LGPL combined distribution obligations with qualified advice; a license declaration or source URL alone does not close the gate.

### Signing readiness (owner action only)

- Follow [Windows signing guide](NIMIVUE_SIGNING_WINDOWS.md) to generate and securely back up the production key without Android Studio.
- Configure the nimivue-production environment and four secret names listed in the guide. Do not disclose private key material or passwords in chat, issues, repository files or workflow output.
- Pin the public certificate SHA-256 fingerprint. Confirm the production package is com.dhiyugata.nimivue and proposed version is 1.0.0 (code 133); test backup migration from beta and subsequent updates.
- After a successful preflight and completed compliance/security review, record the approved exact commit and evidence hashes. Do not set NIMIVUE_RELEASE_APPROVED or create a production tag during this experiment. Signing and publication remain distinct owner-approved steps.

No production APK, dependency replacement, signing key, GitHub environment setting or release approval was created or changed in this review. The exact source archives and artifact hashes have not yet been recovered and verified.
