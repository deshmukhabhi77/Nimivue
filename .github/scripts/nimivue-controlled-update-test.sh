#!/usr/bin/env bash
# Private runner only. Do not execute against a personal or production phone.
set -euo pipefail
baseline="$(realpath "$1")"
candidate="$(realpath "$2")"
version="$3"
evidence="$(realpath -m "$4")"
mkdir -p "$evidence"
tools="$ANDROID_HOME/build-tools/35.0.1"
pkg=com.dhiyugata.nimivue.beta
cert=9920ebb17fcad8b086b7f1d482c67d8878de7db69aacc4adfa37f2b76b45b33c
[[ "$version" =~ ^[0-9]+$ ]] && (( version > 1023 ))
private_dir="$(mktemp -d "$RUNNER_TEMP/nimivue-controlled.XXXXXX")"
emulator_pid=""
fixture_pid=""
cleanup() {
  [[ -z "$fixture_pid" ]] || sudo kill "$fixture_pid" 2>/dev/null || true
  adb -s emulator-5554 emu kill >/dev/null 2>&1 || true
  [[ -z "$emulator_pid" ]] || kill "$emulator_pid" 2>/dev/null || true
  rm -rf "$private_dir"
}
trap cleanup EXIT
umask 077
for item in "$baseline" "$candidate"; do
  test -s "$item"
  "$tools/apksigner" verify --print-certs "$item" > "$private_dir/cert.txt"
  test "$(grep -Ec '^Signer #[0-9]+ certificate SHA-256 digest:' "$private_dir/cert.txt")" -eq 1
  grep -Fxq "Signer #1 certificate SHA-256 digest: $cert" "$private_dir/cert.txt"
  "$tools/aapt" dump badging "$item" > "$private_dir/badging.txt"
  sed -n '1p' "$private_dir/badging.txt"
done
"$tools/aapt" dump badging "$baseline" > "$evidence/baseline-manifest.txt"
"$tools/aapt" dump badging "$candidate" > "$evidence/candidate-manifest.txt"
grep -Fq "package: name='$pkg' versionCode='1023'" "$evidence/baseline-manifest.txt"
grep -Fq "package: name='$pkg' versionCode='$version'" "$evidence/candidate-manifest.txt"
sha256sum "$baseline" "$candidate" > "$evidence/tested-apks.txt"
# Create a throwaway CA and leaf for the fixture, NOT an APK signing key.
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -sha256 \
  -keyout "$private_dir/ca.key" -out "$private_dir/ca.pem" \
  -subj '/CN=Nimivue disposable CI fixture CA' \
  -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign'
openssl req -new -newkey rsa:2048 -nodes -keyout "$private_dir/leaf.key" \
  -out "$private_dir/leaf.csr" -subj '/CN=api.github.com'
printf '%s\n' 'subjectAltName=DNS:api.github.com,DNS:github.com,DNS:release-assets.githubusercontent.com' \
  'basicConstraints=critical,CA:FALSE' 'extendedKeyUsage=serverAuth' \
  'keyUsage=critical,digitalSignature,keyEncipherment' > "$private_dir/leaf.ext"
openssl x509 -req -in "$private_dir/leaf.csr" -CA "$private_dir/ca.pem" \
  -CAkey "$private_dir/ca.key" -CAcreateserial -days 1 -sha256 \
  -extfile "$private_dir/leaf.ext" -out "$private_dir/leaf.pem"
echo bad > "$private_dir/mode"
sudo -n python3 -u .github/scripts/nimivue-controlled-fixture.py \
  --apk "$candidate" --version "$version" --mode "$private_dir/mode" \
  --cert "$private_dir/leaf.pem" --key "$private_dir/leaf.key" \
  > "$evidence/fixture.log" 2>&1 &
fixture_pid=$!
for _ in $(seq 1 20); do
  grep -q 'Local TLS fixture ready' "$evidence/fixture.log" && break
  sleep 1
done
grep -q 'Local TLS fixture ready' "$evidence/fixture.log"
# AOSP userdebug image, never attach another device.
test -z "$(adb devices | awk 'NR>1 && NF {print $1}')"
echo no | avdmanager create avd --force --name nimivue-ci --package "system-images;android-32;default;x86_64"
"$ANDROID_HOME/emulator/emulator" -avd nimivue-ci -port 5554 -no-window -no-audio \
  -no-snapshot -no-boot-anim -gpu swiftshader_indirect -writable-system \
  > "$evidence/emulator.log" 2>&1 &
emulator_pid=$!
export ANDROID_SERIAL=emulator-5554
boot() {
  timeout 240 adb wait-for-device
  for _ in $(seq 1 120); do
    [[ "$(adb shell getprop sys.boot_completed | tr -d '\r')" == 1 ]] && return
    sleep 2
  done
  return 1
}
boot
adb root
adb wait-for-device
test "$(adb shell id -u | tr -d '\r')" = 0
adb disable-verity || true
adb reboot
boot
adb root
adb wait-for-device
adb remount
# Only local loopback fixture names. No proxy of actual GitHub or real credentials.
adb pull /system/etc/hosts "$private_dir/hosts"
printf '\n10.0.2.2 api.github.com github.com release-assets.githubusercontent.com\n' >> "$private_dir/hosts"
adb push "$private_dir/hosts" /system/etc/hosts
hash="$(openssl x509 -in "$private_dir/ca.pem" -subject_hash_old -noout)"
adb push "$private_dir/ca.pem" "/system/etc/security/cacerts/$hash.0"
adb shell "chmod 644 /system/etc/hosts /system/etc/security/cacerts/$hash.0; restorecon /system/etc/hosts /system/etc/security/cacerts/$hash.0"
adb reboot
boot
adb root
adb wait-for-device
test "$(adb shell id -u | tr -d '\r')" = 0
adb shell cat /system/etc/hosts | grep -F '10.0.2.2 api.github.com github.com release-assets.githubusercontent.com'
adb shell test -f "/system/etc/security/cacerts/$hash.0"
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global animator_duration_scale 0
adb shell input keyevent KEYCODE_WAKEUP
adb shell wm dismiss-keyguard
adb install "$baseline"
# Seed ONLY the disposable test app: skip first-run onboarding and create test
# state to prove update does not wipe app-private files. No personal data.
data="/data/user/0/$pkg"
uid="$(adb shell stat -c %u "$data" | tr -d '\r')"
gid="$(adb shell stat -c %g "$data" | tr -d '\r')"
[[ "$uid" =~ ^[0-9]+$ && "$gid" =~ ^[0-9]+$ ]]
printf '%s\n' '<?xml version="1.0" encoding="utf-8" standalone="yes" ?>' \
  '<map><boolean name="__APP_STATE_onboarding_complete" value="true" /></map>' > "$private_dir/prefs.xml"
printf '%s\n' beta23-test-state > "$private_dir/sentinel.txt"
adb shell "mkdir -p $data/shared_prefs $data/files"
adb push "$private_dir/prefs.xml" "$data/shared_prefs/${pkg}_preferences.xml"
adb push "$private_dir/sentinel.txt" "$data/files/nimivue-ci-sentinel.txt"
adb shell "chown -R $uid:$gid $data/shared_prefs $data/files; chmod 700 $data/shared_prefs $data/files; chmod 600 $data/shared_prefs/${pkg}_preferences.xml $data/files/nimivue-ci-sentinel.txt; restorecon -RF $data/shared_prefs $data/files"
# Test permission setup only; the normal Android installation UI still requires confirmation.
adb shell appops set "$pkg" REQUEST_INSTALL_PACKAGES allow
python3 -u .github/scripts/nimivue-controlled-ui.py \
  --version "$version" --mode "$private_dir/mode" --evidence "$evidence" | tee "$evidence/result.txt"
grep -q 'FIXTURE APK bad complete' "$evidence/fixture.log"
grep -q 'FIXTURE APK good complete' "$evidence/fixture.log"
grep -q 'PASS: controlled update completed via actual Android installer' "$evidence/result.txt"
