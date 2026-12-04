# Experiment 10 — Nimivue identity and release evidence review

Status: **release preparation only; no production distribution approved** (4 December 2026).

## Verified build evidence

[CI build #16](https://github.com/deshmukhabhi77/Nimivue/actions/runs/47303435020) passed all stages for source commit af6f5b53dc99a868a167986642e0306a82f0e964, version 1.0.0, version code 133. The [preflight artifact](https://github.com/deshmukhabhi77/Nimivue/actions/runs/47303435020/artifacts/15826930225) was downloaded and its archive SHA-256 independently recomputed as d7ad2fea5b813593228b6736df407cbd0329fe46abf2568fa760f116bd7a633c, matching GitHub metadata.

All five unsigned variants (universal, ARM64, ARMv7, x86, x86-64) report production package com.dhiyugata.nimivue, minimum SDK 26, target SDK 36, and the exact application label Nimivue. All 495 default/localized application label lines across the five manifests match Nimivue. The preflight now explicitly rejects a different default or localized application label. The rule was tested against the downloaded manifest text and a synthetic incorrect localized label; a fresh CI run is required to verify the new commit.

The archive contains nine reports, not APK bytes. The external artifact manifest contains 239 data rows and the native manifest contains 184 data rows (23 for each ABI-specific APK plus 92 for universal; these are entries, not 184 distinct libraries). The two independently recomputed manifest hashes match APPROVAL-HASHES.txt:

- NATIVE-LIBRARIES.tsv: 7c3d9a9fcf62c26e0a9d0d710c80df48c9c23c7a4f578979b7723dfd6d4b4c8a
- EXTERNAL-ARTIFACTS.tsv: 897586037d1ed874d472dcf0afa19b8a4e54e7a26b5ed3f153c084ab79250c7d

These hashes are historical evidence for build #16, not approval values for a later commit. No FAILED tokens appeared in the reported dependency graph.

## Native-source review

| Resolved AAR | SHA-256 reported by CI |
|---|---|
| com.github.aniyomiorg:aniyomi-mpv-lib:1.18.n | a08c2d3345fb1f46f7ffe2f68999f244666de4a1ed1f90a0cef6c1c761a6d793 |
| com.github.jmir1:ffmpeg-kit:1.18 | f3cfbd97f85ba25bcd6c594227d10df612f69ad4499576b65a4aa01190be21d9 |
| io.github.secozzi:torrserver:0.1.1 | b59452445baf3a130444bf74ebd3bf4dc8279bfd772309493b29fe5eda5ca713 |

All four ABI-specific reports contain GPL-3.0-or-later FFmpeg license clues. The five ARM64 native hashes documented in [Experiment 08 audit](audit/EXP08_ARM64.md) match the new reported ARM64 hashes. This does not independently establish the bytes of the unsigned APKs or AARs, which were not included in the report artifact. The previously inspected ARM64 TorrServer indicates a modified source tree; exact matching source and build materials are still missing. See [Experiment 09.2 review branch](https://github.com/deshmukhabhi77/Nimivue/tree/experiment-09.2-review) and [third-party review](THIRD_PARTY_REVIEW.md).

Before distribution: obtain the exact artifacts and corresponding source and build materials, verify transitive licenses and vulnerabilities, determine combined GPL/LGPL obligations with qualified advice, and document all applicable notices. Do not assume a clean dependency resolution or matching manifest equals compliance or a clean vulnerability scan.

## Repository rename — owner action

The public product name is Nimivue. The Android application ID, beta ID, upstream attribution, compatibility identifiers and signing keys must not change simply because the repository is renamed.

The current repository remains deshmukhabhi77/aniyomi-lab. The requested target is deshmukhabhi77/Nimivue. The target lookup returned 404 at review time, which does not guarantee availability. The owner must rename the repository in [Settings > General](https://github.com/deshmukhabhi77/Nimivue/settings) after checking availability. The connected GitHub tools cannot edit repository name or administrative settings.

After the rename, update the exact repository/Pages paths (not global occurrences of Aniyomi) in README, privacy notice, release and signing guides, issue templates, the app release checker, About/help/extension-guide links and tests, plus the gh-pages website. Verify the actual GitHub Pages URL and configure redirects where feasible: do not assume Pages links redirect. Verify old and new repository links, Actions access, secrets/environment names, historical downloads and the release checker before publishing. Do not recreate a repository at the old path or change package IDs. Preserve main and original open-source credits. The current working URLs remain in source until the real rename is confirmed.

## Owner-only signing and privacy

Follow [Windows signing guide](NIMIVUE_SIGNING_WINDOWS.md). Never share private key or passwords. The public certificate fingerprint and secret names may be checked without exposing secret contents. The production package must be tested separately, including migration from beta, subsequent update and tracker redirects.

Manifest review confirms broad storage access, package visibility, extension install/delete, background/foreground service, notification and biometric permissions. Review necessity and exact data behavior; retain the draft privacy notice until the owner supplies a real private support/privacy contact and confirms publisher and brand rights.

Do not set NIMIVUE_RELEASE_APPROVED, create a production tag, or publish until new CI evidence, licensing/security/privacy review and production acceptance gates are satisfied as described in [release runbook](NIMIVUE_RELEASE.md). No signing material or repository settings were modified during this experiment.

## Experiment 10.1 update (4 December 2026)

The owner has renamed the same repository (ID 1478793786) to deshmukhabhi77/Nimivue. The preceding rename plan is retained as historical context. App and documentation links are migrated, and the gh-pages branch was updated in commit 23d2a52f9df4d3377c233d6e99a066013204e653. Live Pages availability and new CI/device verification are pending; no release approval or signing credentials were changed.
