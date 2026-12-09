# Experiment 11.3.2 — native source and security evidence (9 December 2026)

Status: OPEN. No production distribution clearance or signing approval.

## Baseline verification

CI #22 on 26bbeb0bbe764c1c6634b90b543f3cedab455bf2 passed. Independently downloaded preflight archive SHA-256 987ed6b2828e800ca577b8895310ac457b8cfd1acbb8ada12e85d3a9c5d66367 matches GitHub. OSV report covers 237 artifact rows and 234 unique Maven components, zero reported matches. Guava 33.7.2-android and Jsoup 1.23.2 fixes preserved. Three upstream AARs match the reviewed binary hashes; the native manifest remains unchanged (184 APK entries). See [CI #22 evidence](https://github.com/deshmukhabhi77/Nimivue/actions/runs/48279995270/artifacts/16272221630).

## Source investigation

- MPV 1.17.n release wrapper commit [484373b](https://github.com/aniyomiorg/aniyomi-mpv-lib/tree/484373b7cb772d43405c4312af1ad4f508f6dbd0). Its [dependency recipe](https://github.com/aniyomiorg/aniyomi-mpv-lib/blob/484373b7cb772d43405c4312af1ad4f508f6dbd0/buildscripts/include/depinfo.sh) pins MPV d82701962f99051a18d65c215b70d41ebadd9a22, FFmpeg n7.1, NDK r27c, mbedtls 3.6.2, libxml2 2.13.5, Lua 5.2.4, libunibreak 6.1, HarfBuzz 10.1.0, FriBidi 1.0.16 and FreeType 2.13.3. Its [download script](https://github.com/aniyomiorg/aniyomi-mpv-lib/blob/484373b7cb772d43405c4312af1ad4f508f6dbd0/buildscripts/include/download-deps.sh) clones dav1d, libass and libplacebo without pinning commit revisions. The recipe is useful but insufficient to prove the exact source of each shipped binary.
- FFmpeg-kit 1.18 source commit [0f1bfb5](https://github.com/jmir1/ffmpeg-kit/tree/0f1bfb5d9ca2711e723406b25f0aa6a0c1500826). The android.sh script clones MPV wrapper tag 1.18.n and builds FFmpeg using its build scripts; the annotated tag resolves to commit [da7c885](https://github.com/aniyomiorg/aniyomi-mpv-lib/tree/da7c885c18ae117ca27239c562ea7572fce3d4f5). The recipe still pins n7.1. The [official FFmpeg security list](https://ffmpeg.org/security.html) identifies multiple later fixes in 7.1.1 and 7.1.2. Exact backport coverage and all linked-library security need review. Do not change library versions blindly or remove features to bypass review.
- TorrServer 0.1.1: all four ABI reports contain Go 1.26.4, 56 dependency records, two replacement modules and vcs.modified=true. The embedded revision 0b03be8e9cbd6330a5f75397d8856efc1bd35376 was not found in the checked public YouROK/TorrServer or tsynik/TorrServer-1.x.fork repositories; the named Secozzi/torrserver repository was unavailable in the previous review. A modified checkout and bridge source are still required. Maven POM and sources.jar metadata discovery is now delegated to CI; even a source JAR may contain only Java/Kotlin wrappers. The actual replacements are tsynik/torrent v1.2.25 and tsynik/upnp v0.1.5, not the original requested anacrolix modules.

## New automated reports

AAR-NATIVE-LIBRARIES.tsv inventories native payloads within resolved runtime AAR/JAR files. NATIVE-ORIGINS.json compares actual APK entry hashes and sizes to resolved AAR/JAR entries; name-only and unmapped entries require separate review (may be transformed or project-built). GO-OSV-REPORT.json queries actual embedded Go versions, replacements and standard-library version across four ABIs using OSV batch queries. TORRSERVER-SOURCE-METADATA.json attempts to retrieve Maven source metadata, reports source-archive file listings without extracting or publishing source or binary bytes. A successful scan is evidence collection, not blanket security clearance. Go advisory matches must be reviewed even if the CI collection step succeeds. Existing Maven zero-match enforcement remains active.

## Release status

Native source and license review, native vulnerability assessment, privacy contact and production device testing remain open. Signing configuration was owner-reported complete but actual signing is untested. Keep release approval unset/false; do not create a production tag or publish. No application code or native dependencies were changed. Integrate only after review and repeat preflight on the exact candidate commit.
