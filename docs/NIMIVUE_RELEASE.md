# Nimivue release runbook

## Identity

- Product: Nimivue (AMOLED-first).
- Publisher: Dhiyugata Systems — under Swaraj Enterprises.
- Developer/Maintainer: Abhishek Deshmukh.
- Beta package: com.dhiyugata.nimivue.beta.
- Intended production package: com.dhiyugata.nimivue.
- First production version: 1.0.0, version code 133 (increase for every later production release).
- Source branch: experiment-ui; original main retained.
- First public distribution channel: GitHub Releases. Other stores are deferred.

## Step 1 — test the beta

From the successful Nimivue - Optimized Beta Actions run, download nimivue-arm64-beta and extract the APK. GitHub login may be required. Make and verify a backup in your existing Lab app. Nimivue Beta is a new installation; restore your backup and choose storage folders, enable trusted extensions, and sign in to third-party accounts as needed. Check local and remote playback, reader, downloads, all discovery features, offline cache, startup, scrolling, categories and backups. Test a second device and Android versions if possible. Check co-installed tracker redirects and links. Keep Aniyomi/Lab until the migration is verified.

Beta APKs are optimized but can use disposable signing keys. Do not distribute them as production.

## Step 2 — release clearance

Complete docs/THIRD_PARTY_REVIEW.md, verify brand/trademark availability, provide a private support/privacy contact, finalize PRIVACY.md, and complete CI and device tests. Confirm authorized source/content distribution and any store permission restrictions. The existing GitHub repository is intentionally not renamed yet because build links and older downloads depend on its path.

## Step 3 — permanent production signing (owner-only)

Use a private Java 17 terminal, such as a Codespace you control. Do NOT paste the private key, passwords or Base64 contents into chat, commit them, or publish them. Use a new, unique, strong password for the production keystore. Keep encrypted backups in separate safe locations. Do not reuse a debug key, the beta key, or the original Aniyomi key.

```bash
umask 077
mkdir -p "$HOME/.nimivue-signing"
key="$HOME/.nimivue-signing/nimivue-release.p12"
keytool -genkeypair -storetype PKCS12 -keystore "$key" \
  -alias nimivue -keyalg RSA -keysize 4096 -validity 10000 \
  -dname "CN=Dhiyugata Systems,O=Swaraj Enterprises,C=IN"
keytool -list -v -keystore "$key" -alias nimivue
```

The keytool prompt asks for the password; never record it in command history. For PKCS12 use the same key/store password if the implementation requires it. Save the displayed SHA-256 certificate fingerprint (public, not secret).

In repository Settings > Environments create nimivue-production. Restrict deployment to nimivue-v* tags and add review protection if supported. Add these environment secrets privately:

- NIMIVUE_RELEASE_KEYSTORE_B64 (Base64 of the keystore, not the public certificate)
- NIMIVUE_STORE_PASSWORD
- NIMIVUE_KEY_PASSWORD
- NIMIVUE_KEY_ALIAS (nimivue)

For example, authenticated GitHub CLI with access to manage environment secrets can set the keystore without echoing it:

```bash
base64 -w0 "$key" | gh secret set NIMIVUE_RELEASE_KEYSTORE_B64 \
  --env nimivue-production --repo deshmukhabhi77/aniyomi-lab
```

Set NIMIVUE_RELEASE_CERT_SHA256 to the fingerprint in environment variables, and NIMIVUE_VERSION_CODE to 133 in repository variables. Set NIMIVUE_APPROVED_COMMIT to the full 40-character SHA of the reviewed app commit. Configure NIMIVUE_RELEASE_APPROVED = true in repository variables **only after Step 2 is complete**. The tag must point to that exact reviewed commit. The production workflow will fail if signing credentials are missing or the certificate does not match. GitHub connector cannot provision these secrets on your behalf.

Optional stable beta signing uses a different standard debug keystore with alias androiddebugkey, passwords android, repository secret NIMIVUE_BETA_KEYSTORE_B64 and repository variable NIMIVUE_BETA_CERT_SHA256. The production key is never used for beta APKs.

## Step 4 — build and approve production

Only after the checklist passes, create a tag nimivue-v1.0.0 on the reviewed experimental-branch commit. This triggers Nimivue - Production Candidate without altering main. It runs formatting/tests, builds optimized unsigned APKs, signs them with the production key, validates package and certificate, and uploads a candidate bundle. There is no automatic public release.

Verify hashes, certificate and APK install/update on your device. Include required third-party notices, exact corresponding source and build materials; the app-source archive by itself does not resolve native dependencies. Create a GitHub release manually using the verified tag and approved distribution materials, including the appropriately signed APKs, SIGNING.txt, SHA256SUMS.txt, all required licenses and corresponding source/build materials. Mark that approved stable release as latest (not prerelease); the app's on-demand GitHub release checker reads the latest stable release. The production candidate contains NATIVE-LIBRARIES.tsv and DEPENDENCIES.txt for the audit. See docs/NIMIVUE_EXPERIMENT_07.md. For later versions increment version code and use the same production key. Beta and production packages are separate installations.

Google Play requires separate review (content rights, Data Safety, permissions, Android App Bundle and Play App Signing). Do not assume a GitHub APK is Play-ready.

## Current outstanding decisions

The name, package ID and publisher/maintainer identity were selected for the implementation; verify legal rights and corporate authorization. The final privacy contact, native-license evidence, production signing credentials and device acceptance remain owner responsibilities. A passing build does not alone make the app production-ready.
