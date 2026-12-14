# Experiment 12.2: isolated TorrServer integration

Branch: `experiment-12.2-torrserver-hybrid`.
Parent: `fb1febff4206060b0c4a5e461ce4e78bd6fc91d2`.
The draft validation PR targets the frozen SQLite experiment,
`experiment-12-hybrid-recovery` at
`2a0645f1caf46a7e5419f2bb83b3a8600572d6a4`,
so the existing read-only Gradle cache remains available.

## Verified starting point

[Run 49222252809](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49222252809)
built the control APK, SQLite-only APK and SQLite-plus-QuickJS APK successfully.
Both replacement integration checks, application regression commands and the
resolved Maven advisory/pin checks passed. The complete native inventory had
18 of 23 libraries meeting 16 KiB ELF alignment.

The final workflow remained blocked by:

- Original beta binaries for archive, the two FFmpegKit wrappers, image-decoder,
  and TorrServer lacking the required ELF alignment.
- The unchanged QuickJS legacy-bytecode production-readiness gate.

The separate PR workflow stopped at GitHub Dependency Review because that
repository API was unavailable. This was a repository-service failure before
dependency inspection, not a newly discovered package vulnerability.

The new experiment continues from those observed results. It preserves the
working beta, SQLite baseline and successful two-library branch.

## Third native replacement

The existing pinned TorrServer builder was not invoked by Experiment 12.1.
This experiment uses that builder to replace only the ARM64 TorrServer member
of the original Maven AAR, after the actual two-library APK has been verified.

The source remains commit
`0b03be8e9cbd6330a5f75397d8856efc1bd35376` from
`https://gitlab.com/Secozzi/torrserver.git`, with Go 1.26.12.
The reviewed module updates, Android networking compatibility patch, source
provenance checks, module verification, package-closure audit, host vet/tests
and embedded-Go advisory scan are preserved.

The NDK r27c native linker receives both
`max-page-size=16384` and `common-page-size=16384`.
No Go address-rounding workaround or binary-header rewrite is applied.
Every actual ELF LOAD segment is checked before a local AAR can be staged.

The isolated helper requires:

1. The exact original AAR, POM and beta native digests.
2. The actual verified SQLite-plus-QuickJS APK and its exact 23-library inventory.
3. All original dynamic exports and the six exact lowercase C bridge entrypoints.
   Android Clang checks all six function types plus the callback typedef against
   the generated header. Changed return/callback prototypes must be rejected.
4. An unchanged SONAME, no new native dependencies, an ARM64 shared ELF, and
   valid 16 KiB LOAD alignment.
5. Fresh Go metadata read from the exact candidate matching the builder's
   recorded metadata, followed by the mandatory embedded-component scan.
6. Byte-identical Java wrapper, POM and every other AAR member, with all source,
   graph, ANET and native evidence files bound by a digest receipt.
7. Exactly one external-artifact change and one native-library change relative
   to the two-library APK; every other uncompressed APK payload, including
   SQLite, QuickJS, DEX, manifest, resources and assets, retained byte-for-byte.
8. Application tests and fresh Maven security/pin checks with all three mirrors.

The local TorrServer Maven repository is exclusive to
`io.github.secozzi:torrserver`. It requires explicit ARM64 experiment mode,
both earlier mirror properties and absence of the broader native-probe property.

## PR dependency-review repair

The existing Build app check now uses an explicit mandatory alternative only
for the two named same-repository hybrid heads against the frozen experiment
base. Every other PR retains GitHub's original dependency-review action.

The scoped review verifies four helper Git-blob identities, resolves the
control graph, requires its complete 237-artifact SHA-256 manifest, and runs
both the OSV query and the fail-on-findings/coverage/pin verifier. It does not
ignore an unavailable scan or treat report generation as approval.
The dedicated hybrid workflow separately audits the actually replaced Maven
artifacts and the native Go component graph.

This change does not enable repository settings, weaken a branch protection,
merge a PR or claim that the GitHub Dependency Review service was enabled.

## Validation and release boundary

The new helper has rejection checks for lost prior replacements, unexpected
native changes, lost public or consumed exports, invalid package identity,
and missing/stale/non-clean Go scan receipts. CI runs these before native work.
The native stage adds compiler-checked C interface assertions and negative
signature controls.

The final full-APK alignment and QuickJS legacy-bytecode gates remain mandatory.
If the third replacement succeeds, the expected alignment count is 19 of 23,
with archive, both FFmpegKit wrappers and image-decoder still unresolved.
This is an expectation to verify in the new run, not a reported test result.

Only review evidence and test reports are uploaded. APKs/AARs, signing material,
production release publication and merging are outside this experiment.
Application source, version identity and permanent signing are preserved.
Android device, playback/network and external-extension testing remain pending.


## Observed first run and bridge-check correction

[Run 49256422551](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49256422551)
completed all earlier APK builds, the two-library comparison, application tests,
Maven checks, the new TorrServer source rebuild, host Go vet/tests and the
57-component embedded Go scan. The PR's replacement dependency review also
[passed](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49256422426).

The TorrServer staging check then correctly stopped because its inherited
uppercase-name heuristic found no public bridge functions. The actual C bridge
uses freeStr, tsStart, tsWait, tsStop, tsAddTrackers and tsInitLogCallback.

[Diagnostic run 49264867344](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49264867344)
read the exact completed artifact after checking its SHA-256 and original beta
library digest. It established that the original and candidate have the same
69 dynamic exports, identical native dependencies/SONAME, and four passing
16 KiB LOAD segments. The generated header provided the six exact function
prototypes. The unchanged liblibrary.so is the actual native wrapper and has
a direct DT_NEEDED dependency on libtorrserver.so.

The correction replaces the unsupported naming heuristic with those six actual
entrypoints and requires every original export. Seven Android C11 static type
assertions check the callback and functions; altered return/callback types
must fail compilation. No empty-set waiver is accepted.

The retained evidence under docs/evidence/experiment-12.2/ comes from this
hash-verified diagnostic. The corrected full APK integration still requires its
next actual run; the first run did not reach third-APK packaging.
