#!/usr/bin/env bash
# Isolated ARM64 source-build feasibility probe. Never installs or publishes an APK.
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
root="$(mktemp -d "$RUNNER_TEMP/nimivue-ffmpeg.XXXXXXXX")"
out="$(realpath -m "$1")"
mkdir -p "$out"
trap 'rm -rf "$root"' EXIT

checkout_exact() {
    local url="$1" sha="$2" dir="$3"
    mkdir -p "$dir"
    git -C "$dir" init -q
    git -C "$dir" remote add origin "$url"
    git -C "$dir" -c protocol.file.allow=never fetch --depth=1 origin "$sha"
    git -C "$dir" checkout --detach -q FETCH_HEAD
    test "$(git -C "$dir" rev-parse HEAD)" = "$sha"
    printf '%s  %s\n' "$sha" "$url" >> "$out/SOURCE-REVISIONS.txt"
}

wrapper="$root/wrapper"
checkout_exact https://github.com/aniyomiorg/aniyomi-mpv-lib.git da7c885c18ae117ca27239c562ea7572fce3d4f5 "$wrapper"
build="$wrapper/buildscripts"
mkdir -p "$build/deps" "$build/sdk"
checkout_exact https://github.com/FFmpeg/FFmpeg.git bfc1195a2bc9b3d88cd4d1fddfb23193a6ef08ee "$build/deps/ffmpeg"
checkout_exact https://github.com/videolan/dav1d.git 42b2b24fb8819f1ed3643aa9cf2a62f03868e3aa "$build/deps/dav1d"
checkout_exact https://github.com/GNOME/libxml2.git de918d45e1b2276a28a4cd32bcf556bef65284e4 "$build/deps/libxml2"
grep -Fxq '7.1.6' "$build/deps/ffmpeg/RELEASE"
grep -Fxq 'v_ffmpeg=n7.1' "$build/include/depinfo.sh"
sed -i 's/^v_ffmpeg=n7\.1$/v_ffmpeg=n7.1.6/; s/^v_ci_ffmpeg=n7\.1$/v_ci_ffmpeg=n7.1.6/' "$build/include/depinfo.sh"
git -C "$wrapper" diff -- buildscripts/include/depinfo.sh > "$out/FFMPEG-VERSION.patch"
test -s "$out/FFMPEG-VERSION.patch"
# Use the same mbedtls release as the upstream build recipe for compatibility.
# The published checksum is a release-publisher checksum, not independent security clearance.
mbase="https://github.com/Mbed-TLS/mbedtls/releases/download/mbedtls-3.6.2"
curl --fail --location --retry 2 --max-time 180 "$mbase/mbedtls-3.6.2.tar.bz2" -o "$root/mbedtls.tar.bz2"
curl --fail --location --retry 2 --max-time 60 "$mbase/mbedtls-3.6.2-sha256sum.txt" -o "$root/mbedtls.sha"
expected="$(tr -d '[:space:]' < "$root/mbedtls.sha")"
[[ "$expected" =~ ^[0-9a-fA-F]{64}$ ]]
printf '%s  %s\n' "$expected" "$root/mbedtls.tar.bz2" | sha256sum --check --strict
printf '%s  mbedtls-3.6.2.tar.bz2\n' "$expected" >> "$out/SOURCE-REVISIONS.txt"
mkdir -p "$build/deps/mbedtls"
tar --extract --bzip2 --file="$root/mbedtls.tar.bz2" --directory="$build/deps/mbedtls" --strip-components=1 --no-same-owner --no-same-permissions

sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Android SDK required}}"
test -f "$sdk/ndk/27.2.12479018/source.properties"
ln -s "$sdk" "$build/sdk/android-sdk-linux"
ln -s "$sdk/ndk/27.2.12479018" "$build/sdk/android-ndk-r27c"
export cores=2
(cd "$build" && ./buildall.sh --arch arm64 ffmpeg) 2>&1 | tee "$out/FFMPEG-BUILD.log"
config="$build/deps/ffmpeg/_build-arm64/config.h"
test -s "$config"
grep -E '^#define (CONFIG_(GPL|VERSION3|MEDIACODEC|JNI|MBEDTLS|LIBDAV1D|LIBXML2)|FFMPEG_CONFIGURATION)' "$config" > "$out/FFMPEG-CONFIGURATION.txt"
for flag in GPL VERSION3 MEDIACODEC JNI MBEDTLS LIBDAV1D LIBXML2; do
    grep -Eq "^#define CONFIG_$flag 1$" "$config"
done
prefix="$build/prefix/arm64/lib"
toolchain="$sdk/ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin"
test -s "$prefix/libavcodec.so"
test -s "$prefix/libavutil.so"
test -s "$prefix/libavformat.so"
find "$prefix" -maxdepth 1 -type f -name '*.so*' -print0 | sort -z | xargs -0 -r sha256sum | sed "s|$prefix/||g" > "$out/FFMPEG-LIBRARY-SHA256SUMS.txt"
test -s "$out/FFMPEG-LIBRARY-SHA256SUMS.txt"
"$toolchain/llvm-readelf" -h "$prefix/libavcodec.so" > "$out/FFMPEG-ELF.txt"
grep -q 'AArch64' "$out/FFMPEG-ELF.txt"
printf 'ARM64 source compile completed. Not an AAR, MPV/FFmpeg-kit integration test, or release approval.\n' > "$out/RESULT.txt"

# Local staging for the isolated integration job; never publish these binaries.
if [ "$#" -eq 2 ]; then
    stage="$(realpath -m "$2")"
    mkdir -p "$stage"
    for name in libavcodec.so libavdevice.so libavfilter.so libavformat.so libavutil.so libpostproc.so libswresample.so libswscale.so libxml2.so; do
        test -s "$prefix/$name"
        cp -L "$prefix/$name" "$stage/$name"
    done
fi
