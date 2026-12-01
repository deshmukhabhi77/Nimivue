# Aniyomi Lab experimental APK signing

The experimental branch uses the existing debug application ID. A consistent signing certificate is required for Android to accept later builds as updates. Do not use the original Aniyomi release key or any production signing key.

The cloud workflow supports the repository Actions secret `LAB_DEBUG_KEYSTORE_B64`. It restores the private experimental keystore to the default Android debug signing location. Its alias must be `androiddebugkey`, and its store and key passwords must both be `android` (the standard Android debug signing convention). Treat the entire keystore and its Base64 encoding as confidential even though the password is conventional.

## One-time setup (private terminal with Java 17 and GitHub CLI)

Use a private terminal, for example your own GitHub Codespace, and authenticate GitHub CLI with access to manage this repository's Actions secrets. Do not commit the key or paste it into chat.

```bash
umask 077
mkdir -p "$HOME/.aniyomi-lab-signing"
key="$HOME/.aniyomi-lab-signing/debug.keystore"
if [ ! -e "$key" ]; then
  keytool -genkeypair -keystore "$key" -storetype JKS \
    -storepass android -keypass android -alias androiddebugkey \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Aniyomi Lab Debug,O=Aniyomi Lab,C=IN"
fi
base64 -w0 "$key" | gh secret set LAB_DEBUG_KEYSTORE_B64 --repo deshmukhabhi77/aniyomi-lab
```

Keep an offline encrypted backup of the keystore. If the CLI token lacks secret-management permission, use the repository Settings > Secrets and variables > Actions > New repository secret, and paste the Base64 encoding there privately.

The secret must be set before the next consistently signed build. A build without the secret still produces a test APK with the runner's temporary key and displays a warning.

After uploading the secret, calculate the public certificate fingerprint and configure the two repository Actions variables:

```bash
fingerprint="$(keytool -exportcert -keystore "$key" -storepass android -alias androiddebugkey | sha256sum | cut -d ' ' -f 1)"
gh variable set LAB_SIGNING_CERT_SHA256 --body "$fingerprint" --repo deshmukhabhi77/aniyomi-lab
gh variable set LAB_REQUIRE_PERSISTENT_SIGNING --body true --repo deshmukhabhi77/aniyomi-lab
```

The workflow now verifies the APK against the pinned certificate and refuses to fall back to a temporary key when persistent signing is required. Each published ARM64 release includes SIGNING.txt with its actual signing mode and certificate SHA-256. The certificate fingerprint is public; the private keystore must never be committed or shared. The variables should be set only after the secret is installed. The GitHub connector does not expose secret creation, so these one-time steps require the repository owner's private terminal or GitHub settings.

An APK already installed with a different signing certificate cannot be upgraded in place. First make and verify a backup from the experimental app. If needed, uninstall ONLY the experimental debug app, install the new consistently signed APK, and restore the backup. Never remove the official Aniyomi installation to solve a debug signature conflict.

This is a development signing setup, not a production release-signing recommendation. Do not rotate the key unless you intend to migrate existing experimental installations.
