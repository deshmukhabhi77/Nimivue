# Experiment 13.2.3 — Permanent beta signing (owner setup required)

Baseline: device-tested Beta #19 (`e78d55d1c7db2eceb8d95a08324df51eee118984`). The existing 13.2.2 launch-recovery branch and production key remain untouched.

This branch fails closed before Android setup unless a dedicated beta key, password and public SHA-256 certificate are configured. Compile without owner secrets; sign only in the isolated final step, pin the fingerprint, verify package/version and single signer for all five APKs, remove the temporary key. No public release or production signing changes.

## One-time owner setup (Windows PowerShell, JDK 17 and GitHub CLI)

Do not reuse or overwrite the production key. Keep two encrypted backups of this separate key. Run in your private terminal, never paste the keystore/password in chat.

```powershell
$dir = Join-Path $HOME '.nimivue-signing'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$key = Join-Path $dir 'nimivue-beta.p12'
if (Test-Path $key) { throw 'Beta key exists. Keep and reuse it; do not overwrite.' }
keytool -genkeypair -storetype PKCS12 -keystore "$key" -alias nimivue-beta -keyalg RSA -keysize 4096 -validity 10958 -dname "CN=Dhiyugata Systems Beta,O=Swaraj Enterprises,C=IN"
if ($LASTEXITCODE -ne 0) { throw 'Key generation failed' }
keytool -list -v -keystore "$key" -alias nimivue-beta
```

Use a strong unique password and enter it at the prompt. Record the public SHA-256 fingerprint, not the password. If the dedicated key already exists, verify it and skip generation.

```powershell
$repo = 'deshmukhabhi77/Nimivue'
gh auth status
[Convert]::ToBase64String([IO.File]::ReadAllBytes($key)) | gh secret set NIMIVUE_PERMANENT_BETA_KEYSTORE_B64 --repo $repo
gh secret set NIMIVUE_PERMANENT_BETA_PASSWORD --repo $repo
$cert = (Read-Host 'Public SHA-256 certificate fingerprint').Replace(':','').ToLowerInvariant()
if ($cert -notmatch '^[a-f0-9]{64}$') { throw 'Invalid fingerprint' }
gh variable set NIMIVUE_PERMANENT_BETA_CERT_SHA256 --repo $repo --body $cert
```

Enter the password only at the secret prompt. Re-run the signing experiment after the owner setup. First transition from temporary beta may require backing up and reinstalling once; later beta updates must retain this exact package and certificate and increase version codes. Do not publish or mark production approved. Current native security and licensing findings remain open.
