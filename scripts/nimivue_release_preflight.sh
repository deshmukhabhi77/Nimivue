#!/usr/bin/env bash
# Evidence-only preflight; never signs or publishes APKs.
set -euo pipefail
command_name="${1:?Specify validate-version or collect}"
version="${2:?Missing version}"
code="${3:?Missing version code}"

# Match the in-app version parser; reject leading zeros and shell arithmetic overflow.
[[ "$version" =~ ^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$ ]]
[[ "$code" =~ ^[1-9][0-9]{0,9}$ ]]
(( code >= 133 && code <= 2100000000 ))
if [[ "$command_name" == validate-version ]]; then
  exit 0
fi
[[ "$command_name" == collect ]]
tools="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Android SDK required}}/build-tools/35.0.1"
apkdir="app/build/outputs/apk/release"
out="nimivue-preflight"
mkdir -p "$out"
printf 'Source commit: %s\nVersion: %s\nVersion code: %s\nPackage: com.dhiyugata.nimivue\nMode: unsigned production preflight\n' "$(git rev-parse HEAD)" "$version" "$code" > "$out/BUILD.txt"
: > "$out/APK-MANIFESTS.txt"
: > "$out/APK-PERMISSIONS.txt"
for abi in universal arm64-v8a armeabi-v7a x86 x86_64; do
  apk="$apkdir/app-$abi-release-unsigned.apk"
  test -s "$apk"
  badging="$("$tools/aapt" dump badging "$apk")"
  grep -Fq "package: name='com.dhiyugata.nimivue'" <<< "$badging"
  grep -Fq "versionCode='$code'" <<< "$badging"
  grep -Fq "versionName='$version'" <<< "$badging"
  # Guard the public identity in the default label and every localized label.
  grep -Fxq "application-label:'Nimivue'" <<< "$badging"
  if ! awk '/^application-label(-[^:]+)?:/ && $0 !~ /:\x27Nimivue\x27$/ { bad=1; print } END { exit bad }' <<< "$badging"; then
    echo "::error::Unexpected localized application label: $abi"
    exit 1
  fi
  if grep -q '^application-debuggable' <<< "$badging"; then
    echo "::error::Unexpected debuggable production variant: $abi"
    exit 1
  fi
  "$tools/zipalign" -c 4 "$apk"
  printf '\n=== %s ===\n%s\n' "$abi" "$badging" >> "$out/APK-MANIFESTS.txt"
  printf '\n=== %s ===\n' "$abi" >> "$out/APK-PERMISSIONS.txt"
  "$tools/aapt" dump permissions "$apk" >> "$out/APK-PERMISSIONS.txt"
done
# Fail on an unexpected extra or missing APK rather than mix variants.
test "$(find "$apkdir" -maxdepth 1 -type f -name '*.apk' | wc -l)" -eq 5
python3 scripts/nimivue_native_inventory.py "$apkdir" > "$out/NATIVE-LIBRARIES.tsv"
python3 scripts/nimivue_native_clues.py "$apkdir" > "$out/NATIVE-LICENSE-CLUES.json"
./gradlew :app:dependencies --configuration releaseRuntimeClasspath -Pnimivue-version="$version" -Pnimivue-version-code="$code" --no-daemon --console=plain > "$out/DEPENDENCIES.txt"
if grep -Eq '(^|[[:space:]])FAILED($|[[:space:]])' "$out/DEPENDENCIES.txt"; then
  echo "::error::Release dependency graph has unresolved artifacts."
  exit 1
fi
./gradlew -I scripts/nimivue_dependency_evidence.gradle :app:nimivueExternalArtifactEvidence -Pnimivue-version="$version" -Pnimivue-version-code="$code" --no-daemon --console=plain
test -s "$out/EXTERNAL-ARTIFACTS.tsv"
test "$(wc -l < "$out/EXTERNAL-ARTIFACTS.tsv")" -gt 1
(cd "$apkdir" && sha256sum ./*.apk) > "$out/UNSIGNED-APK-SHA256SUMS.txt"
(cd "$out" && sha256sum NATIVE-LIBRARIES.tsv EXTERNAL-ARTIFACTS.tsv > APPROVAL-HASHES.txt)
cat "$out/BUILD.txt" "$out/APPROVAL-HASHES.txt"
