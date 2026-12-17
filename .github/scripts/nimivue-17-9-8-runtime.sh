#!/usr/bin/env bash
# Only fresh GitHub Actions emulator instances. No user device or production network.
set -euo pipefail
abi="$1"
root="$(realpath "$2")"
evidence="$(realpath -m "$3")"
mkdir -p "$evidence"
export ANDROID_AVD_HOME="$RUNNER_TEMP/nimivue-1798-$abi-avd"
mkdir -p "$ANDROID_AVD_HOME"
# The prior x86_64 API-32 image had no 32-bit ABI, and the ARM image
# was correctly rejected on the x86 host. Use native matching hosts and images.
python3 - "$root" "$evidence" "$abi" <<'PY'
import hashlib,json,pathlib,sys
root,evidence=map(pathlib.Path,sys.argv[1:3])
abi=sys.argv[3]
p=json.loads((evidence/"RUNTIME-PAYLOADS.json").read_text())
expected={"x86":"d3243e97e8eac674026736ced6ee6707fe740fe2b54538c3f8f717b7c538d94f",
          "armeabi-v7a":"3d32e37a745fd263c9391606e4cf11f0be1320e1108e72ad77fca88d6a486d0b"}
old={"x86":"9eef90154d953ed3dc39abb4af5a8ca6fc76474c2f07e66e44c8fcbd60572f05",
     "armeabi-v7a":"4df8b2e81690dd1393a94f65c18b41e5b91494b10b21415823a94ab6bb81018a"}
assert p["abi"]==abi and p["candidate_sha256"]==expected[abi]
for mode in ("old","new"):
 actual={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (root/mode).iterdir() if f.is_file()}
 assert actual==p[mode],f"Payload inventory mismatch: {mode}"
assert p["old"]["libc++_shared.so"]==old[abi] and p["new"]["libc++_shared.so"]==expected[abi]
assert p["old"].keys()==p["new"].keys()
assert {n for n in p["old"] if p["old"][n]!=p["new"][n]}=={"libc++_shared.so"}
assert (root/"consumers.txt").read_text().splitlines()==p["consumers"]
print("PASS: exact authenticated candidate and all fixture payload hashes")
PY
host="$(uname -m)"
printf '%s\n' "$host" > "$evidence/host-architecture.txt"
case "$abi:$host" in
  x86:x86_64)
    image="system-images;android-29;default;x86"
    acceleration=on
    test -c /dev/kvm
    sudo chmod a+rw /dev/kvm
    ;;
  armeabi-v7a:aarch64|armeabi-v7a:arm64)
    # The previous native emulator reported Hypervisor.Framework acceleration.
    # Require a positive official probe, then try the normal accelerated mode.
    test "$(uname -s)" = Darwin
    image="system-images;android-30;default;arm64-v8a"
    acceleration=on
    if ! timeout 30 "$ANDROID_HOME/emulator/emulator" -accel-check > "$evidence/arm-acceleration-probe.txt" 2>&1 ||
       ! grep -Fxq '0' "$evidence/arm-acceleration-probe.txt" ||
       ! grep -Fq 'Hypervisor.Framework' "$evidence/arm-acceleration-probe.txt"; then
      echo 'BLOCKED: standard Apple Hypervisor acceleration is not reported available' | tee "$evidence/runtime-blocked.txt"
      cat "$evidence/arm-acceleration-probe.txt"
      exit 1
    fi
    ;;
  *) echo "BLOCKED: unexpected host architecture: $abi $host" | tee "$evidence/runtime-blocked.txt"; exit 1;;
esac
sdkmanager --list --channel=0 > "$evidence/sdk-available-images.txt"
if ! awk '{print $1}' "$evidence/sdk-available-images.txt" | grep -Fx "$image" >/dev/null; then
  echo "BLOCKED: required official system image is unavailable: $image" | tee "$evidence/runtime-blocked.txt"
  exit 1
fi
{
  file "$ANDROID_HOME/emulator/emulator" "$(command -v adb)"
  "$ANDROID_HOME/emulator/emulator" -version
  adb version
} > "$evidence/host-sdk-probe.txt" 2>&1 || {
  echo 'BLOCKED: Android SDK emulator or adb cannot execute natively on this host' | tee "$evidence/runtime-blocked.txt"
  cat "$evidence/host-sdk-probe.txt"
  exit 1
}
test -z "$(adb devices | awk 'NR>1 && NF {print $1}')"
printf '%s\n' "$image" > "$evidence/selected-system-image.txt"
sdkmanager --install "$image"
echo no | avdmanager create avd --force --name nimivue-1795 --path "$ANDROID_AVD_HOME/nimivue-1795.avd" --package "$image" --device pixel_2
"$ANDROID_HOME/emulator/emulator" -avd nimivue-1795 -port 5554 -no-metrics -no-window -no-audio -no-snapshot -no-boot-anim -gpu swiftshader_indirect -accel "$acceleration" -cores 2 -memory 3072 > "$evidence/emulator.log" 2>&1 &
pid=$!
export ANDROID_SERIAL=emulator-5554
cleanup() {
  local result=$?
  trap - EXIT
  if [[ "$result" != 0 ]]; then
    printf '%s\n' 'Runtime test did not pass; do not integrate or sign.' > "$evidence/runtime-not-passed.txt"
    timeout 15 adb logcat -b all -d -t 300 > "$evidence/final-logcat.txt" 2>&1 || true
  fi
  timeout 15 adb emu kill >/dev/null 2>&1 || true
  kill "$pid" 2>/dev/null || true
  adb kill-server || true
  exit "$result"
}
trap cleanup EXIT
# Detect emulator startup failures early instead of waiting indefinitely.
ready=0
boot_attempts=240
if [[ "$abi" == armeabi-v7a ]]; then boot_attempts=90; fi
for i in $(seq 1 "$boot_attempts"); do
  if ! kill -0 "$pid" 2>/dev/null; then
    echo 'BLOCKED: emulator exited before boot; see emulator.log.' | tee "$evidence/runtime-blocked.txt"
    tail -n 60 "$evidence/emulator.log" || true
    exit 1
  fi
  if [[ "$(timeout 8 adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)" == 1 ]]; then ready=1; break; fi
  sleep 5
done
if [[ "$ready" != 1 ]]; then
  echo "BLOCKED: guest did not boot within the bounded readiness window" | tee "$evidence/runtime-blocked.txt"
  exit 1
fi
adb root
timeout 60 adb wait-for-device
ready=0
for attempt in $(seq 1 30); do
  if guest="$(timeout 12 adb shell 'getprop sys.boot_completed; id -u; pm path android' 2>&1)"; then
    guest="$(printf '%s\n' "$guest" | tr -d '\r')"
    if [[ "$(printf '%s\n' "$guest" | sed -n '1p')" == 1 && "$(printf '%s\n' "$guest" | sed -n '2p')" == 0 ]] && printf '%s\n' "$guest" | grep -q '^package:'; then
      ready=1; printf '%s\n' "$guest" > "$evidence/guest-readiness.txt"; break
    fi
  fi
  sleep 3
done
test "$ready" == 1
machine="$(adb shell uname -m | tr -d '\r')"
abilist="$(adb shell getprop ro.product.cpu.abilist32 | tr -d '\r')"
primary="$(adb shell getprop ro.product.cpu.abi | tr -d '\r')"
api="$(adb shell getprop ro.build.version.sdk | tr -d '\r')"
printf '%s\n' "$machine" "$abilist" "$primary" "$api" > "$evidence/guest-abi.txt"
test "$api" -ge 26
if [[ ",$abilist,$primary," != *",$abi,"* ]]; then
  echo "BLOCKED: guest does not expose requested 32-bit ABI $abi (32-bit list: $abilist; primary: $primary)" | tee "$evidence/runtime-blocked.txt"
  exit 1
fi
case "$abi:$machine" in
  x86:x86_64|x86:i686|x86:i386|armeabi-v7a:armv7l|armeabi-v7a:armv8l|armeabi-v7a:aarch64) ;;
  *) echo 'FAIL: guest hardware architecture does not match requested native ABI' >&2; exit 1;;
esac
firewall_top_is_reject() {
  local family="$1" rules top
  if ! rules="$(timeout 15 adb shell "$family -w 5 -S OUTPUT" 2>&1)"; then
    printf '%s rules unavailable: %s\n' "$family" "$rules" >> "$evidence/firewall-retries.txt"; return 1
  fi
  rules="$(printf '%s\n' "$rules" | tr -d '\r')"
  top="$(printf '%s\n' "$rules" | awk '/^-A OUTPUT / && !seen { print; seen=1 }')"
  [[ "$top" == '-A OUTPUT ! -o lo -j REJECT' || "$top" == '-A OUTPUT ! -o lo -j REJECT '* ]] || return 1
  timeout 15 adb shell "$family -w 5 -C OUTPUT ! -o lo -j REJECT" >> "$evidence/firewall-retries.txt" 2>&1 || return 1
  printf '%s\n' "$rules" > "$evidence/$family-output-rules.txt"
}
for family in iptables ip6tables; do
  configured=0
  for attempt in $(seq 1 8); do
    if firewall_top_is_reject "$family"; then configured=1; break; fi
    if timeout 15 adb shell "$family -w 5 -I OUTPUT 1 ! -o lo -j REJECT" >> "$evidence/firewall-retries.txt" 2>&1 &&
       firewall_top_is_reject "$family"; then configured=1; break; fi
    sleep 3
  done
  test "$configured" == 1
done
firewall_top_is_reject iptables && firewall_top_is_reject ip6tables
printf '%s\n' 'PASS: fresh native guest ready and isolated' > "$evidence/GUEST-ISOLATION-GATE.txt"
mapfile -t consumers < "$root/consumers.txt"
test "${#consumers[@]}" -ge 5
for name in "${consumers[@]}"; do [[ "$name" =~ ^lib[A-Za-z0-9_.+-]+\.so$ ]]; done
for mode in old new; do
  guest="/data/local/tmp/nimivue-1795/$mode"
  adb shell mkdir -p "$guest"
  for file in "$root/$mode/"*; do
    name="$(basename "$file")"
    [[ "$name" =~ ^[A-Za-z0-9_.+-]+$ ]]
    adb push "$file" "$guest/$name"
    actual="$(adb shell sha256sum "$guest/$name" | tr -d '\r' | awk '{print $1}')"
    expected="$(sha256sum "$file" | awk '{print $1}')"
    test "$actual" = "$expected"
    printf '%s  %s\n' "$actual" "$name" >> "$evidence/$mode-guest-sha256.txt"
  done
  adb shell chmod 700 "$guest/runtime-fixture"
  firewall_top_is_reject iptables && firewall_top_is_reject ip6tables
  timeout 240 adb shell "cd '$guest' && LD_LIBRARY_PATH='$guest' '$guest/runtime-fixture' '$guest' ${consumers[*]}" | tr -d '\r' | tee "$evidence/$mode-runtime.txt"
  grep -Fxq 'PASS: native runtime fixture complete' "$evidence/$mode-runtime.txt"
  grep -Fxq 'PASS: selected C++ runtime loaded' "$evidence/$mode-runtime.txt"
done
firewall_top_is_reject iptables && firewall_top_is_reject ip6tables
diff -u "$evidence/old-runtime.txt" "$evidence/new-runtime.txt"
python3 - "$evidence" "$abi" "$machine" "$api" <<'PY'
import hashlib,json,os,pathlib,sys
folder=pathlib.Path(sys.argv[1])
abi,machine,api=sys.argv[2:]
payload=json.loads((folder/"RUNTIME-PAYLOADS.json").read_text())
old=(folder/"old-runtime.txt").read_bytes()
new=(folder/"new-runtime.txt").read_bytes()
assert old==new and payload["abi"]==abi
text=old.decode().splitlines()
for label in ("32-bit process","supported guest page size","selected C++ runtime loaded","cross-DSO string",
              "cross-DSO exception","cross-DSO virtual dispatch and RTTI","vector sort and allocation","overlapping string insert",
              "overlapping memmove","regex","thread and cross-DSO TLS destruction","file write","file read","filesystem operations"):
 assert "PASS: "+label in text,label
for name in payload["consumers"]:
 assert "PASS: load "+name in text,name
pages=[x for x in text if x.startswith("PAGE_SIZE=")]
assert len(pages)==1 and pages[0] in ("PAGE_SIZE=4096","PAGE_SIZE=16384")
gate={"passed":True,"abi":abi,"guest_machine":machine,"guest_api":int(api),"page_size":int(pages[0].split("=")[1]),
      "guest_native_abi_verified":True,"guest_isolation_verified":True,"git_commit":os.environ["GITHUB_SHA"],
      "baseline_commit":"9b0403509894fee6c6c610611b18932809c92704","candidate_sha256":payload["candidate_sha256"],
      "old_output_sha256":hashlib.sha256(old).hexdigest(),"new_output_sha256":hashlib.sha256(new).hexdigest(),
      "consumer_count":len(payload["consumers"]),"scope":"Standalone native synthetic tests in actual Android guest, not physical device or full app regression"}
(folder/"NATIVE-RUNTIME-GATE.json").write_text(json.dumps(gate,indent=2)+"\n")
PY
