# Experiment 13.6.3 — Controlled end-to-end beta update test

Baseline: device-tested Beta #23, source 6a746310a00d3e4606c072280d2351e95e09a712, Actions run 49479165749, version code 1023. The next candidate uses the existing permanent beta certificate and monotonically higher workflow version code. This experiment changes only CI, test scripts and documentation. No runtime app code, dependencies, production signing, main, public release or GitHub release assets are changed.

The normal beta build still requires the 18 targeted tests, the full JVM suite, non-debuggable APKs, exact package, certificate and SHA-256 verification for all five ABIs. The new dependent job uses a disposable AOSP x86_64 Android 12L emulator and downloads the verified baseline and current candidate from CI artifacts, without signing credentials. A local HTTPS fixture supplies only the official updater's fixed metadata and APK paths; no external traffic is forwarded. A throwaway TLS CA and host mapping exist only on the disposable test emulator. No test CA, test URL, certificate override, token or fixture is embedded in Nimivue, and none of the setup is intended for a personal phone.

The job checks actual APK signatures and package identity before emulator use. It seeds a test-only app-private sentinel and bypasses onboarding on the disposable emulator. It then requires:

1. Automatic update-available notification from the original Beta #23 APK.
2. Manual About > Check for updates detects the newer version.
3. A real download with intentionally incorrect SHA-256 is rejected; no install notification or version change.
4. Retry via the error notification downloads the exact candidate through the allowed redirect and verifies it.
5. Tapping the verified install notification and confirming Android's normal installer updates the app without uninstalling.
6. Original app UID and app-private sentinel remain unchanged.
7. Checking again on the installed candidate shows no newer compatible beta.

The test requires emulator availability, system trust and host mapping setup, network fixture operation and the exact baseline artifact to remain accessible. Screenshots/logs are CI evidence, not a claim of success until the actual job completes. App data sentinel is a minimal data-preservation test, not verification of every real library, database or setting. Actual ARM64 phone installation, current Android version-specific behavior, and live feed testing still need approval/device confirmation. Do not publish an unreviewed release or put private credentials in the app to make the test pass.
