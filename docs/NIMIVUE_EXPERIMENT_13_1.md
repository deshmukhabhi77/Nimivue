# Experiment 13.1 — Discovery stability

Baseline: exact successful Beta #15 commit `1341c18fddd814b80db9df806ab513c64471e57a`.

This isolated change classifies a failed Trending request as partial when other shelves load.
Previously a null Trending result could reset the freshness timestamp and save an incomplete
snapshot as if the request had succeeded. Existing fallback data is retained, but the existing
partial-failure path now prevents the timestamp reset and cache write. A successful empty
Trending page (including unsupported Trending) remains a success. No dependency, native library,
application ID, UI, signing, production workflow or main branch changes are included.

Six regression cases cover failed Trending, empty Trending, unsupported Latest, failed Latest,
Trending-only catalogue and complete failure. The existing beta workflow runs formatting and
release unit tests before building this branch; it requires the six new tests to execute.
Beta version code must exceed Beta #15 (1015). The existing beta signing rules remain intact;
Beta #15 was temporarily signed, so a new beta may require a fresh installation unless the
original signer is available. Back up data before uninstalling any previous beta.

This is a maintainer-only test build, not production approval. Existing security and licensing
findings remain open. Verify CI and install/test the APK before Experiment 13.2.
