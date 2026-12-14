# Experiment 13.2.1 — Clean runner and bounded dependency retries

Build #18 failed resolving the pinned Gson 2.10.1 dependency of Foojay 0.9.0,
because Maven Central returned HTTP 429. No Kotlin compilation or regression
result was available from that run.

Use a fresh GitHub-hosted runner and explicitly clean only its checked-out
workspace before restoring Gradle's read-only cache. Disable Gradle task output
caching for the experiment; preserve dependency downloads and all historical APKs,
artifacts and repository secrets. Remote caches are not deleted. Retry recognized
network failures at most twice, with a 60/120-second delay; never suppress a
compilation or test failure. If Gson resolution fails, select a scoped Central
endpoint (Google's Central mirror or repo1); preserve the original coordinates,
other repositories, and the normal local build configuration.

No changes to startup behavior, feature code, dependency versions, native
libraries, beta/production signing, or release gates. Both six-test suites
remain mandatory before APK generation. The exact working Beta #17 remains
available on experiment-13.1-stability. This is a maintainer beta, not a release.
