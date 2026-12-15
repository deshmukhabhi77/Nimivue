# Experiment 13.6.5 - Emulator recovery; reuse verified Beta #25

The exact evidence archive from run 49487304761, artifact 16856186039, records:
```
ERROR | Unknown AVD name [nimivue-ci], use -list-avds to see valid list.
ERROR | HOME is defined but there is no file nimivue-ci.ini in $HOME/.android/avd
```
The prior run returned 124 while waiting for ADB. AVD creation was not verified before launch. Its fixture log confirmed the local TLS server started. Both signed APK manifests and artifact checksum checks succeeded. The application updater test did not execute.

This branch replaces only the experiment's CI workflow with a test-only workflow, reusing the exact unexpired Beta #23 and Beta #25 all-architecture bundles from runs 49479165749 and 49487304761. Artifact IDs and published archive digests, source commits, per-APK SHA-256 hashes and actual certificate/package/version checks remain pinned. No APK rebuild, signing secret access, main change, runtime source modification, or release publication.

The harness uses one explicit isolated ANDROID_AVD_HOME, a named hardware profile, a finite noninteractive creation timeout, validates the AVD pointer and config, and requires the emulator to list it before launch. Boot polling checks the actual emulator process, adb device status, boot-complete property and package manager readiness with bounded per-command timeouts. It records stage-specific diagnostics and preserves the original failure status. A local-only TLS metadata preflight verifies the exact fixture and certificate before boot. Test CA/hosts modifications remain limited to the disposable emulator. No override or credential is added to the application.

All existing update notification, manual check, bad digest rejection, notification retry, Android installer, UID/sentinel preservation and current-version assertions remain required. Diagnostics cannot replace failed assertions. The previous 22 dependency and 31 JVM tests are already verified on the exact reused candidate; this workflow does not rerun Gradle. Actual Android boot and end-to-end behavior remain unverified until this run finishes. AOSP x86_64 test evidence does not substitute for ARM64 phone testing or live release-feed approval. The artifact bundles expire on December 29, 2026.
