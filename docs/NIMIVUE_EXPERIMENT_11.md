# Experiment 11 — production readiness (4 December 2026)

Status: feature freeze; public stable release NOT approved.

## Fixed application baseline

Source commit 1341c18fddd814b80db9df806ab513c64471e57a on experiment-ui. Optimized beta build [#15](https://github.com/deshmukhabhi77/Nimivue/actions/runs/47314107300) and production preflight [#19](https://github.com/deshmukhabhi77/Nimivue/actions/runs/47314107277) completed successfully. All seven migration tests passed, including the new callback-ordering regression test. The owner reported the beta working on a phone. Device model, Android version and individual test results were not supplied; do not interpret the report as full production acceptance.

The separate production package com.dhiyugata.nimivue, version 1.0.0 / code 133, remains unsigned and untested on a device. Beta ID com.dhiyugata.nimivue.beta uses temporary signing in build #15. Back up before uninstalling or switching signatures.

## Verified release evidence

[Preflight artifact 15831261292](https://github.com/deshmukhabhi77/Nimivue/actions/runs/47314107277/artifacts/15831261292), expires 3 January 2027. Independently computed archive SHA-256 matches GitHub metadata: 7c3b836684968f7054455bdbfdba677366d7bf1d6120a632373e7ff09468062f.
- NATIVE-LIBRARIES.tsv: 184 entries; SHA-256 7c3d9a9fcf62c26e0a9d0d710c80df48c9c23c7a4f578979b7723dfd6d4b4c8a.
- EXTERNAL-ARTIFACTS.tsv: 239 entries; SHA-256 897586037d1ed874d472dcf0afa19b8a4e54e7a26b5ed3f153c084ab79250c7d.
- APK-MANIFESTS.txt: 495 reported default/localized application labels all Nimivue, across five unsigned variants.

Both manifest hashes match build #16 and the current approval-hashes report. These are evidence hashes, not release approval. This archive contains reports, not independently inspected production APKs.

## Native dependency action ledger

| Component | Resolved AAR SHA-256 | Required before release |
|---|---|---|
| aniyomi-mpv-lib 1.18.n | a08c2d3345fb1f46f7ffe2f68999f244666de4a1ed1f90a0cef6c1c761a6d793 | Verify upstream 1.17.n prebuilt AAR and exact MPV/linked library build inputs |
| ffmpeg-kit 1.18 | f3cfbd97f85ba25bcd6c594227d10df612f69ad4499576b65a4aa01190be21d9 | Obtain corresponding source and exact build configuration for GPL-enabled FFmpeg and other native libraries |
| torrserver 0.1.1 | b59452445baf3a130444bf74ebd3bf4dc8279bfd772309493b29fe5eda5ca713 | Recover modified Go tree and bridge, build instructions and module checksums |

See [third-party review](THIRD_PARTY_REVIEW.md), [Experiment 08 actual APK audit](audit/EXP08_ARM64.md) and [earlier source-provenance review](https://github.com/deshmukhabhi77/Nimivue/tree/experiment-09.2-review). No corresponding-source bundle or complete vulnerability review has been verified. Obtain exact AAR/source/build materials for each architecture, map transitive components, evaluate current advisories and combined licensing with qualified advice. Do not remove dependencies or alter existing features to bypass review.

## Owner-only actions

- Confirm publisher authorization, brand rights, service terms and provide an operational private privacy/support email address. Keep PRIVACY.md marked draft until reviewed.
- Generate or reuse the intended owner-controlled permanent production keystore according to [Windows signing instructions](NIMIVUE_SIGNING_WINDOWS.md); do not generate replacements if an intended key already exists. Back it up securely.
- Create the nimivue-production environment and four signing secrets privately. Pin the public certificate fingerprint. Never send key material or passwords in chat. Owner may separately configure persistent beta signing.
- Keep NIMIVUE_RELEASE_APPROVED unset or false. Complete source/licensing/security/privacy review before setting approved commit/hashes and tagging a candidate.
- After signing clearance, test production install, compatible backup restore, playback, reader, extension setup, tracker redirects and same-certificate updates. Public distribution remains a separate manual decision.

## Verification boundaries

The tested application commit and main branch remain untouched. This review is maintained separately to preserve the evidence-bound source SHA. If review documentation is later merged into experiment-ui, run a fresh preflight for the exact candidate commit. No signing secrets, release tags, production APKs, public release or legal clearance created by this experiment.

## Experiment 11.1 — align with verified Nimiflow release process (9 December 2026)

Reference: Nimiflow 1.0.1, tag nimiflow-v77, verified latest stable GitHub release. Its separate signed build, pinned certificate, regression reports, source/dependency inventory and verified publication are the process model, not a license-clearance model. Nimivue is a separate project and must use its own keystore and certificate. Do not copy Nimiflow credentials, package ID, workflow secrets or binary dependencies.

This branch adds early production signing-presence validation (boolean flags only), an exact repository guard, and test XML uploads even when unit tests fail. Evidence-only CI runs on experiment-11.1-release-hardening; the tested experiment-ui branch remains unchanged. Production workflow retains its explicit release approval, tag, reviewed commit, native/external hash and certificate gates; it only uploads a candidate and cannot publish automatically. Do not create a release tag or turn on approval until the unresolved native corresponding-source, licensing, vulnerability, privacy and owner-signing gates are complete. Before signing any candidate, integrate reviewed workflow changes into experiment-ui and run a fresh exact-commit preflight. No production approval, key or APK is created by this change.

## Experiment 11.3

See [dependency/security audit](NIMIVUE_EXPERIMENT_11_3.md). Signing configuration was owner-reported complete; signing is not yet tested. Publication remains blocked.
