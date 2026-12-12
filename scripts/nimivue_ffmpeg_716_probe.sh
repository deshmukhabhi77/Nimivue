#!/usr/bin/env bash
# Isolated ARM64 source-build feasibility probe. Never installs or publishes an APK.
set -euo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export GIT_TERMINAL_PROMPT=0
root="$(mktemp -d "$RUNNER_TEMP/nimivue-ffmpeg.XXXXXXXX")"
out="$(realpath -m "$1")"
mkdir -p "$out"
source "$script_dir/nimivue_temp_cleanup.sh"
trap 'nimivue_cleanup_on_exit "$?" "$root" "$RUNNER_TEMP" nimivue-ffmpeg' EXIT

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
checkout_exact https://github.com/videolan/dav1d.git 6c7bee685677fd997a431302be4fea8ea4017606 "$build/deps/dav1d"
xml_version=2.13.9
xml_pin=04af2cabb9f859c198b8a553c028a87481199410
if [ "${NIMIVUE_LIBXML2_MODERN:-0}" = 1 ]; then
    xml_version=2.15.4
    xml_pin=96498992efa48d52b0e8b83058bd88dbdaf153c1
fi
checkout_exact https://github.com/GNOME/libxml2.git "$xml_pin" "$build/deps/libxml2"
grep -Fxq '7.1.6' "$build/deps/ffmpeg/RELEASE"
python3 "$script_dir/nimivue_saf_compat.py" --self-test
python3 "$script_dir/nimivue_saf_compat.py" apply "$build/deps/ffmpeg"
git -C "$build/deps/ffmpeg" diff --check
git -C "$build/deps/ffmpeg" diff -- libavutil/file.c libavutil/file.h libavformat/file.c libavformat/protocols.c libavformat/Makefile > "$out/FFMPEG-SAF-COMPATIBILITY.patch"
test -s "$out/FFMPEG-SAF-COMPATIBILITY.patch"
printf '%s  %s\n' 0f1bfb5d9ca2711e723406b25f0aa6a0c1500826 https://github.com/jmir1/ffmpeg-kit.git >> "$out/SOURCE-REVISIONS.txt"
python3 "$script_dir/nimivue_native_backports.py" ffmpeg "$build/deps/ffmpeg"
git -C "$build/deps/ffmpeg" diff --check
git -C "$build/deps/ffmpeg" diff -- libavformat/hls.c > "$out/FFMPEG-HLS-COMPATIBILITY.patch"
test -s "$out/FFMPEG-HLS-COMPATIBILITY.patch"
# XPointer ranges/points were disabled by default in this source series.
python3 - "$build/scripts/libxml2.sh" "$xml_version" <<'PY'
import pathlib
import sys
p = pathlib.Path(sys.argv[1])
s = p.read_text()
old = "\t--without-iconv\n"
if s.count(old) != 1:
    raise SystemExit("Unexpected libxml2 configure recipe")
# 2.15 removed the legacy XPointer range/location configure switch.
# Keep the XPointer query feature explicitly enabled; do not claim the
# open-ended OSS-Fuzz record is cleared merely from a version change.
flag = "--with-xptr" if sys.argv[2] == "2.15.4" else "--without-xptr-locs"
p.write_text(s.replace(old, "\t--without-iconv \\\n\t" + flag + "\n", 1))
PY
git -C "$wrapper" diff -- buildscripts/scripts/libxml2.sh > "$out/LIBXML2-CONFIGURATION.patch"
git -C "$build/deps/libxml2" fetch --depth=2 origin bf3619c3282143fee564ca5ff0634559cce3923d
test "$(git -C "$build/deps/libxml2" diff-tree --no-commit-id --name-only -r bf3619c3282143fee564ca5ff0634559cce3923d)" = fuzz/api.c
git -C "$build/deps/libxml2" show --format=fuller --stat bf3619c3282143fee564ca5ff0634559cce3923d > "$out/LIBXML2-FUZZ-FIX-SCOPE.txt"
grep -Fxq 'v_ffmpeg=n7.1' "$build/include/depinfo.sh"
sed -i 's/^v_ffmpeg=n7\.1$/v_ffmpeg=n7.1.6/; s/^v_ci_ffmpeg=n7\.1$/v_ci_ffmpeg=n7.1.6/; s/^v_mbedtls=3\.6\.2$/v_mbedtls=3.6.8/' "$build/include/depinfo.sh"
grep -Fxq 'v_libxml2=2.13.5' "$build/include/depinfo.sh"
sed -i "s/^v_libxml2=2\\.13\\.5$/v_libxml2=$xml_version/" "$build/include/depinfo.sh"
grep -Fxq 'v_mbedtls=3.6.8' "$build/include/depinfo.sh"
grep -Fxq "v_libxml2=$xml_version" "$build/include/depinfo.sh"
git -C "$wrapper" diff -- buildscripts/include/depinfo.sh > "$out/FFMPEG-VERSION.patch"
test -s "$out/FFMPEG-VERSION.patch"
# Pin the official security release tarball digest from upstream release metadata.
mbase="https://github.com/Mbed-TLS/mbedtls/releases/download/mbedtls-3.6.8"
expected=bc54b818e87f49c0b3281dd85d24adaede0e63b4e822e3fbd49c005a38b9595b
python3 "$script_dir/nimivue_resilient_download.py" "$root/mbedtls.tar.bz2" "$expected" 5558127 "$mbase/mbedtls-3.6.8.tar.bz2"
test "$(stat -c %s "$root/mbedtls.tar.bz2")" = 5558127
printf '%s  %s\n' "$expected" "$root/mbedtls.tar.bz2" | sha256sum --check --strict
printf '%s  mbedtls-3.6.8.tar.bz2\n' "$expected" >> "$out/SOURCE-REVISIONS.txt"
printf '%s  %s\n' 82e69999f91126589a28b70dd75b69fbcabe2711 https://github.com/Mbed-TLS/mbedtls.git >> "$out/SOURCE-REVISIONS.txt"
mkdir -p "$build/deps/mbedtls"
tar --extract --bzip2 --file="$root/mbedtls.tar.bz2" --directory="$build/deps/mbedtls" --strip-components=1 --no-same-owner --no-same-permissions

sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Android SDK required}}"
test -f "$sdk/ndk/27.2.12479018/source.properties"
ln -s "$sdk" "$build/sdk/android-sdk-linux"
ln -s "$sdk/ndk/27.2.12479018" "$build/sdk/android-ndk-r27c"
export cores=2
target=ffmpeg
if [ "$(printenv NIMIVUE_BUILD_MPV || true)" = 1 ]; then
    # Isolated MPV feasibility build with pinned source inputs.
    checkout_exact https://github.com/mpv-player/mpv.git d82701962f99051a18d65c215b70d41ebadd9a22 "$build/deps/mpv"
    python3 "$script_dir/nimivue_native_backports.py" mpv "$build/deps/mpv"
    git -C "$build/deps/mpv" diff --check
    git -C "$build/deps/mpv" diff -- player/lua/ytdl_hook.lua player/loadfile.c > "$out/MPV-SECURITY-BACKPORTS.patch"
    test -s "$out/MPV-SECURITY-BACKPORTS.patch"
    checkout_exact https://github.com/libass/libass.git 4a05d8127f525943ebf45fdc6497c9e665947f0d "$build/deps/libass"
    checkout_exact https://github.com/haasn/libplacebo.git 1fd3c7bde7b943fe8985c893310b5269a09b46c5 "$build/deps/libplacebo"
    checkout_exact https://github.com/harfbuzz/harfbuzz.git ed51d202cfd0c29372d3ee056eb0dc715688a410 "$build/deps/harfbuzz"
    checkout_exact https://github.com/fribidi/fribidi.git 68162babff4f39c4e2dc164a5e825af93bda9983 "$build/deps/fribidi"
    checkout_exact https://github.com/adah1972/libunibreak.git 304585d8e2d63187507368d612c3d5fff1486368 "$build/deps/unibreak"
    checkout_exact https://github.com/freetype/freetype.git 37515cf56ba3349656049edbed89ffc6f6466f2d "$build/deps/freetype2"
    for dep in freetype2 libplacebo; do
        git -C "$build/deps/$dep" -c protocol.file.allow=never submodule update --init --recursive --depth 1
        git -C "$build/deps/$dep" submodule status --recursive > "$out/$dep-SUBMODULES.txt"
        if grep -Eq '^[-+U]' "$out/$dep-SUBMODULES.txt"; then
            echo "Submodule revision mismatch: $dep" >&2
            exit 1
        fi
    done
    (cd "$build/deps/unibreak" && autoreconf -fi)
    # Actual selected source pins supersede historical recipe version labels.
    sed -i 's/^v_harfbuzz=10\.1\.0$/v_harfbuzz=15.2.0/; s/^v_freetype=2-13-3$/v_freetype=2-15-0/' "$build/include/depinfo.sh"
    grep -Fxq 'v_harfbuzz=15.2.0' "$build/include/depinfo.sh"
    grep -Fxq 'v_freetype=2-15-0' "$build/include/depinfo.sh"
    git -C "$wrapper" diff -- buildscripts/include/depinfo.sh > "$out/MPV-DEPENDENCY-VERSIONS.patch"
    python3 "$script_dir/nimivue_resilient_download.py" "$root/lua.tar.gz" b9e2e4aad6789b3b63a056d442f7b39f0ecfca3ae0f1fc0ae4e9614401b69f4b 252651 https://www.lua.org/ftp/lua-5.2.4.tar.gz
    printf '%s  %s\n' b9e2e4aad6789b3b63a056d442f7b39f0ecfca3ae0f1fc0ae4e9614401b69f4b "$root/lua.tar.gz" | sha256sum --check --strict
    printf '%s  lua-5.2.4.tar.gz\n' b9e2e4aad6789b3b63a056d442f7b39f0ecfca3ae0f1fc0ae4e9614401b69f4b >> "$out/SOURCE-REVISIONS.txt"
    mkdir -p "$build/deps/lua"
    tar --extract --gzip --file="$root/lua.tar.gz" --directory="$build/deps/lua" --strip-components=1 --no-same-owner --no-same-permissions
    target=mpv
fi
(cd "$build" && ./buildall.sh --arch arm64 "$target") 2>&1 | tee "$out/FFMPEG-BUILD.log"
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
grep -Fxq '#define CONFIG_SAF_PROTOCOL 1' "$build/deps/ffmpeg/_build-arm64/config_components.h"
"$toolchain/llvm-nm" --dynamic --defined-only --format=posix "$prefix/libavutil.so" > "$out/SAF-EXPORTS.txt"
for symbol in av_get_saf_open av_get_saf_close av_set_saf_open av_set_saf_close; do
    grep -Eq "^$symbol@@?LIBAVUTIL_59[[:space:]]" "$out/SAF-EXPORTS.txt"
done
grep -Fq '&ff_saf_protocol' "$build/deps/ffmpeg/_build-arm64/libavformat/protocol_list.c"
test -s "$prefix/libavformat.so"
"$toolchain/aarch64-linux-android21-clang" -E -dM -x c -I"$build/prefix/arm64/include/libxml2" -include libxml/xmlversion.h /dev/null > "$out/LIBXML2-COMPILED-MACROS.txt"
if grep -Eq '^#define LIBXML_XPTR_LOCS_ENABLED' "$out/LIBXML2-COMPILED-MACROS.txt"; then
    echo "Unexpected XPointer range/location support" >&2
    exit 1
fi
if [ "$xml_version" = 2.15.4 ]; then
    grep -Eq '^#define LIBXML_XPTR_ENABLED' "$out/LIBXML2-COMPILED-MACROS.txt"
    grep -Eq '^#define LIBXML_DOTTED_VERSION "2\.15\.4"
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
    if [ "$(printenv NIMIVUE_BUILD_FFMPEGKIT_WRAPPERS || true)" = 1 ]; then
        python3 "$script_dir/nimivue_16k_candidates.py" ffmpeg-wrappers \
            "$build/deps/ffmpeg" "$build/deps/ffmpeg/_build-arm64" \
            "$build/prefix/arm64" "$root/kit-wrapper-work" "$out" \
            "$sdk/ndk/27.2.12479018" "$stage"
    fi
    if [ "$(printenv NIMIVUE_BUILD_MPV || true)" = 1 ]; then
        test -s "$prefix/libmpv.so"
        cp -L "$prefix/libmpv.so" "$stage/libmpv.so"
        "$toolchain/llvm-readelf" -h -d "$stage/libmpv.so" > "$out/MPV-ELF.txt"
        sha256sum "$stage/libmpv.so" | sed "s|$stage/||" > "$out/MPV-LIBRARY-SHA256.txt"
    fi
fi
 "$out/LIBXML2-COMPILED-MACROS.txt"
fi
printf 'libxml2 %s at %s; XPointer range/location support absent; upstream second finding fix modifies fuzz/api.c only. Raw source advisory and original XML ABI gates remain mandatory.\n' "$xml_version" "$xml_pin" > "$out/LIBXML2-APPLICABILITY.txt"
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
    if [ "$(printenv NIMIVUE_BUILD_FFMPEGKIT_WRAPPERS || true)" = 1 ]; then
        python3 "$script_dir/nimivue_16k_candidates.py" ffmpeg-wrappers \
            "$build/deps/ffmpeg" "$build/deps/ffmpeg/_build-arm64" \
            "$build/prefix/arm64" "$root/kit-wrapper-work" "$out" \
            "$sdk/ndk/27.2.12479018" "$stage"
    fi
    if [ "$(printenv NIMIVUE_BUILD_MPV || true)" = 1 ]; then
        test -s "$prefix/libmpv.so"
        cp -L "$prefix/libmpv.so" "$stage/libmpv.so"
        "$toolchain/llvm-readelf" -h -d "$stage/libmpv.so" > "$out/MPV-ELF.txt"
        sha256sum "$stage/libmpv.so" | sed "s|$stage/||" > "$out/MPV-LIBRARY-SHA256.txt"
    fi
fi
