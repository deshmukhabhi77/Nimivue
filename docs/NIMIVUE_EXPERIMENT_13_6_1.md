# Experiment 13.6.1 - Verified in-app beta updater

Baseline: device-tested, permanently signed Beta #21 (`e432905ee43580b9b16efcb163e54863ffc29c90`).

## User flow

More > Settings > About > Check for updates. The beta channel checks on screen
entry and when Check again is selected. A network-constrained periodic worker
checks in the background approximately every 12 hours (Android decides timing).
It is scheduled on the first launch. If notification permission and channel
settings allow, a newer version displays a Download update notification.
The same download worker can be started directly from the update screen.
Download progress and cancel are available. A verified APK triggers an Install
update notification and the update screen offers Install update. Android
requires normal permission/installation confirmation; no silent install.

## Feed and security contract

- Only the official public GitHub release API for deshmukhabhi77/Nimivue.
- Only non-draft prereleases tagged nimivue-beta-<decimal versionCode> from
  versionCode 1022 upward, strictly newer than the installed package.
- Only compatible ABI or universal APK assets named nimivue-<abi>-beta.apk,
  uploaded state, bounded size and GitHub asset SHA-256 digest. No ZIPs,
  Actions artifacts, arbitrary feed URLs, private credentials or production APKs.
- Download the fixed GitHub release asset URL; HTTPS redirects restricted to
  github.com, release-assets.githubusercontent.com and objects.githubusercontent.com.
- Stream into app-private cache, check length and SHA-256, inspect exact package,
  version code, non-debuggable flag and single signer. Installed app and candidate
  must both use the pinned permanent beta certificate. Android independently
  enforces package update/signature compatibility at installation.
- User controls the download and installer. No public publishing from CI.
  Existing stable release checker and production signing workflow remain unchanged.

## Validation and release gates

Six new JVM policy tests plus prior discovery and startup tests are mandatory.
No claim of device/network/notification installation until the signed beta is
tested on a phone. The new updater must initially be installed manually over
Beta #21 (same certificate and a higher versionCode). GitHub Actions artifacts
are authenticated ZIPs, not a public update feed. No eligible later release
asset is created by this experiment. The feed cannot deliver an actual update
until an eligible later APK and digest are published after authorization and
completed security, native provenance and licensing review.
Do not expose tokens in the app or publish an unapproved build to test the feature.
