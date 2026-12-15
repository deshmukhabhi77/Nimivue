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
stage="artifact-verification"
export ANDROID_AVD_HOME="$private_dir/avd"
mkdir -p "$ANDROID_AVD_HOME"
cleanup() {
  local status=$?
  trap - EXIT
  set +e
  if [[ "$status" -ne 0 ]]; then
    printf 'Failed stage: %s; exit status: %s\n' "$stage" "$status" | tee "$evidence/failure-stage.txt"
    timeout 15 adb devices -l > "$evidence/adb-devices.txt" 2>&1
    if [[ -n "$emulator_pid" ]]; then
      timeout 15 adb -s emulator-5554 shell getprop > "$evidence/boot-properties.txt" 2>&1
      timeout 20 adb -s emulator-5554 logcat -d -t 1500 > "$evidence/boot-logcat.txt" 2>&1
    fi
    if [[ -f "$evidence/emulator.log" ]]; then tail -n 80 "$evidence/emulator.log"; fi
  fi
  [[ -z "$fixture_pid" ]] || sudo kill "$fixture_pid" 2>/dev/null
  if [[ -n "$emulator_pid" ]]; then
    timeout 15 adb -s emulator-5554 emu kill >/dev/null 2>&1
    kill "$emulator_pid" 2>/dev/null
    wait "$emulator_pid" 2>/dev/null
  fi
  rm -rf "$private_dir"
  exit "$status"
}
trap cleanup EXIT
umask 077
mark_stage() {
  stage="$1"
  printf 'STAGE %s\n' "$stage" | tee -a "$evidence/stages.txt"
}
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
mark_stage local-https-fixture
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
# Verify fixture without exposing real credentials or making public requests.
curl --fail --silent --show-error --noproxy '*' --max-time 15 \
  --cacert "$private_dir/ca.pem" \
  --resolve api.github.com:443:127.0.0.1 \
  'https://api.github.com/repos/deshmukhabhi77/Nimivue/releases?per_page=30' \
  > "$evidence/fixture-preflight.json"
python3 - "$evidence/fixture-preflight.json" "$version" <<'PY'
import json
import pathlib
import sys
releases = json.loads(pathlib.Path(sys.argv[1]).read_text())
assert len(releases) == 1
release = releases[0]
assert release["tag_name"] == "nimivue-beta-" + sys.argv[2]
assert release["prerelease"] and not release["draft"]
assert release["assets"][0]["digest"] == "sha256:" + "0" * 64
PY
# AOSP userdebug image, never attach another device. Use the same explicit
# AVD directory for creation and launch; refuse to boot an unverified AVD.
mark_stage avd-creation
devices="$(timeout 20 adb devices)"
test -z "$(printf '%s\n' "$devices" | awk 'NR>1 && NF {print $1}')"
timeout 30 "$ANDROID_HOME/emulator/emulator" -accel-check > "$evidence/acceleration.txt" 2>&1
avdmanager_bin="$ANDROID_HOME/cmdline-tools/12266719/bin/avdmanager"
if [[ ! -x "$avdmanager_bin" ]]; then avdmanager_bin="$(command -v avdmanager)"; fi
timeout 30 "$avdmanager_bin" list device -c > "$evidence/hardware-profiles.txt"
grep -Eq '^[[:space:]]*"?pixel_2"?[[:space:]]*
timeout 120 "$avdmanager_bin" create avd --force --name nimivue-ci \
  --path "$ANDROID_AVD_HOME/nimivue-ci.avd" \
  --package "system-images;android-32;default;x86_64" --abi x86_64 \
  --device pixel_2 </dev/null > "$evidence/avd-create.log" 2>&1 || {
    cat "$evidence/avd-create.log"
    exit 1
  }
test -s "$ANDROID_AVD_HOME/nimivue-ci.ini"
test -s "$ANDROID_AVD_HOME/nimivue-ci.avd/config.ini"
grep -Fxq "path=$ANDROID_AVD_HOME/nimivue-ci.avd" "$ANDROID_AVD_HOME/nimivue-ci.ini"
grep -Eq '^abi.type[[:space:]]*=[[:space:]]*x86_64$' "$ANDROID_AVD_HOME/nimivue-ci.avd/config.ini"
"$ANDROID_HOME/emulator/emulator" -list-avds > "$evidence/avd-list.txt"
grep -Fxq nimivue-ci "$evidence/avd-list.txt"
cp "$ANDROID_AVD_HOME/nimivue-ci.ini" "$evidence/avd-location.txt"
echo "PASS: AVD creation and lookup verified"
mark_stage initial-emulator-boot
"$ANDROID_HOME/emulator/emulator" -avd nimivue-ci -port 5554 -no-window -no-audio \
  -no-snapshot -no-boot-anim -gpu swiftshader_indirect -writable-system \
  -accel on -cores 2 -memory 3072 -partition-size 4096 -verbose \
  > "$evidence/emulator.log" 2>&1 &
emulator_pid=$!
export ANDROID_SERIAL=emulator-5554
boot() {
  local deadline=$((SECONDS + 420))
  local state completed
  while (( SECONDS < deadline )); do
    if ! kill -0 "$emulator_pid" 2>/dev/null; then
      echo "::error::Emulator process exited during $stage"
      return 1
    fi
    state="$(timeout 10 adb get-state 2>/dev/null || true)"
    if [[ "$state" == device ]]; then
      completed="$(timeout 10 adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
      if [[ "$completed" == 1 ]] && timeout 15 adb shell pm path android >/dev/null 2>&1; then
        echo "PASS: $stage, Android boot completed and package manager ready"
        return 0
      fi
    fi
    sleep 5
  done
  echo "::error::Android boot timeout during $stage"
  return 124
}
root_adb() {
  timeout 30 adb root
  timeout 60 adb wait-for-device
  test "$(timeout 15 adb shell id -u | tr -d '\r')" = 0
}
boot
mark_stage writable-system-setup
root_adb
timeout 90 adb disable-verity
timeout 30 adb reboot
sleep 5
mark_stage writable-system-reboot
boot
root_adb
timeout 90 adb remount | tee "$evidence/remount.txt"
# Only local loopback fixture names. No proxy of actual GitHub or real credentials.
adb pull /system/etc/hosts "$private_dir/hosts"
printf '\n10.0.2.2 api.github.com github.com release-assets.githubusercontent.com\n' >> "$private_dir/hosts"
adb push "$private_dir/hosts" /system/etc/hosts
hash="$(openssl x509 -in "$private_dir/ca.pem" -subject_hash_old -noout)"
adb push "$private_dir/ca.pem" "/system/etc/security/cacerts/$hash.0"
adb shell "chmod 644 /system/etc/hosts /system/etc/security/cacerts/$hash.0; restorecon /system/etc/hosts /system/etc/security/cacerts/$hash.0"
timeout 30 adb reboot
sleep 5
mark_stage fixture-trust-reboot
boot
root_adb
adb shell cat /system/etc/hosts | grep -F '10.0.2.2 api.github.com github.com release-assets.githubusercontent.com'
adb shell test -f "/system/etc/security/cacerts/$hash.0"
mark_stage baseline-installation
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global animator_duration_scale 0
adb shell input keyevent KEYCODE_WAKEUP
adb shell wm dismiss-keyguard
timeout 120 adb install "$baseline"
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
mark_stage actual-updater-ui-test
python3 -u .github/scripts/nimivue-controlled-ui.py \
  --version "$version" --mode "$private_dir/mode" --evidence "$evidence" | tee "$evidence/result.txt"
grep -q 'FIXTURE APK bad complete' "$evidence/fixture.log"
grep -q 'FIXTURE APK good complete' "$evidence/fixture.log"
grep -q 'PASS: controlled update completed via actual Android installer' "$evidence/result.txt"

echo "PASS: all controlled-update assertions completed" | tee -a "$evidence/stages.txt"
 "$evidence/hardware-profiles.txt"
timeout 120 "$avdmanager_bin" create avd --force --name nimivue-ci \
  --path "$ANDROID_AVD_HOME/nimivue-ci.avd" \
  --package "system-images;android-32;default;x86_64" --abi x86_64 \
  --device pixel_2 </dev/null > "$evidence/avd-create.log" 2>&1 || {
    cat "$evidence/avd-create.log"
    exit 1
  }
test -s "$ANDROID_AVD_HOME/nimivue-ci.ini"
test -s "$ANDROID_AVD_HOME/nimivue-ci.avd/config.ini"
grep -Fxq "path=$ANDROID_AVD_HOME/nimivue-ci.avd" "$ANDROID_AVD_HOME/nimivue-ci.ini"
grep -Eq '^abi.type[[:space:]]*=[[:space:]]*x86_64$' "$ANDROID_AVD_HOME/nimivue-ci.avd/config.ini"
"$ANDROID_HOME/emulator/emulator" -list-avds > "$evidence/avd-list.txt"
grep -Fxq nimivue-ci "$evidence/avd-list.txt"
cp "$ANDROID_AVD_HOME/nimivue-ci.ini" "$evidence/avd-location.txt"
echo "PASS: AVD creation and lookup verified"
mark_stage initial-emulator-boot
"$ANDROID_HOME/emulator/emulator" -avd nimivue-ci -port 5554 -no-window -no-audio \
  -no-snapshot -no-boot-anim -gpu swiftshader_indirect -writable-system \
  -accel on -cores 2 -memory 3072 -partition-size 4096 -verbose \
  > "$evidence/emulator.log" 2>&1 &
emulator_pid=$!
export ANDROID_SERIAL=emulator-5554
boot() {
  local deadline=$((SECONDS + 420))
  local state completed
  while (( SECONDS < deadline )); do
    if ! kill -0 "$emulator_pid" 2>/dev/null; then
      echo "::error::Emulator process exited during $stage"
      return 1
    fi
    state="$(timeout 10 adb get-state 2>/dev/null || true)"
    if [[ "$state" == device ]]; then
      completed="$(timeout 10 adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
      if [[ "$completed" == 1 ]] && timeout 15 adb shell pm path android >/dev/null 2>&1; then
        echo "PASS: $stage, Android boot completed and package manager ready"
        return 0
      fi
    fi
    sleep 5
  done
  echo "::error::Android boot timeout during $stage"
  return 124
}
root_adb() {
  timeout 30 adb root
  timeout 60 adb wait-for-device
  test "$(timeout 15 adb shell id -u | tr -d '\r')" = 0
}
boot
mark_stage writable-system-setup
root_adb
timeout 90 adb disable-verity
timeout 30 adb reboot
sleep 5
mark_stage writable-system-reboot
boot
root_adb
timeout 90 adb remount | tee "$evidence/remount.txt"
# Only local loopback fixture names. No proxy of actual GitHub or real credentials.
adb pull /system/etc/hosts "$private_dir/hosts"
printf '\n10.0.2.2 api.github.com github.com release-assets.githubusercontent.com\n' >> "$private_dir/hosts"
adb push "$private_dir/hosts" /system/etc/hosts
hash="$(openssl x509 -in "$private_dir/ca.pem" -subject_hash_old -noout)"
adb push "$private_dir/ca.pem" "/system/etc/security/cacerts/$hash.0"
adb shell "chmod 644 /system/etc/hosts /system/etc/security/cacerts/$hash.0; restorecon /system/etc/hosts /system/etc/security/cacerts/$hash.0"
timeout 30 adb reboot
sleep 5
mark_stage fixture-trust-reboot
boot
root_adb
adb shell cat /system/etc/hosts | grep -F '10.0.2.2 api.github.com github.com release-assets.githubusercontent.com'
adb shell test -f "/system/etc/security/cacerts/$hash.0"
mark_stage baseline-installation
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global animator_duration_scale 0
adb shell input keyevent KEYCODE_WAKEUP
adb shell wm dismiss-keyguard
timeout 120 adb install "$baseline"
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
mark_stage actual-updater-ui-test
python3 -u .github/scripts/nimivue-controlled-ui.py \
  --version "$version" --mode "$private_dir/mode" --evidence "$evidence" | tee "$evidence/result.txt"
grep -q 'FIXTURE APK bad complete' "$evidence/fixture.log"
grep -q 'FIXTURE APK good complete' "$evidence/fixture.log"
grep -q 'PASS: controlled update completed via actual Android installer' "$evidence/result.txt"

echo "PASS: all controlled-update assertions completed" | tee -a "$evidence/stages.txt"
