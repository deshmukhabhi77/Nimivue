# Nimivue 1.0.20 (2021) — validated stability checkpoint

Date: 2027-01-01 (IST). Phase 1, post-ANR-fix development roadmap.

## Release and source
- Official public beta: [nimivue-beta-2021](https://github.com/deshmukhabhi77/Nimivue/releases/tag/nimivue-beta-2021); release ID 506286829. The tag points to distribution metadata commit `99eac280611896d23b0a22f544c3c434e6f30b29`.
- Build source: [exact public recipe commit](https://github.com/deshmukhabhi77/Nimivue-Build/tree/0ec488ca8da014e64b3e128abaaa2a4bf63a92e1), independently pinned at branch `baseline/nimivue-1.0.20-2021`. Build run [53111007828](https://github.com/deshmukhabhi77/Nimivue-Build/actions/runs/53111007828) succeeded.
- Application and full corresponding source, native/dependency material, original licenses and exact formatting patch: the release's corresponding-source ZIP (see FINAL-REBUILD.md).
- Original release manifest and SHA256SUMS are historical publication evidence; they are not rewritten after device testing.
- Existing app identity `com.dhiyugata.nimivue.beta`, permanent signing certificate SHA-256 `9920ebb17fcad8b086b7f1d482c67d8878de7db69aacc4adfa37f2b76b45b33c`. Signing verification succeeded in the original private signing run, and the exact signed bytes remain unchanged.

## Validation
- 81/81 Android unit tests passed in CI (including 12 player stability tests); host regression exercised the 6.1-second simulated network stall, 10,000 recovery cycles, 4,000 concurrent submissions and 50 lifecycle cycles. Both ABI APKs and 46 native entries passed build checks.
- Maintainer device report on Jan 1, 2027: following the build 2021 OTA, the reported buffering/UI freeze and ANR problem is fixed; Google Play Protect allowed installation. This is a user-confirmed report, not independent instrumentation or a certification.
- Not specifically established by the device report: extended playback/thermal/battery stress, screen-lock reboot regression on this build, data preservation audit, physical x86_64 and 16 KiB runtime, broader device coverage. Continue tracking these as pending.
- Local SHA-256 and ZIP integrity verification rechecked against the live GitHub metadata for every asset.

| Release asset | Bytes | SHA-256 |
| --- | ---: | --- |
| Nimivue-1.0.20-2021-Corresponding-Source.zip | 316333999 | `ee8bee424ecd548fdf1df9ad703508098350214b592792ce53359a9b70cafb01` |
| nimivue-arm64-v8a-beta.apk | 97221043 | `4f3fe139842ae4490e2be7e70e898c99028f34c1bc3ac93bfd4b9b3a384cb3e4` |
| nimivue-x86_64-beta.apk | 107964782 | `5059be4df9bce72631eb0db9e8723fb052374c9b710a75de10478601d793a27d` |
| RELEASE-MANIFEST.json | 1860 | `9e57b88fde7ecddcc4fb3b1b6cdbd999c7d423146fdce6e4696fc865c841a580` |
| SHA256SUMS.txt | 294 | `eb4e3e689e92eff37049b319a85078b53c7f5e0ed4e4fca6b71a6c9b01a40c5f` |

## Baseline rules and recovery
1. Freeze the published tag, assets, source archive, package identity, signature, and existing beta OTA contract. Do not overwrite the release or force-push a checkpoint. Keep the current OTA as a GitHub prerelease with the established tag and filenames.
2. Begin new work from the pinned public recipe in a new review branch. Keep native player regression tests and updater/installer security tests in CI; require before/after evidence for actual behavior changes.
3. Do not make unrelated changes to the verified player or native dependencies. Any future APK must use a fresh higher version code and the same authorized signature, be tested in a nonpublic review channel, and undergo explicit publication review.
4. If a later change regresses, reconstruct from this exact baseline plus a minimal reviewed fix. For an already installed higher version, prefer a newly signed build with a higher version code; do not advise uninstalling or bypassing Android security. A withdrawn OTA must not be silently republished.
5. Keep signing material private, Play Protect enabled, and retain user-confirmed Android installation. No branch protection, secrets, workflow changes, or stable-channel rollout were made in this checkpoint.

This is a stability checkpoint, not a promotion to a new Stable OTA channel; existing users continue using the compatible public beta channel.
