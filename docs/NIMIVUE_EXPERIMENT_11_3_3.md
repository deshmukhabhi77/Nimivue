# Experiment 11.3.3 — native remediation probes (9 December 2026)

Status: OPEN. No stable publication or production signing approval.

Verified baseline: [CI #23](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48282818272) on a0341c2b757061be0b50772380ea28d10b048d02. The downloaded preflight archive SHA-256 independently matches GitHub: 24e93e8c5a78ef5a124e54cf55efb519e5f5d9cb13861414a8232fdf6f2e165d. All 184 native APK entries match resolved AAR/JAR payload hashes. Maven scan reported zero matches. Go report identifies six components with advisories: quic-go v0.59.0, x/crypto v0.51.0, x/image v0.33.0, x/net v0.55.0, x/text v0.37.0 and stdlib 1.26.4. Component-level matches are not call-level applicability findings.

## FFmpeg compatibility source compile

Official [FFmpeg release listing](https://ffmpeg.org/download.html?aemtn=tg-on) identifies 7.1.6 released December 1, 2026. The annotated n7.1.6 tag resolves to bfc1195a2bc9b3d88cd4d1fddfb23193a6ef08ee. Use the same FFmpeg 7.1 family to reduce major-version ABI/API changes, not as a guarantee of compatibility or all-advisory clearance. [Security list](https://ffmpeg.org/security.html).

Isolated ARM64 compile uses the reviewed MPV 1.18.n recipe at da7c885c18ae117ca27239c562ea7572fce3d4f5 with a version-only depinfo patch. Pin the formerly floating dav1d dependency to selected compatibility input 1.5.1 (42b2b24fb8819f1ed3643aa9cf2a62f03868e3aa), libxml2 2.13.5 (de918d45e1b2276a28a4cd32bcf556bef65284e4), NDK r27c, and mbedtls 3.6.2 release tar verified against publisher checksum. The latter dependencies are retained/selected for experimental compatibility, not represented as fully patched or the exact old build inputs. Compile retains upstream JNI, MediaCodec, mbedtls, dav1d, libxml2, GPL/version3 configuration. Reports and patch only, no shared library or APK publication. A successful probe does NOT prove complete MPV/FFmpeg-kit integration or full native dependency security; build both wrappers and all ABIs, audit source/license/patches and perform device tests before substituting any dependency.

## TorrServer source recovery and remediation

Official Maven POM identifies https://gitlab.com/Secozzi/torrserver/ and GPL-3.0. Verified sources JAR SHA-256 9ccb4779ff213296bcbf098d7a999762b12fdd8180d16301f172c510239c53fb contains only META-INF/MANIFEST.MF and xyz/secozzi/torrserver/TorrServer.kt; no Go files, go.mod or go.sum. Public web access to GitLab could not be verified. CI probes unauthenticated official project and embedded revision API, listing source/build files if available. Even a clean matching revision cannot establish the modified tree (vcs.modified=true). Request exact modified native tree, bridge, Go module and replacement versions/checksums, build flags and source/license materials from publisher if absent. Do not substitute an arbitrary upstream checkout or attempt binary patching.

GO-REMEDIATION-CANDIDATES.json tests stable newer versions of the six affected components against OSV, using Go module proxy and official Go release metadata. Limit to same major (same minor for stdlib) and first 80 candidates; report exact versions and matches. Zero-match candidates are starting points only; actual source, rebuild, Go tests, native integration and fresh embedded binary scan are still necessary. Keep quic-go API compatibility in mind.

## Boundaries

No app code, Gradle dependency versions, main branch, production signing settings or existing beta changed. Prior CI #23 remains the application baseline. The separate workflow is an actual ARM64 source-build experiment plus live Go candidate discovery, not an app release. No production APK, public release tag or approval change. The release gate remains closed until full corresponding-source/license and security review and production device testing are completed.
