# Experiment 09 — final release preparation

Status: feature freeze and preparation, not public release.

Experiment 08's optimized APK and CI succeeded; maintainer confirmed it works on a phone. No app feature changes are introduced. The original main branch is untouched. GitHub Releases is the first production channel.

## Work completed

- Actual ARM64 APK inspection: checksum and 23 native-library hashes match. See audit/EXP08_ARM64.md for embedded GPL FFmpeg and modified TorrServer findings.
- Evidence-only CI builds all unsigned production variants and tests the app without uploading APKs. It records exact package/version, alignment, permissions, runtime graph, external artifact SHA-256s, native binary SHA-256s and embedded clues.
- Require owner-approved source commit and matching evidence hashes before production signing. Validate the final package, version, alignment, certificate and native-library hashes; keep public publication manual.
- Restrict ordinary CI to read-only permissions and experiment-ui. No inherited upstream release automation in that branch. Docs/release-tool-only changes do not trigger a new beta APK. Existing feature-build and manual beta workflow remain available.
- Updated changelog, owner Windows signing instructions and draft GitHub release notes.

## Outstanding release gates

1. Review new preflight results and exact artifact manifests. It is not a complete vulnerability scan or proof of compliance.
2. Resolve native GPL/LGPL and other dependency obligations. Obtain exact corresponding sources including modified TorrServer bridge/build tree, or rebuild/replace affected components from fully auditable sources. Verify combined distribution licensing with qualified advice.
3. Owner generates and backs up production signing key, sets private environment secrets, and pins the public fingerprint.
4. Owner confirms publisher/name rights, operational private support/privacy contact, and final privacy policy.
5. After clearance, sign and test the production candidate on a device, including separate-package backup migration and subsequent update compatibility; approve release materials and manually publish verified tag.

Do not set NIMIVUE_RELEASE_APPROVED yet. A passing build does not authorize public distribution.
