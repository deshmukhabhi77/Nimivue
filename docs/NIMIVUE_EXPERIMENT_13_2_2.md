# Experiment 13.2.2 — Search launch and dependency retry correctness

Baseline: verified Beta #19, commit `e78d55d1c7db2eceb8d95a08324df51eee118984`,
[successful run 49262234917](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49262234917).
Branch: `experiment-13.2.2-launch-recovery`.

## Search intent correction

MainActivity previously passed every nonblank search-type extra to enum valueOf.
An unsupported value could throw during initial launch or subsequent intent handling.
The pure parser now accepts the exact ANIME and MANGA names and uses ANIME for
unknown inputs, matching the existing missing/blank default. The existing forwarding
activities already provide the exact supported names. Search queries, navigation
stacks, extension search actions, backups, shortcuts and splash behavior are retained.

Four JVM regression tests cover supported routes, missing/blank defaults, unknown
values and case/whitespace variants. No broad exception handler is introduced.

## Dependency retry correction

Beta #18 failed on the original Gson 2.10.1 POM with HTTP 429. Beta #19 built
successfully without using a retry or mirror fallback. The previous whole-log
network-word match could also retry a real test or compiler failure if its output
contained a timeout phrase, and could switch Gson endpoints because of an unrelated
Gson mention.

The wrapper now classifies Gradle's reported failure causes. Every failure must
be a recognized transient dependency fetch; unknown, mixed, test, compiler,
formatting, script and permanent HTTP failures stop with the original Gradle
status. A logging or classifier failure also stops. Gson mirror rotation is tied
to the actual failing fetch URL, rather than unrelated log output.

The existing three-attempt limit, 60/120-second delays, Gradle options, dependency
coordinates, configured endpoints and downloaded dependency cache remain intact.
Eighteen focused Python test methods exercise actual-shaped resolution failures
and mocked Bash wrapper invocations, including status propagation and bounded
retry behavior. Mocked delays do not wait or perform network requests.

## Required validation

The branch workflow checks ancestry and an exact allowlist of changed files, runs
the retry fixtures before Android setup, and then runs Spotless plus the real app
JVM tests with task-output caching disabled. It requires the six Discovery tests,
six splash tests and four search-type tests with zero failures/errors/skips; it
also prints aggregate app test totals and retains XML reports.

The existing optimized-beta workflow then builds and verifies all five APK variants,
including ARM64. It preserves the configured beta signing behavior and certificate
checks. If no persistent beta key is configured, the existing temporary-key mode
remains a disposable test build and does not guarantee an update over an older beta.

No dependency/native-library/signing configuration, production workflow, main branch
or prior beta branch is changed. These targeted repairs do not constitute native
security clearance or Android device/runtime validation. CI results must be assessed
from the exact resulting commit and Actions run before claiming a completed build.

## Verified Beta #20 result

Source commit: `40269b0eb6eba8ab022d4435ff79bdae60f9e5aa`.
[Actions run 49343710390](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49343710390)
and job `151845668921` completed successfully.

- Baseline ancestry and the exact repair-file allowlist passed.
- All 18 retry-classification/Bash behavior test methods executed and passed.
- Spotless and all 29 application JVM tests across six suites passed, with zero
  failures, errors or skipped tests. The required 6 + 6 + 4 targeted cases passed.
  The app test task executed in the fresh workspace with task-output caching disabled.
- The optimized universal, ARM64, ARMv7, x86 and x86_64 beta APKs built successfully.
- Package identity, non-debuggable status, APK signatures, consistent certificates
  across architectures and checksum generation passed.
- The existing beta keystore was not configured, so this run used temporary beta
  signing. Production signing configuration and release approval were not changed.
- Main, Beta #17/13.1 and Beta #19/13.2 branch heads remained unchanged.

### Downloadable evidence

- [ARM64 beta bundle](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49343710390/artifacts/16785713593)
  (artifact 16785713593, 42,812,721-byte ZIP; archive SHA-256
  `eb4a6007df16daa631c9fb757c76eab83056d846ffbce688331dbfc940b5d32b`).
- [All architectures](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49343710390/artifacts/16787782500)
  (artifact 16787782500; archive SHA-256
  `43fccd2bcd8346f0a6bb536797eb7a161ca335af899a44f862263b061a7d07f7`).
- [JUnit reports](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49343710390/artifacts/16788192892)
  (artifact 16788192892; archive SHA-256
  `badd636701ba5f2d7130a7958daa3df6d96543b11c98936f57a50fd2eb657dde`).

The archive digests above identify the uploaded ZIPs. Per-APK digests and the
actual signing certificate are supplied inside the bundles in SHA256SUMS.txt
and SIGNING.txt. Artifact retention ends 28 December 2026.

No production release or merge was performed. Device behavior, playback and
update installation over an older temporary-key beta remain unverified.
This results-only documentation update does not change the validated application
source or trigger a redundant APK rebuild.
