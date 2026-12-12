# Experiment 11.4.4 evidence index

Use the [results document](../../NIMIVUE_EXPERIMENT_11_4_4_RESULTS.md) for the
latest disposition and the exact tested commit. These directories retain
historical results as well as follow-up results; a successful individual
check does not approve an APK or override another failed gate.

| Location | Scope |
| --- | --- |
| JSON files directly in this directory | Initial local source, layout and QuickJS runtime investigations before run 5. In particular, the initial host report's generic success field describes its behavioral assertions, not JNI diagnostic cleanliness. |
| `build-5/` | SHA-256-verified artifacts from Actions run 48995341603 at commit `90c65b377afc631a8407e19af90591a335cf302c`. QuickJS had 52 passing assertions and 22 JNI warnings; image configuration failed. |
| `image-android/` | Complete local Android image build after the CMake path repair, with negative control, exact function/source scope, logs, ABI report and missing-export classification. Compilation passes; the original-export and advisory gates remain blocked. |
| `quickjs-jni/` | Final local JNI follow-up: 52 original plus 65 added assertions, zero JNI warnings, guarded source/patch identity, and preservation of all 393 original ARM64 exports. Legacy bytecode and device validation remain separate. |
| `build-6/` | SHA-256-verified reports from completed Actions run 48997225576 at commit `3d83d7fa8f6db09678ea31afc690063a90b18a15`. All five native compilations pass. SQLite passes all isolated gates; the other four components retain their documented blockers. Includes exact job results, artifact manifest and preservation scope. |

Raw source findings are retained. An empty commit-only source query is not
complete security clearance. Local shared-library hashes identify the tested
builds; differences from CI hashes can follow from build paths and toolchain
details and require comparison at the recorded source/ABI level. Neither
local reports nor CI evidence contain a stable release approval.
