# Permanent Nimivue signing — lightweight Windows guide

Owner-only setup. You do not need Android Studio or a local Android build. GitHub Actions will build and sign the production candidate. Use a trusted Java 17 JDK (portable ZIP is sufficient) and the official GitHub CLI if you prefer a terminal. A private owner-controlled terminal is an alternative.

## 1. Protect your signing identity

If you have already created and securely retained the intended Nimivue production keystore, reuse that key; do not generate a replacement. Otherwise generate a new PKCS12 key with a strong unique password. Keep encrypted backups of the keystore in at least two secure places, separate from the repository. The public certificate may be shared; the private key and password must never be pasted into chat, an issue, a commit, public workflow output, or an artifact. Do not use the temporary Experiment 08 key.

In PowerShell, with keytool available on PATH:

```powershell
$dir = Join-Path $HOME '.nimivue-signing'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$key = Join-Path $dir 'nimivue-release.p12'
if (Test-Path $key) { throw 'Keystore already exists; do not overwrite it.' }
keytool -genkeypair -storetype PKCS12 -keystore "$key" -alias nimivue -keyalg RSA -keysize 4096 -validity 10958 -dname "CN=Dhiyugata Systems,O=Swaraj Enterprises,C=IN"
if ($LASTEXITCODE -ne 0) { throw 'Key generation failed' }
keytool -list -v -keystore "$key" -alias nimivue
```

Enter passwords only at the secure keytool prompt. Use the same key/store password for this PKCS12 configuration. Record the displayed SHA-256 certificate fingerprint (remove colons and use lowercase for the variable). Verify the key and keep a secure backup before proceeding. Android updates depend on the signing certificate; do not generate a replacement key on each build.

## 2. Configure GitHub secrets

Open https://github.com/deshmukhabhi77/Nimivue/settings/environments and create the environment nimivue-production. Restrict deployment to reviewed nimivue-v* tags and require manual approval if your repository settings allow it.

Authenticate GitHub CLI privately (gh auth login) with the account that manages this repository. The following stores the encrypted keystore bytes without printing them:

```powershell
$repo = 'deshmukhabhi77/Nimivue'
[Convert]::ToBase64String([IO.File]::ReadAllBytes($key)) | gh secret set NIMIVUE_RELEASE_KEYSTORE_B64 --env nimivue-production --repo $repo
gh secret set NIMIVUE_STORE_PASSWORD --env nimivue-production --repo $repo
gh secret set NIMIVUE_KEY_PASSWORD --env nimivue-production --repo $repo
gh secret set NIMIVUE_KEY_ALIAS --env nimivue-production --repo $repo --body nimivue
```

The password commands prompt for values interactively; do not include passwords in a command argument or save them in scripts. In GitHub environment variables set NIMIVUE_RELEASE_CERT_SHA256 to the certificate fingerprint from Step 1.

For the planned first release set repository variables NIMIVUE_CANDIDATE_VERSION=1.0.0, NIMIVUE_VERSION_CODE=133 (these are also preflight defaults). **Leave NIMIVUE_RELEASE_APPROVED unset or false** while native licensing, privacy contact and candidate review are pending. Never store signing secrets in repository variables.

## 3. Review, then sign

Read [the release runbook](NIMIVUE_RELEASE.md). After the preflight reports, exact corresponding source/licenses, device tests and publisher/privacy checks have been reviewed, set the approved commit and evidence hashes. Create the exact reviewed nimivue-v1.0.0 tag only after approval. The workflow uploads a signed candidate, not an automatic public release.

If you need help checking configuration, share only the names of configured secrets (not their values) and the public certificate fingerprint. Signing key creation and upload remain owner-controlled.

References: [Android signing](https://developer.android.com/studio/publish/app-signing), [apksigner](https://developer.android.com/tools/apksigner), [GitHub CLI](https://cli.github.com/).
