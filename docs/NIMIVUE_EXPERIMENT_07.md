# Nimivue Experiment 07 — GitHub-first production readiness

## First release channel

GitHub Releases is the first planned production distribution channel. Google Play and other channels are deferred. The app source remains on experiment-ui; the original main branch is not modified. The beta is a separate package (com.dhiyugata.nimivue.beta). No automatic stable publication is enabled.

## User-facing changes

- Extension setup guide on the project website, linked from Settings > Browse and About. The guide explains trusted anime/manga repositories, installation, trust review, source selection and troubleshooting without supplying unverified repositories.
- About > Check Nimivue releases: explicit, bounded GitHub HTTPS query, no background polling or APK installation. The checker recognizes only stable nimivue-vMAJOR.MINOR.PATCH tags with an expected ARM64 or universal APK and SHA256SUMS.txt and SIGNING.txt. It compares numeric versions, ignores old Lab releases and constructs URLs from the fixed repository. The owner must mark the approved stable release as latest. Listing checks alone are not APK authenticity verification.
- Production and beta are separate apps. Verify APK hashes and certificate fingerprints before manual installation; Android enforces compatible signing for subsequent updates.
- Extension metadata: require HTTPS for anime index URLs and newly added manga repositories, reject embedded credentials and fragments, prevent HTTPS-to-HTTP redirects on the metadata clients, and limit anime index indirection to five visited URLs. Existing HTTP-only repositories may need replacement with trusted HTTPS endpoints. These are targeted mitigations, not a sandbox or complete extension security audit.
- Backup: validate off the UI thread; block restore until validation completes; limit decompressed backup data to 64 MiB to reduce malformed-backup memory pressure. Very large backups above this limit are rejected; backup format is unchanged. Extension-store restoration is opt-in rather than on by default; app-state preferences (including extension trust) are not imported.
- Crash handling: cap serialized crash details, tolerate missing extras and preserve the default Android crash handler even if crash reporting fails.
- Existing optimized build, playback, reader, library and discovery design retained.

## Test checklist

Verify CI, version comparator tests, beta installation, About > Check Nimivue releases when no stable release exists, offline or rate-limited GitHub errors, extension guide navigation, trusted HTTPS store setup, malformed URLs and redirect loops, legacy and current backup restore, oversized backup rejection, opt-in store migration, trusted extension review, player, reader, discovery, and scrolling. Measure performance on representative devices; no new benchmark result is claimed.

## Release gates

1. Complete device acceptance including library restore and extension compatibility.
2. Resolve the native dependency audit and corresponding-source obligations in THIRD_PARTY_REVIEW.md.
3. Owner creates a private production key and configures GitHub secrets and pinned certificate fingerprint according to NIMIVUE_RELEASE.md. Never use a debug or beta key for production.
4. Verify trademark rights, publisher authority and privacy/support contact.
5. Build the signed production candidate, verify all artifacts, and manually publish the approved tag as the latest stable GitHub release, with APKs, SIGNING.txt, SHA256SUMS.txt, required licenses and corresponding source materials.

Permanent signing activation and complete licensing clearance are still blocked on owner setup and evidence. Do not treat a successful beta or these mitigations as public release authorization.
