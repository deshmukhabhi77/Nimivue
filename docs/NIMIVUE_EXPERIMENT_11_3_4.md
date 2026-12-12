# Experiment 11.3.4 — ARM64 native integration trial (9 December 2026)

Status: experimental build only; stable publication not approved.

## Verified baseline

Experiment 11.3.3 source compile and Go source/candidate discovery both passed in [run 48287708154](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48287708154). Independent archive SHA-256s match GitHub: FFmpeg evidence 3bfe645a4b5ab34fcb4f58242a118e15f695e557e28f70214dba6b5d7644b4c3; Go evidence 7e5aded11f0422195dbe89cb12e3445d9283066d112cb1f089ddd3a960dbb13a. GitLab API returned public project 83484393, exact commit 0b03be8e9cbd6330a5f75397d8856efc1bd35376, 87 files including server/bridge/torrserver_bridge.go, server/go.mod and server/go.sum. That is the clean source revision; it does not recover the original unpublished modifications. The local environment cannot fetch GitLab directly, so the actual source checkout and tests run in CI.

## Implementation

- Build new TorrServer ARM64 c-shared candidate from the exact clean source revision. Preserve embedded build flags nosqlite,nomsgpack, trimpath and Android ARM64. Use Go 1.26.11 and selected zero-match candidate versions quic-go 0.59.1, crypto 0.59.0, image 0.45.0, net 0.62.0, text 0.41.0. Verify modules, retain go.mod/go.sum diff, run Go tests, inspect embedded version information. Do not assume upgrades compile together or clear all transitive advisories.
- Compile FFmpeg 7.1.6 using the successful upstream recipe and pinned sources from Experiment 11.3.3. Stage nine native libraries only in the runner temporary directory.
- Verify the original three AAR hashes. Compare ARM64 ELF machine, SONAME, linked imports, public symbols and new shared-library dependencies. Reject mismatches rather than bypass them. Preserve original wrapper classes, JNI bridge libraries and all non-target entries. Repack three AARs into a temporary local Maven mirror with original POMs. This is an integration compatibility trial, not complete source-built MPV/FFmpeg-kit wrappers or a redistributable release.
- Opt-in Gradle property limits this experiment to ARM64 and the three mirror coordinates. Normal builds retain all four architecture splits and universal. Reject changes to unrelated 234 runtime artifact rows or 13 untouched ARM64 native entries, and verify all ten replacement hashes actually appear in the unsigned APK. Rerun existing application unit tests and OSV checks. Fresh Go advisories fail verification.
- Only reports, patch and generated bridge header are uploaded; no native binaries or APK are uploaded. Production signing keys are never accessed. The workflow is triggered only on experiment-11.3.4-native-integration.

## Remaining gates

Actual build/integration results are pending. Static ABI checks do not prove runtime playback or torrent behavior. Need full wrapper/native corresponding source and build materials, audit other linked native dependencies, rebuild other ABIs and test installation/playback/backup/update compatibility. Preserve main and the previous device-tested branch. Do not set NIMIVUE_RELEASE_APPROVED or create a production tag. No production APK or stable publication.


## Experiment 11.3.5 — resolve conflicting Go dependencies

[Integration run #1](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48289702962) fetched the exact public TorrServer revision, verified Go 1.26.11 and compiled FFmpeg 7.1.6 successfully. TorrServer failed at go get: x/crypto v0.59.0 requires x/text v0.44.0 and x/net v0.62.0 requires x/text v0.43.0. The previously selected x/text v0.41.0 was too low. No new TorrServer binary or integrated APK was built. A second failure arose because Maven OSV scanning ran without its manifest.

- Change x/text to v0.44.0 in the source build and minimum-version guard. Check the jointly resolved Go source graph and the six targeted components (including the stdlib) against OSV before compilation; retain actual selected versions, graph hash, advisory matches and dependency patch. The final embedded Go scan still checks all linked modules; do not interpret the targeted preflight as full security clearance.
- Reorder native jobs to fail early on the Go build, and only run Maven scanning when its dependency manifest exists. All evidence uploads still run on failures.
- Independently verified baseline archive 16272588283 SHA-256 24e93e8c5a78ef5a124e54cf55efb519e5f5d9cb13861414a8232fdf6f2e165d and recalculated the unchanged-dependency guards: 234 unrelated artifact rows (a3a3d22a90db16ea339fcb0056e09d15fc8fa1d1c92d965131c6d1da69145731) and 13 unchanged ARM64 native entries (38e3fceebd10042064693ab376d3f7e8f60ec8cfcc88e0e1298a46d854aa6370). Keep the static ABI, original AAR hash, unrelated byte, regression test and full embedded security checks unchanged.
- Isolated branch experiment-11.3.5-native-conflicts. No application feature code, main branch, working beta, or production signing settings changed. Integration and native license/source clearance remain open; no stable release authorized.


## Experiment 11.3.6 — Go source compatibility (12 December 2026)

[Integration run #2](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48292011705) resolved the version conflict and verified modules. Downloaded archive 16279791866 SHA-256 independently matches GitHub (449b59dc341031fdd70afd6a488ca52468b7af681dc50129df3e5269c00bde64). GO-RESOLUTION-PREFLIGHT.json records 237 selected modules and zero OSV matches for the six targeted components: quic-go v0.59.1, crypto v0.59.0, image v0.45.0, net v0.62.0, text v0.44.0 and Go stdlib 1.26.11. This is not complete graph clearance. The next blocker was go test's vet check: server/web/api/utils/link.go:72:39, fmt.Errorf call has arguments but no formatting directives. No rebuilt shared library or integrated APK was produced.

Direct raw GitLab access from the authoring environment is unavailable. The actual source edit is performed in CI against pinned clean revision 0b03be8e9cbd6330a5f75397d8856efc1bd35376. A standalone Go AST helper requires exactly one fmt.Errorf call with a literal format lacking directives at the reported line; otherwise it stops rather than guessing. It retains the literal message and original arguments, appending %v directives without introducing error wrapping. Six synthetic checks cover correct edit, wrong line, already valid call, multiple arguments, ambiguous calls and escaped percent. The helper is not linked into the app. Record the actual before/after source patch and changed files. Explicit go vet and full go test stay enabled. No dependency downgrades, disabled validation, ABI exceptions, or relaxed scan thresholds.

If upstream source does not match the narrowly defined pattern, review the CI evidence before revising the patch. All prior native ABI, APK hash, unrelated dependency and security guards remain unchanged. Integration success, runtime playback, other ABI builds, exact corresponding source and licensing clearance remain unverified. Do not publish an APK or change production signing approval.
