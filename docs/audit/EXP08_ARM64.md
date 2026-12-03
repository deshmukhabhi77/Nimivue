# Experiment 08 — actual APK inspection

Date: 3 December 2026. Source commit: af4f0284e77ff8710d9a4b3f956d089299d7a798.

## Evidence

- [Successful optimized beta workflow](https://github.com/deshmukhabhi77/aniyomi-lab/actions/runs/47077725520); ARM64 artifact ID 15706166455 (expires 17 December 2026).
- [CI formatting, build and unit tests passed](https://github.com/deshmukhabhi77/aniyomi-lab/actions/runs/47077725394).
- Downloaded ZIP: 42,810,761 bytes. Extracted nimivue-arm64-v8a-beta.apk: 83,329,826 bytes.
- Independently computed APK SHA-256: 1e085edc7ec38bc0ae7ea1f4165245327524dbcc0915d8e859e8119456ad2418; matches SHA256SUMS.txt.
- All 23 ARM64 native entries independently hashed; 23/23 match NATIVE-LIBRARIES.tsv.
- SIGNING.txt records temporary signing and certificate SHA-256 182e4ee51f8beaa4540d5c9551cdf6b517777590ba594d67081a25f7f511768e. CI apksigner verification passed. Local audit did not rerun apksigner.
- Embedded assets include Apache-2.0, GPL-3.0, LGPL-3.0 wrapper, MIT wrapper and NOTICE texts.
- DEPENDENCIES.txt resolves com.github.aniyomiorg:aniyomi-mpv-lib:1.18.n, com.github.jmir1:ffmpeg-kit:1.18 and io.github.secozzi:torrserver:0.1.1. No FAILED markers were observed in the dependency report.

## Binary-specific findings

| Native entry | SHA-256 | Finding |
|---|---|---|
| lib/arm64-v8a/libavcodec.so | 964d01180cb02984e7831d92f8e3c13e2f7d2edf0efad988000c9b282a4a77f8 | Embedded "libavcodec license: GPL version 3 or later" |
| lib/arm64-v8a/libavutil.so | 70b36eba85bdd92847b42b01ceffa7d13c6f8a7c56c94ba67b3c521f7162c0c3 | Embedded GPL version 3 or later; FFmpeg version n7.1 |
| lib/arm64-v8a/libmpv.so | f65ee5f5dbe1213d1cbf0e1c2d8778bd2e1aecb6172de2c8b89bbe5f18bb3291 | Exact corresponding source/configuration still to establish |
| lib/arm64-v8a/libffmpegkit.so | f51477d37e278c9d57a91ef0f7b7ff7ae32bf74c83dbc692977865fbfd8b1938 | Embedded GPL text and matching FFmpeg configuration |
| lib/arm64-v8a/libtorrserver.so | 5aeb25583d20171ac32025313018b59e04035c040a43841b3fd5a289e1a137f7 | Go build metadata includes modified source tree |

FFmpeg configure evidence includes --target-os=android, --arch=aarch64, --enable-shared, --enable-gpl, --enable-version3, --enable-jni, --enable-mediacodec, --enable-mbedtls, --enable-libdav1d, --enable-libxml2. It also references a build path containing ffmpeg-kit/aniyomi-mpv-lib/buildscripts. This is embedded string evidence, not a reproducible source/build archive.

TorrServer Go metadata: go1.26.4; path server/bridge; module server (devel); -buildmode=c-shared; -tags=nosqlite,nomsgpack; GOOS=android; GOARCH=arm64; vcs.revision=0b03be8e9cbd6330a5f75397d8856efc1bd35376; vcs.time=2026-08-26T10:54:33Z; vcs.modified=true. Exact source for the modified tree and its transitive modules remains to be recovered.

## Review limitations and next actions

Only the downloaded ARM64 beta was independently inspected; the build report also lists other ABI hashes, but those APK bytes were not independently checked during this review. No native library was executed. Embedded strings and module metadata are evidence, not a substitute for matching exact source archives and complete license/security review. The production variant must be checked separately.

Before distributing the stable APK: recover exact corresponding sources, changes and build materials for all applicable GPL/LGPL components, validate combined-work licensing with qualified advice, review all remaining dependency licenses and vulnerabilities, and complete the other release gates. See [FFmpeg legal guidance](https://ffmpeg.org/legal.html), [GPLv3](https://www.gnu.org/licenses/gpl-3.0.en.html) and [upstream TorrServer](https://github.com/YouROK/TorrServer). No final clearance is claimed.
