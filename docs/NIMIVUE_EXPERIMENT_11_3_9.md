# Experiment 11.3.9 — resilient native remediation (12 December 2026)

## Verified predecessor and root causes

[Build #6](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48971454174) on d41b75aa21699fcfb122c8ddaa121c2196e904b0 compiled the Android ARM64 TorrServer shared library successfully, including the audited anet source compatibility patch, without disabling Go linker protections. The actual downloaded evidence archives were independently SHA-256 verified:
- Integration evidence 16616095932: 690a8ff3d2d310fff56099631ee08922134902690120897c0d47c8ad36334901.
- MPV evidence 16615906346: 788fef1eb20be5b1bf3bf1bf691589460a307a080e0997a05ab05f09e6201bf7.
- Built-Go scan: 57 embedded components, no matches at scan time; library SHA-256 ff903356daf87127972eac77b082bb16de7f1c3530d8327a01a3290e251d6763. The source graph had 237 queried components and 16 graph-only affected modules, absent from both observed Android and host build/test closures. These remain review items, not waived.

The integration job failed *after* successful compilation and embedded scan, during the EXIT trap: shutil.copytree retained the root directory's read-only Go cache mode. The helper changed only descendant modes, not the root itself. The isolated MPV job separately failed before compilation because an AAR fetch received HTTP 429. These were workflow reliability errors, not evidence of a new application feature failure. No integrated APK or MPV replacement was built.

## Reliability remediation

Normalize the copied module root and descendants to owner-writable modes without changing original module cache or contents. Verify source tree digests as before. Use a bounded, guarded cleanup helper on the exact mktemp directory, reject unexpected paths and symlinks, preserve the original exit status, and never run sudo or blanket ignore errors. Reproduced the read-only root issue and verified the correction/cleanup helper locally as a non-root user. Add CI read-only-root and nested-directory fixtures.

Replace direct HTTP retrieval with five bounded retries for transient HTTP/network failures, exponential backoff, and honoring Retry-After (if the requested delay exceeds the bound, do not retry that origin prematurely). Reuse a local Gradle artifact only after SHA-256 and expected size checks. Permit the reviewed release URL and official Maven-coordinate URL as exact-byte fallback for AARs. Pin the three POM hashes independently from run #6 ORIGINAL-AAR-INPUTS.json. Use HTTPS and atomic temporary files, verify all sizes/digests before accepting a file; reject changed content rather than retrying or weakening checksum gates. Apply the same helper to existing checksum-pinned Mbed TLS and Lua archive downloads. Offline tests cover HTTP 429 Retry-After, exponential retry, corrupt content rejection, bounded failure, verified-cache reuse and alternate-origin exact bytes. Run syntax checks, new tests, previous source patch fixtures, native ownership and baseline security gates before expensive native compilation.

## Native security candidates

Prior native source report found 12 matches in five inputs: libass CVE-2026-61627; HarfBuzz CVE-2024-56732, CVE-2026-113679, CVE-2026-113680 and CVE-2026-22693; FreeType CVE-2026-23865, CVE-2026-50811 and CVE-2026-95512; MPV CVE-2026-123095 and OSV-2026-728; libxml2 OSV-2021-777 and OSV-2024-1209.

Replace three font/subtitle source candidates with verified upstream tag commits:
- [libass 0.17.5](https://github.com/libass/libass/releases/tag/0.17.5), commit 4a05d8127f525943ebf45fdc6497c9e665947f0d. [Upstream advisory](https://github.com/libass/libass/security/advisories/GHSA-pjjp-65r7-ppgm).
- [HarfBuzz 15.2.0](https://github.com/harfbuzz/harfbuzz/tree/15.2.0), commit ed51d202cfd0c29372d3ee056eb0dc715688a410. [Debian security tracker](https://security-tracker.debian.org/tracker/source-package/harfbuzz) identifies the recent affected versions through 14.6.0. Verify the current scan and build; do not assume compatibility from a version label.
- [FreeType 2.15.0](https://github.com/freetype/freetype/tree/VER-2-15-0), commit 37515cf56ba3349656049edbed89ffc6f6466f2d. [Upstream release announcement](https://www.openwall.com/lists/oss-security/2026/10/13/1) and [Gentoo advisory](https://glsa.gentoo.org/glsa/202611-16). Debian tracker identifies CVE-2026-50811 as introduced after the older 2.13 series; still include the newer fixed version in the trial.

The separate MPV job now hard-stops if the selected font candidate commit scan is incomplete or reports matches. The scan remains commit-indexed and not complete proof of security. Preserve previous MPV source backports, XML configuration/fuzz-fix scope review, FFmpeg HLS behavior, original JNI and public-symbol checks, all Go/Maven gates. Upstream meson and libass configure requirements inspected: selected HarfBuzz retains tests/docs/freetype options, FreeType retains Meson recipe, libass retains required freetype, fribidi, harfbuzz and libunibreak inputs. Actual Android compilation and output feature parity are pending; the updated MPV candidate remains isolated.

## Release boundaries

Keep main and the device-tested beta unchanged. No application feature code or signing settings changed. No APK or rebuilt native binary is uploaded; only source patches, source evidence and audit reports. Actual native compile and ABI, integrated APK and regression tests are pending. Named IPv6 scopes, UPnP/torrent and playback device tests still required; complete native dependency security coverage, 16 KB support, all ABIs, graph-only advisory review and corresponding-source/license clearance remain release blockers. No stable release approval.
