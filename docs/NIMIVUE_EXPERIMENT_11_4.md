# Experiment 11.4 — production validation and owner-only testing

Base: 283e8a7aa33a5af9774f356d709dd8dde9d43896 (Build #8). Independently verified downloaded evidence SHA-256: integration 17a97c28ce7d6973564ba6c547b836942a5d6e2ab3f6595cf1a56b443fe28311; regression 2abca93b72a426296e3ad7776974d3601ad01bdd4075ff3e7b78f63cb3ad2217. 89 tests, no failures/errors/skips, 11/11 replacement ABI checks and 54 MPV exports. 23 ARM64 libraries. No APK was retained. APK ZIP alignment is not ELF alignment.

## Technical validation
Rebuild the same reviewed ARM64 candidate (1.0.0 / code 133, com.dhiyugata.nimivue). Repeat existing checks; test the ELF parser with valid, 4 KB, incongruent, malformed and truncated fixtures. Check all PT_LOAD segments for 16 KB alignment and congruence; fail closed and retain evidence. Verify ZIP alignment separately. Trace failures to owning AARs and rebuild from reviewed source; never modify ELF headers to fake alignment. Other ABIs remain unverified. Keep production signing configuration and main unchanged.

## Security and licensing
- MPV base CVE-2026-123095 and OSV-2026-728: reviewed source backports present, rebuilt, 54 public exports matched; patch effectiveness and runtime review open.
- libxml2 OSV-2021-777 and OSV-2024-1209: XPointer range/location support disabled; second upstream fix changes fuzz/api.c. Confirm applicability and maintained upgrade path before release.
- Go: 16 affected graph-only modules in Build #8 absent from both observed Android and host build/test closures; no embedded matches. Retain individual findings; do not waive.
- FFmpeg is GPL-enabled version3; TorrServer GPL-3.0 upstream. MIT/LGPL wrapper notices alone do not establish combined-work compliance. Retain SAF LGPL-3.0-or-later notices. Obtain corresponding source, build scripts, patches, relinking materials where applicable, exact retained JNI/static-dependency sources and licenses; review combined-work compatibility with inherited Apache-2.0 code with qualified advice.
- Record all 23 native binary hashes and owning artifacts, source revision lists and source patches. Complete native security coverage, privacy/permissions and publisher/content rights checks before distribution. No public release or redistribution to other testers while clearance remains open.

## Private candidate and signing
The GitHub repository is public. Plaintext workflow artifacts are not private. Keep the tag-restricted production environment unchanged; do not create a stable tag, set production approval, or copy signing secrets into the experiment. Use a separate owner age X25519 encryption identity to encrypt the unsigned APK on CI and sign only on the owner's trusted machine with the existing PKCS12 key. If a gate fails or the public recipient is missing, no candidate is uploaded. Only encrypted ciphertext is uploaded; it may be publicly downloadable but cannot be decrypted without the private identity.

On Windows install age from its official release, Java 17 and Android SDK build-tools 35.0.1 (no Android Studio needed). Generate an encryption identity once; if one exists reuse it. In a trusted PowerShell:
    
    $dir = Join-Path $HOME '.nimivue-signing'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $identity = Join-Path $dir 'nimivue-test-age.txt'
    if (-not (Test-Path $identity)) { age-keygen -o $identity }
    $recipient = age-keygen -y $identity
    gh variable set NIMIVUE_TEST_AGE_RECIPIENT --repo deshmukhabhi77/Nimivue --body $recipient

Only the public recipient is stored in GitHub. Never print, paste, commit or upload the private identity. Rerun reviewed experiment after configuration and check the commit and encrypted digest from the same run. Extract the .age file from the artifact ZIP and decrypt locally:
    
    age --decrypt -i $identity -o nimivue-unsigned.apk nimivue-1.0.0-arm64-unsigned.apk.age

Compare the decrypted APK SHA-256 to INTEGRATED-APK-NATIVE-HASHES.json. Obtain the expected permanent certificate fingerprint independently from your existing trusted certificate or keytool. Run scripts/nimivue_sign_private_windows.ps1 with -UnsignedApk, -ExpectedApkSha256, -ExpectedCertSha256 and -BuildTools (SDK build-tools 35.0.1 folder). It uses the existing keystore, prompts for passwords, checks signature, package, version, ABI, native hashes and ZIP alignment before returning a signed owner-only APK. No debug fallback. Keep all decrypted and signed files private. No automatic install.

## Device acceptance
Back up and verify existing beta data first. Beta com.dhiyugata.nimivue.beta and production com.dhiyugata.nimivue are distinct packages; this is a separate install, not a beta update. For production-to-production upgrade use the same certificate and a strictly greater versionCode for later builds; never uninstall or erase data to force an upgrade. Test on actual 4 KB and 16 KB Android devices (adb shell getconf PAGE_SIZE), cold start, background/restore, navigation, discovery/cache, extensions, authorized local/remote playback, subtitles, downloads, SAF read/write/seek and denied access, torrent/UPnP and IPv6 scoped addresses, backup/restore, and account redirects. Record model, OS, ABI, page size, APK digest and results. No stable release until all blockers are cleared.
