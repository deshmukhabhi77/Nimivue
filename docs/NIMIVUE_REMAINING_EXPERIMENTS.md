# Nimivue remaining experiments — isolated review, not release approval

Device-tested fallback: Beta #19, e78d55d1c7db2eceb8d95a08324df51eee118984.
Beta #20 is CI-verified on the separate launch-recovery branch, but device confirmation is pending. Do not discard either beta or combine their changes without reviewing the diff.

## Changes prepared independently

- 13.2.3: dedicated permanent beta signing workflow. Run 49469869314 stopped at the owner-signing configuration gate. Configure the new dedicated beta key and password plus pinned certificate; do not reuse the production key.
- 13.3: cover-cache write policy; 3 additional tests.
- 13.4: Discovery temporary collection reduction; 2 additional tests.
- 13.5: isolate extension update failures; 3 additional tests.
- 13.6: independent release lookup and version-policy checks; 5 additional tests. Manual release page only; not automatic downloading/installing.
- 13.7: evidence collection and security/third-party review started. Existing native-recovery run 49251503688 failed strict original dynamic export / ELF alignment and advisory checks. Those findings are not cleared by ordinary application changes. Audit actual resolved AAR/native hashes; remediate one dependency at a time with exact provenance, matching corresponding source, source-advisory review, ABI/JNI and alignment validation, and device tests. Never waive original checks or substitute unverifiable libraries.
- 13.8: aggregate review-only CI, formatting, actual app regression reports, and mandatory suite counts. This is a temporary combined review branch, not a replacement for independently device-tested experiments. Retain all separate branches; integrate and test individually after validation.
- 14.0: unsigned production preflight evidence only. A production release candidate remains BLOCKED until native/security/licensing/privacy review, a verified permanent signing identity, and device validation including updates, playback, extensions, backup and restore. The existing production workflow and its exact-source authorization remain unchanged.

The review workflow has no signing secrets and no release/publish step. Upload reports only, never APKs. No public release or main-branch change is authorized. Compilation and unit tests do not measure performance on a phone or establish security clearance. Review the actual resulting CI run before accepting any change.
