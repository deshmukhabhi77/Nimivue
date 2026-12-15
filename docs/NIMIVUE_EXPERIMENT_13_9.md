# Experiment 13.9 — Fast-track essential QA

Date: 2026-12-15. Baseline: 119a1649f8ea804676d9905079fc33a11333d28f. Main observed before documentation commit: 97414446b8a95994c72dd33c41c971a89d4d25b8.

## Verified existing evidence

GitHub Actions run https://github.com/deshmukhabhi77/Nimivue/actions/runs/49518180535 succeeded for build and controlled-update. Build job 152450289355: 36 JVM tests, zero failures/errors/skips; both complete runtime Maven graphs scanned with no advisory matches; all 184 native records match Beta 25; permanent beta signing and five APK builds verified. Controlled-update job 152463666557: actual Android emulator notification, manual check, wrong SHA-256 rejection, notification retry, verified download, Android installation without uninstall, private sentinel and UID preserved, restart, same version not offered. Maintainer reported the ARM64 candidate working on physical device; detailed playback/extension/stability testing was not independently observed.

Artifacts: ARM64 16869028823; all architectures 16870040386; regression reports 16870230481; Maven evidence 16869736978; controlled updater evidence 16869209560.

## Release gates

This is evidence review, not a new build or new physical-device test. Production signing/package and live release feed compatibility must be verified before publication, including whether existing beta installs can upgrade without data loss. Dedicated playback and extension smoke tests, critical native/build-time security assessment, distribution licences and corresponding source obligations, and 16 KiB compatibility remain unresolved. Noncritical native remediation may be deferred by maintainer decision, but critical exploitable findings or distribution compliance failures must block publication. Native binary equality is not proof of security or 16 KiB compatibility. No release authorization granted.

## Decision

Proceed to Experiment 14 preparation only; public release remains on hold until release gates are resolved. No application, signing, or workflow changes in this documentation commit. Do not publish or merge main.
