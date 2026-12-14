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
