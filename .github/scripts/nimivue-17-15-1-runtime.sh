#!/usr/bin/env bash
# Disposable GitHub CI runner only; no physical or personal device attachment.
set -euo pipefail
mode="$1"; shift
case "$mode" in
fetch)
  root="$(realpath -m "$1")"
  mkdir -p "$root/apks" "$root/candidates"
  fetch_pinned() {
    local id="$1" hash="$2" commit="$3" dest="$4"
    mkdir -p "$dest"
    test "$(gh api "repos/$GITHUB_REPOSITORY/actions/artifacts/$id" --jq '.digest')" = "sha256:$hash"
    test "$(gh api "repos/$GITHUB_REPOSITORY/actions/artifacts/$id" --jq '.workflow_run.head_sha')" = "$commit"
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-filesize 500000000 --max-time 600 --retry 2 -H "Authorization: Bearer $GH_TOKEN" -H 'Accept: application/vnd.github+json' "$GITHUB_API_URL/repos/$GITHUB_REPOSITORY/actions/artifacts/$id/zip" -o "$root/$id.zip"
    printf '%s  %s\n' "$hash" "$root/$id.zip" | sha256sum -c -
    unzip -q "$root/$id.zip" -d "$dest"
  }
  fetch_pinned 17111195165 200bf2442adbe88163eba55ecd79863394a35f1314d6c5a93f1cdcdadb37c782 c3166d5424f95814e3c412a4e562e9559bccc70c "$root/apks"
  fetch_pinned 17116118330 00becb2916c28c6eebbdcf76bbccd231ae180f1278117374795d0adbd7c8137f f22577fbbe884495cde66ed77f4556714a07b7be "$root/candidates/arm64-v8a"
  fetch_pinned 17129125988 fefd449269e926e7b5a4dc278d2dcc1886ffa2dac9f0bffa8db2609338cbb740 f22577fbbe884495cde66ed77f4556714a07b7be "$root/candidates/x86_64"
  for d in "$root/apks" "$root/candidates/arm64-v8a" "$root/candidates/x86_64"; do
    (cd "$d" && sha256sum -c SHA256SUMS.txt)
  done
  ;;
runtime)
  stage_dir="$(realpath "$1")"
  evidence="$(realpath "$2")"
  private_dir="$(mktemp -d "$RUNNER_TEMP/nimivue17151.XXXXXX")"
  export ANDROID_AVD_HOME="$private_dir/avd"
  mkdir -p "$ANDROID_AVD_HOME"
  export ANDROID_SERIAL=emulator-5554
  emulator_pid=""
  stage="preflight"
  mark() { stage="$1"; printf 'STAGE %s\n' "$stage" | tee -a "$evidence/stages.txt"; }
  cleanup() {
    local rc=$?
    trap - EXIT
    set +e
    printf 'Final stage: %s; exit: %s\n' "$stage" "$rc" > "$evidence/exit-stage.txt"
    timeout -k 3 10 adb devices -l > "$evidence/adb-devices-final.txt" 2>&1
    if [[ -n "$emulator_pid" ]]; then
      timeout -k 3 12 adb shell getprop > "$evidence/boot-properties.txt" 2>&1
      timeout -k 3 15 adb logcat -d -t 1800 > "$evidence/native-logcat.txt" 2>&1
      timeout -k 3 10 adb emu kill >/dev/null 2>&1
      kill "$emulator_pid" 2>/dev/null
      for _ in $(seq 1 10); do kill -0 "$emulator_pid" 2>/dev/null || break; sleep 1; done
      kill -KILL "$emulator_pid" 2>/dev/null
      wait "$emulator_pid" 2>/dev/null
    fi
    if [[ "$rc" -ne 0 && -f "$evidence/emulator.log" ]]; then tail -n 80 "$evidence/emulator.log";fi
    rm -rf "$private_dir"
    exit "$rc"
  }
  trap cleanup EXIT
  unset ANDROID_SERIAL
  devices="$(timeout -k 3 20 adb devices)"
  test -z "$(printf '%s\n' "$devices" | awk 'NR>1 && NF {print $1}')"
  test -c /dev/kvm
  timeout -k 3 30 "$ANDROID_HOME/emulator/emulator" -accel-check > "$evidence/acceleration.txt" 2>&1
  mark avd-creation
  avdmanager_bin="$ANDROID_HOME/cmdline-tools/12266719/bin/avdmanager"
  if [[ ! -x "$avdmanager_bin" ]]; then avdmanager_bin="$(command -v avdmanager)"; fi
  timeout -k 3 30 "$avdmanager_bin" list device -c > "$evidence/hardware-profiles.txt"
  grep -Eq '^[[:space:]]*"?pixel_2"?[[:space:]]*$' "$evidence/hardware-profiles.txt"
  timeout -k 5 120 "$avdmanager_bin" create avd --force --name nimivue-ci \
    --path "$ANDROID_AVD_HOME/nimivue-ci.avd" \
    --package "system-images;android-32;default;x86_64" --abi x86_64 \
    --device pixel_2 </dev/null > "$evidence/avd-create.log" 2>&1 || { cat "$evidence/avd-create.log"; exit 1; }
  test -s "$ANDROID_AVD_HOME/nimivue-ci.ini"
  test -s "$ANDROID_AVD_HOME/nimivue-ci.avd/config.ini"
  grep -Fxq "path=$ANDROID_AVD_HOME/nimivue-ci.avd" "$ANDROID_AVD_HOME/nimivue-ci.ini"
  grep -Eq '^abi.type[[:space:]]*=[[:space:]]*x86_64$' "$ANDROID_AVD_HOME/nimivue-ci.avd/config.ini"
  timeout -k 3 30 "$ANDROID_HOME/emulator/emulator" -list-avds > "$evidence/avd-list.txt"
  grep -Fxq nimivue-ci "$evidence/avd-list.txt"
  cp "$ANDROID_AVD_HOME/nimivue-ci.ini" "$evidence/avd-location.txt"
  echo "PASS: AVD creation and lookup verified"
  mark local-fixtures
  timeout -k 3 60 ffmpeg -hide_banner -loglevel error -y -f lavfi -i sine=frequency=440:sample_rate=48000 -t 1 -c:a pcm_s16le "$private_dir/audio.wav"
  timeout -k 3 60 ffmpeg -hide_banner -loglevel error -y -f lavfi -i testsrc2=size=96x64:rate=10 -t 1 -c:v libx264 -pix_fmt yuv420p "$private_dir/video.mp4"
  for label in baseline candidate; do
    cp "$private_dir/audio.wav" "$private_dir/video.mp4" "$stage_dir/native-playback-smoke" "$stage_dir/$label/"
    (cd "$stage_dir/$label" && sha256sum * | sort) > "$evidence/$label-push-sha256.txt"
  done
  mark initial-boot
  "$ANDROID_HOME/emulator/emulator" -avd nimivue-ci -port 5554 -no-window -no-audio \
    -no-snapshot -no-boot-anim -gpu swiftshader_indirect -accel on -cores 2 -memory 3072 \
    -partition-size 4096 -verbose > "$evidence/emulator.log" 2>&1 &
  emulator_pid=$!
  export ANDROID_SERIAL=emulator-5554
  deadline=$((SECONDS + 420))
  ready=0
  while (( SECONDS < deadline )); do
    kill -0 "$emulator_pid" 2>/dev/null || { echo "Emulator exited before readiness"; exit 1; }
    state="$(timeout -k 3 10 adb get-state 2>/dev/null || true)"
    if [[ "$state" == device ]]; then
      completed="$(timeout -k 3 10 adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
      if [[ "$completed" == 1 ]] && timeout -k 3 15 adb shell pm path android >/dev/null 2>&1; then ready=1;break;fi
    fi
    sleep 5
  done
  test "$ready" = 1
  test "$(timeout -k 3 15 adb shell getprop ro.product.cpu.abi | tr -d '\r')" = x86_64
  echo "PASS: verified x86_64 Android boot and package manager readiness"
  timeout -k 3 20 adb shell svc wifi disable > "$evidence/wifi.txt" 2>&1 || true
  timeout -k 3 20 adb shell svc data disable > "$evidence/data.txt" 2>&1 || true
  for label in baseline candidate; do
    mark "$label-native-runtime"
    remote="/data/local/tmp/nimivue17151-$label"
    timeout -k 3 15 adb shell mkdir -p "$remote"
    timeout -k 5 120 adb push "$stage_dir/$label/." "$remote/"
    timeout -k 3 15 adb shell chmod 700 "$remote/native-playback-smoke"
    timeout -k 5 60 adb shell "cd $remote && sha256sum *" | tr -d '\r' | sort > "$evidence/$label-device-sha256.txt"
    cmp "$evidence/$label-push-sha256.txt" "$evidence/$label-device-sha256.txt"
    timeout -k 5 150 adb shell "cd $remote && LD_LIBRARY_PATH=$remote ./native-playback-smoke audio.wav video.mp4" | tr -d '\r' | tee "$evidence/$label-runtime.txt"
    grep -Fxq 'PASS: JNI library loaded, XML parser, local audio and video playback EOF' "$evidence/$label-runtime.txt"
  done
  mark complete
  python3 - "$evidence" <<'PY'
import pathlib,hashlib,json,sys
p=pathlib.Path(sys.argv[1])
def h(n):
    with (p/n).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
g={"runtime":"PASS","candidate_commit":"f22577fbbe884495cde66ed77f4556714a07b7be","inputs_sha256":h("RUNTIME-INPUTS.json"),"logs":{n:h(n+"-runtime.txt") for n in ("baseline","candidate")},"scope":"x86_64 emulator local WAV and H264 MP4 EOF, native JNI loader and XML parser; not physical or full UI testing"}
(p/"RUNTIME-PASS.json").write_text(json.dumps(g,indent=2,sort_keys=True)+"\n")
PY
  ;;
*) echo "usage: $0 fetch ROOT | runtime STAGE EVIDENCE" >&2;exit 2;;
esac
