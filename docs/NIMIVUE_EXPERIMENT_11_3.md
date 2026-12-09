# Experiment 11.3 — security and corresponding-source review (9 December 2026)

Status: OPEN. No stable publication approved.

## Independently verified CI #20 evidence
- Reviewed commit 3cf8f9a07cb613f042af576f72e2015e2378c597, production version 1.0.0 (133).
- [Preflight archive](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48268377037/artifacts/16267227248): SHA-256 187d12982b421ad326a3dcf4e370e4ecf3286d5975ddc040cd4f40adacf9f34b matches GitHub.
- [Regression XML archive](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48268377037/artifacts/16267926015): SHA-256 4518c8ca5b7415d1a0481a08eb7d6dadcb6e93ed461780c5396121701fe66ba8 matches GitHub. Parsed 10 suites, 86 tests, zero failures/errors.
- 239 external artifact rows, 236 unique Maven components, 184 native APK entries. Manifest hashes unchanged from CI #19.

## Native provenance and security findings
- MPV: the old jmir1/mpv-android repository redirects to aniyomiorg/aniyomi-mpv-lib (repository ID 438724101). [Release 1.17.n](https://github.com/aniyomiorg/aniyomi-mpv-lib/releases/tag/1.17.n) contains an AAR of 14,864,948 bytes, matching the resolved size. Annotated tag 4ad07ea2d7f08781e8d870d1f174588e7a3af113 resolves to commit 484373b7cb772d43405c4312af1ad4f508f6dbd0. Release metadata lacks an asset digest. Download and hash, then verify native library source inputs, patches and build flags.
- FFmpeg-kit: [release 1.18](https://github.com/jmir1/ffmpeg-kit/releases/tag/1.18) asset metadata SHA-256 f3cfbd97f85ba25bcd6c594227d10df612f69ad4499576b65a4aa01190be21d9 matches resolved artifact. Binary clues identify GPL-3.0-or-later and n7.1. [Official security advisories](https://ffmpeg.org/security.html) list fixes in 7.1.1 and 7.1.2, including CVE-2025-0518 and CVE-2025-59728. Verify exact patch coverage and applicability, or rebuild from maintained audited sources. Do not equate wrapper version with native FFmpeg version.
- TorrServer: the named source repository and v0.1.1 release still return 404. The prior embedded Go metadata indicates a modified source tree. Even a matching Maven Central binary will not establish corresponding source. Obtain exact source/build materials or replace/rebuild from auditable source while preserving functionality.

## Automated checks
On this isolated branch, CI retains an upstream AAR hash verification report and an OSV batch report of the actual resolved Maven coordinates. OSV queries deduplicate coordinates, validate response count and paginate. Scan failures are visible; even zero matches do not imply native code or whole-app security clearance. The local environment could not resolve api.osv.dev, so live queries are delegated to GitHub Actions. No binary or secret is uploaded by these additional checks. The provenance script checks the hashes from CI #20; rerun/review against the exact new manifest if dependencies change.

## Release blockers
- Exact native source, patches, build configuration, license compatibility and required distribution materials.
- Review OSV findings and native advisories; check embedded libraries not covered by Maven.
- Owner reported successful creation of separate production key and four environment secrets plus pinned certificate; actual signing remains untested.
- Confirm operational private privacy contact and verify production device/install/upgrade compatibility.
- Keep release approval unset or false. No production tag, APK release or feature change. Integrate the reviewed branch and rerun exact-commit CI before any approved candidate.
