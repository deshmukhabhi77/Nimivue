#!/usr/bin/env python3
"""Read-only 17.9.3: retain exact x86 candidates, trace ARM memmove, try pinned LLVM source."""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

from nimivue_17_9_runtime_trial import BASE, TRIPLES, compare, run, sha, sym
from nimivue_17_9_2_api_trial import EXPECTED_STOCK, full_inventory, api_symbol_review

LLVM_COMMIT = "d8003a456d14a3deb8054cdaa529ffbf02d9b262"
LLVM_URL = "https://android.googlesource.com/toolchain/llvm-project"
TRIAL_COMMIT = "8b050e2e8f01c4f31898bb3d8c0e49ea67d8d8df"
X86 = {
    "api21-gc": "d3243e97e8eac674026736ced6ee6707fe740fe2b54538c3f8f717b7c538d94f",
    "api22-gc": "03ed0389f29500e86a5769f0515697b414565bdb26721a449ee2bb89329b960e",
}
ARM_CONTROL = "d9aa4928b268bd82b67d57272ea007a33c7d2f464f8a99d6cfd71f3ed5376e1b"

def logged(cmd, path, timeout=900, cwd=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        f.write("COMMAND: " + " ".join(map(str, cmd)) + "\n")
        f.flush()
        try:
            result = subprocess.run([str(v) for v in cmd], cwd=cwd, stdout=f, stderr=subprocess.STDOUT,
                                    timeout=timeout, check=False)
            return result.returncode == 0
        except (subprocess.TimeoutExpired, OSError) as e:
            f.write("\n" + str(e) + "\n")
            return False

def extract_baseline(baseline, abi, dest, tool):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(baseline / f"nimivue-{abi}-beta.apk") as z:
        for name in z.namelist():
            if name.startswith(f"lib/{abi}/") and name.endswith(".so"):
                (dest / name.split("/")[-1]).write_bytes(z.read(name))
    old = dest / "libc++_shared.so"
    defs = sym(tool, old, "--defined-only")
    imports = set()
    for sibling in dest.glob("*.so"):
        if sibling != old:
            imports.update(sym(tool, sibling, "--undefined-only"))
    return old, imports & defs.keys()

def arm_link(tool, sdk, archive_paths, old, required, out, method, flags, app_min):
    case = out / method
    case.mkdir(exist_ok=True)
    candidate = case / "libc++_shared.so"
    cmd = [tool / "armv7a-linux-androideabi21-clang++", "-shared", "-nostdlib++",
           "-Wl,-soname,libc++_shared.so,-z,max-page-size=16384,-z,common-page-size=16384,--no-undefined",
           "-Wl,--gc-sections", *flags, "-Wl,--trace-symbol=memmove", f"-Wl,-Map,{case/'link.map'},--cref",
           "-Wl,--whole-archive", *archive_paths, "-Wl,--no-whole-archive", "-Wl,--as-needed",
           "-ldl", "-lm", "-latomic", "-o", candidate]
    row = {"abi": "armeabi-v7a", "method": method, "command": [str(x) for x in cmd],
           "archive_sha256": {str(p): sha(p.read_bytes()) for p in archive_paths}}
    if not logged(cmd, case / "link.log", timeout=240):
        row.update(status="link_trial_failed", static_gate_passed=False)
        return row
    check = compare(tool, old, candidate, "armeabi-v7a", required)
    row.update(check)
    row["matches_previous_closest_candidate"] = check["candidate"]["sha256"] == ARM_CONTROL
    row["additional_import_platform_review"] = api_symbol_review(tool, sdk, app_min, check["extra_imports"], check["candidate"]["needed"])
    (case / "candidate-elf.txt").write_text(run([tool / "llvm-readelf", "-h", "-l", "-d", "-V", "-r", candidate]))
    if check["static_gate_passed"]:
        stage = out / "static-candidates" / "armeabi-v7a" / method
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidate, stage / "libc++_shared.so")
    candidate.unlink()
    return row

def source_trial(ndk, tool, sdk, old, required, scratch, out, app_min):
    source = scratch / "llvm-project"
    build = scratch / "llvm-build"
    source.mkdir(parents=True, exist_ok=True)
    logs = out / "source-build-evidence"
    logs.mkdir(exist_ok=True)
    result = {"source_url": LLVM_URL, "compiler_reported_commit": LLVM_COMMIT,
              "status": "source_trial_not_started", "original_build_recipe_reconstructed": False}
    steps = [
        ("init", ["git", "-C", source, "init"]),
        ("remote", ["git", "-C", source, "remote", "add", "origin", LLVM_URL]),
        ("sparse-init", ["git", "-C", source, "sparse-checkout", "init", "--cone"]),
        ("sparse-set", ["git", "-C", source, "sparse-checkout", "set", "runtimes", "libcxx", "libcxxabi", "libunwind", "cmake", "llvm/cmake", "llvm/include"]),
        ("fetch", ["git", "-C", source, "fetch", "--depth=1", "--filter=blob:none", "origin", LLVM_COMMIT]),
        ("checkout", ["git", "-C", source, "checkout", "--detach", "FETCH_HEAD"]),
    ]
    for name, cmd in steps:
        if not logged(cmd, logs / f"{name}.log", timeout=900 if name in {"fetch", "checkout"} else 120):
            result["status"] = "source_fetch_incomplete"
            result["failed_step"] = name
            return result, None
    actual = run(["git", "-C", source, "rev-parse", "HEAD"]).strip()
    assert actual == LLVM_COMMIT, actual
    result["verified_commit"] = actual
    (logs / "SOURCE-COMMIT.txt").write_text(actual + "\n")
    for family in ("libcxx", "libcxxabi", "libunwind"):
        for file in ("LICENSE.TXT", "LICENSE", "NOTICE"):
            p = source / family / file
            if p.is_file():
                shutil.copyfile(p, logs / f"{family}-{file}")
    config = [ "cmake", "-S", source / "runtimes", "-B", build, "-G", "Ninja",
        f"-DCMAKE_TOOLCHAIN_FILE={ndk/'build/cmake/android.toolchain.cmake'}",
        "-DANDROID_ABI=armeabi-v7a", "-DANDROID_PLATFORM=android-21", "-DANDROID_STL=none",
        "-DANDROID_ARM_MODE=arm", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_POSITION_INDEPENDENT_CODE=ON",
        "-DLLVM_ENABLE_RUNTIMES=libcxx;libcxxabi", "-DLIBCXX_ABI_NAMESPACE=__ndk1",
        "-DLIBCXX_ABI_VERSION=1", "-DLIBCXX_CXX_ABI=libcxxabi", "-DLIBCXX_ENABLE_SHARED=OFF",
        "-DLIBCXX_ENABLE_STATIC=ON", "-DLIBCXX_ENABLE_STATIC_ABI_LIBRARY=OFF",
        "-DLIBCXXABI_ENABLE_SHARED=OFF", "-DLIBCXXABI_ENABLE_STATIC=ON", "-DLIBCXXABI_USE_LLVM_UNWINDER=OFF",
        "-DLIBCXX_INCLUDE_TESTS=OFF", "-DLIBCXX_INCLUDE_BENCHMARKS=OFF", "-DLIBCXX_INCLUDE_DOCS=OFF",
        "-DLIBCXXABI_INCLUDE_TESTS=OFF", "-DLLVM_INCLUDE_TESTS=OFF" ]
    if not logged(config, logs / "configure.log", timeout=600):
        result["status"] = "source_configure_failed"
        return result, None
    shutil.copyfile(build / "CMakeCache.txt", logs / "CMakeCache.txt")
    if not logged(["cmake", "--build", build, "--parallel", "2"], logs / "build.log", timeout=1500):
        result["status"] = "source_compile_failed"
        return result, None
    static = sorted(p for p in build.rglob("libc++.a") if p.is_file())
    abi = sorted(p for p in build.rglob("libc++abi.a") if p.is_file())
    if len(static) != 1 or len(abi) != 1:
        result.update(status="source_archives_not_unambiguous", found=[str(x) for x in static + abi])
        return result, None
    result["status"] = "source_archives_built"
    result["archive_sha256"] = {p.name: sha(p.read_bytes()) for p in static + abi}
    # Keep license and pinned source materials if the rebuild actually produced archives.
    archive = logs / "llvm-runtime-source.tar.gz"
    if logged(["git", "-C", source, "archive", "--format=tar.gz", f"--output={archive}", actual,
               "libcxx", "libcxxabi", "libunwind", "cmake", "runtimes", "llvm/cmake"], logs / "archive.log", timeout=300):
        result["source_archive_sha256"] = sha(archive.read_bytes())
    row = arm_link(tool, sdk, static + abi, old, required, out, "source-built-api21-gc", [], app_min)
    return result, row

def main(baseline, ndk, prior, out, scratch, app_min):
    assert app_min == 26
    out.mkdir(parents=True, exist_ok=True)
    scratch.mkdir(parents=True, exist_ok=True)
    inv = json.loads((baseline / "PACKAGED-NATIVE-REVIEW.json").read_text())
    verified = full_inventory(baseline, inv)
    prev = json.loads((prior / "trial/API-IMPORT-ALIGNMENT-TRIAL.json").read_text())
    assert prev["baseline"] == BASE and prev["trials_count"] == 24 and prev["static_candidate_count"] == 2
    assert prev["static_gate_unchanged"] and prev["integrated_count"] == 0 and not prev["publication_approved"]
    properties = (ndk / "source.properties").read_text()
    assert "Pkg.Revision = 27.2.12479018" in properties
    tool = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    sysroot = tool.parent / "sysroot/usr/lib"
    clang = run([tool / "clang++", "--version"])
    assert LLVM_COMMIT in clang, "SDK compiler revision changed"
    (out / "CLANG-VERSION.txt").write_text(clang)
    (out / "NDK-SOURCE-PROPERTIES.txt").write_text(properties)
    for p in sorted(ndk.iterdir()):
        if p.is_file() and any(x in p.name.lower() for x in ("notice", "license", "copying")):
            shutil.copyfile(p, out / p.name)
    xold, xrequired = extract_baseline(baseline, "x86", scratch / "x86-baseline", tool)
    assert sha(xold.read_bytes()) == EXPECTED_STOCK["x86"]
    rows = []
    for case, digest in X86.items():
        previous = next(r for r in prev["rows"] if r["abi"] == "x86" and r["case"] == case)
        assert previous["static_gate_passed"] and previous["candidate"]["sha256"] == digest
        path = prior / "trial/static-candidates/x86" / case / "libc++_shared.so"
        assert sha(path.read_bytes()) == digest
        check = compare(tool, xold, path, "x86", xrequired)
        assert check["static_gate_passed"] and check["candidate"]["sha256"] == digest
        dest = out / "static-candidates/x86" / case
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest / path.name)
        rows.append(dict(check, abi="x86", method=case, exact_prior_candidate_reused=True))
    old, required = extract_baseline(baseline, "armeabi-v7a", scratch / "arm-baseline", tool)
    sdk = sysroot / TRIPLES["armeabi-v7a"][0]
    assert sha(old.read_bytes()) == sha((sdk / "libc++_shared.so").read_bytes()) == EXPECTED_STOCK["armeabi-v7a"]
    prev_arm = next(r for r in prev["rows"] if r["abi"] == "armeabi-v7a" and r["case"] == "api21-gc")
    assert prev_arm["candidate"]["sha256"] == ARM_CONTROL and prev_arm["extra_imports"] == ["memmove@LIBC"]
    archives = [sdk / "libc++_static.a", sdk / "libc++abi.a"]
    for a in archives:
        contents = run([tool / "llvm-nm", "--print-file-name", "--undefined-only", a])
        (out / f"{a.name}-memmove-references.txt").write_text("\n".join(l for l in contents.splitlines() if re.search(r"\bmemmove\b", l)) + "\n")
    rows.append(arm_link(tool, sdk, archives, old, required, out, "sdk-api21-gc-trace", [], app_min))
    rows.append(arm_link(tool, sdk, archives, old, required, out, "sdk-api21-gc-icf-safe", ["-Wl,--icf=safe,-O2"], app_min))
    src, trial = source_trial(ndk, tool, sdk, old, required, scratch, out, app_min)
    if trial:
        rows.append(trial)
    result = {"baseline": BASE, "previous_trial_commit": TRIAL_COMMIT, "ndk": properties, "app_min_sdk_unchanged": app_min,
              "baseline_native_entries_verified": verified, "baseline_remaining_findings": 2,
              "exact_x86_candidates_retained": len(X86), "arm_static_candidate_count": sum(r["static_gate_passed"] for r in rows if r["abi"] == "armeabi-v7a"),
              "static_gate_unchanged": True, "integrated_count": 0, "publication_approved": False,
              "source_trial": src, "rows": rows, "open_gates": ["Exact corresponding-source and licensing review",
                  "32-bit runtime and physical-device tests", "APK integration, regression and controlled OTA/data preservation",
                  "Native dependency security review and separate release approval"]}
    (out / "ARMV7-SOURCE-TRIAL.json").write_text(json.dumps(result, indent=2) + "\n")
    for r in rows:
        print(r["abi"], r["method"], r["status"], "extra imports", r.get("extra_imports"))
    print("Source trial:", src["status"], "; no APK changes or publication")

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4]), pathlib.Path(sys.argv[5]), int(sys.argv[6]))
