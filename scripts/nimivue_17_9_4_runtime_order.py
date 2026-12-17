#!/usr/bin/env python3
"""17.9.4: read-only ARM runtime link ordering and corresponding-source recovery."""
import json
import pathlib
import shutil
import subprocess
import sys

from nimivue_17_9_runtime_trial import BASE, TRIPLES, compare, run, sha, sym
from nimivue_17_9_2_api_trial import EXPECTED_STOCK, full_inventory, api_symbol_review
from nimivue_17_9_3_arm_trial import LLVM_COMMIT, LLVM_URL, X86, extract_baseline, logged

TRIAL_COMMIT = "b84036b035636f63f1708edb2d00732157f2a174"

def source_archive(scratch, out):
    source = scratch / "llvm-project"
    source.mkdir(parents=True, exist_ok=True)
    logs = out / "source-archive-evidence"
    logs.mkdir(exist_ok=True)
    result = {"source_url": LLVM_URL, "compiler_reported_commit": LLVM_COMMIT,
              "original_build_recipe_reconstructed": False}
    paths = ["libcxx", "libcxxabi", "libunwind", "compiler-rt", "cmake", "runtimes", "llvm/cmake", "llvm/include"]
    steps = [
        ("init", ["git", "-C", source, "init"]),
        ("remote", ["git", "-C", source, "remote", "add", "origin", LLVM_URL]),
        ("sparse-init", ["git", "-C", source, "sparse-checkout", "init", "--cone"]),
        ("sparse-set", ["git", "-C", source, "sparse-checkout", "set", *paths]),
        ("fetch", ["git", "-C", source, "fetch", "--depth=1", "--filter=blob:none", "origin", LLVM_COMMIT]),
        ("checkout", ["git", "-C", source, "checkout", "--detach", "FETCH_HEAD"]),
    ]
    for name, cmd in steps:
        if not logged(cmd, logs / f"{name}.log", timeout=900 if name in {"fetch", "checkout"} else 120):
            return dict(result, status="source_fetch_incomplete", failed_step=name)
    actual = run(["git", "-C", source, "rev-parse", "HEAD"]).strip()
    assert actual == LLVM_COMMIT
    result["verified_commit"] = actual
    (logs / "SOURCE-COMMIT.txt").write_text(actual + "\n")
    for family in ("libcxx", "libcxxabi", "libunwind", "compiler-rt"):
        for file in ("LICENSE.TXT", "LICENSE", "NOTICE"):
            p = source / family / file
            if p.is_file():
                shutil.copyfile(p, logs / f"{family}-{file}")
    # git -C changes the working directory: use an absolute output path.
    archive = (logs / "llvm-runtime-source.tar.gz").resolve()
    if not logged(["git", "-C", source, "archive", "--format=tar.gz", f"--output={archive}", actual, *paths],
                  logs / "archive.log", timeout=480):
        return dict(result, status="source_archive_failed")
    assert archive.is_file() and archive.stat().st_size > 0
    result.update(status="source_archive_retained", archive_sha256=sha(archive.read_bytes()),
                  archive_bytes=archive.stat().st_size,
                  scope="Pinned compiler-reported source snapshot, not proof of exact historical NDK build recipe or full licensing clearance")
    (logs / "SOURCE-ARCHIVE-SHA256SUMS.txt").write_text(result["archive_sha256"]+"  "+archive.name+"\n")
    return result

def trial(tool, sdk, old, required, archives, builtins, unwind, out, api, method, app_min):
    case = out / f"api{api}-{method}"
    case.mkdir(exist_ok=True)
    candidate = case / "libc++_shared.so"
    compiler = tool / f"armv7a-linux-androideabi{api}-clang++"
    options = [compiler, "-shared", "-nostdlib++",
               "-Wl,-soname,libc++_shared.so,-z,max-page-size=16384,-z,common-page-size=16384,--no-undefined,--gc-sections",
               "-Wl,--trace-symbol=memmove,--trace-symbol=__aeabi_memmove",
               f"-Wl,-Map,{case/'link.map'},--cref"]
    libs = ["-Wl,--whole-archive", *archives, "-Wl,--no-whole-archive", "-Wl,--as-needed"]
    if method == "implicit-control":
        cmd = options + libs + ["-ldl", "-lm", "-latomic"]
    elif method == "libc-early":
        cmd = options + libs + ["-lc", "-ldl", "-lm", "-latomic"]
    elif method == "libc-early-retained":
        cmd = options + libs + ["-Wl,--no-as-needed", "-lc", "-Wl,--as-needed", "-ldl", "-lm", "-latomic"]
    elif method == "explicit-runtime-order":
        # Keep CRT entries, but explicitly select the authenticated SDK runtimes
        # and put Android's public system libs before compiler-rt archive resolution.
        cmd = options + ["-nodefaultlibs"] + libs + ["-lc", "-ldl", "-lm", "-latomic",
                         "-Wl,--start-group", unwind, builtins, "-Wl,--end-group", "-lc", "-ldl", "-lm"]
    elif method == "explicit-group":
        cmd = options + ["-nodefaultlibs"] + libs + ["-Wl,--start-group", "-lc", "-ldl", "-lm", "-latomic",
                         unwind, builtins, "-Wl,--end-group"]
    else:
        raise ValueError(method)
    cmd += ["-o", candidate]
    row = {"abi": "armeabi-v7a", "api": api, "method": method, "command": list(map(str, cmd))}
    logged([compiler, "-###", *cmd[1:]], case / "driver-expansion.log", timeout=60)
    if not logged(cmd, case / "link.log", timeout=240):
        row.update(status="link_trial_failed", static_gate_passed=False)
        return row
    check = compare(tool, old, candidate, "armeabi-v7a", required)
    row.update(check)
    row["additional_import_platform_review"] = api_symbol_review(
        tool, sdk, app_min, check["extra_imports"], check["candidate"]["needed"])
    (case / "candidate-symbols.txt").write_text(run([tool / "llvm-nm", "--dynamic", "--format=posix", candidate]))
    (case / "candidate-elf.txt").write_text(run([tool / "llvm-readelf", "-h", "-l", "-d", "-V", candidate]))
    if check["static_gate_passed"]:
        stage = out / "static-candidates" / "armeabi-v7a" / f"api{api}-{method}"
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidate, stage / "libc++_shared.so")
    candidate.unlink()
    return row

def main(baseline, ndk, prior, out, scratch, app_min):
    assert app_min == 26
    out.mkdir(parents=True, exist_ok=True)
    scratch.mkdir(parents=True, exist_ok=True)
    inv = json.loads((baseline / "PACKAGED-NATIVE-REVIEW.json").read_text())
    verified = full_inventory(baseline, inv)
    prev = json.loads((prior / "trial/ARMV7-SOURCE-TRIAL.json").read_text())
    assert prev["baseline"] == BASE and prev["exact_x86_candidates_retained"] == 2 and prev["arm_static_candidate_count"] == 0
    assert prev["static_gate_unchanged"] and prev["integrated_count"] == 0 and not prev["publication_approved"]
    assert prev["source_trial"]["verified_commit"] == LLVM_COMMIT
    trace = (prior / "trial/sdk-api21-gc-trace/link.log").read_text()
    assert "aeabi_memmove.S.o): reference to memmove" in trace
    properties = (ndk / "source.properties").read_text()
    assert "Pkg.Revision = 27.2.12479018" in properties
    tool = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    sysroot = tool.parent / "sysroot/usr/lib"
    clang = run([tool / "clang++", "--version"])
    assert LLVM_COMMIT in clang
    (out / "NDK-SOURCE-PROPERTIES.txt").write_text(properties)
    (out / "CLANG-VERSION.txt").write_text(clang)
    for p in sorted(ndk.iterdir()):
        if p.is_file() and any(x in p.name.lower() for x in ("notice", "license", "copying")):
            shutil.copyfile(p, out / p.name)
    xold, xrequired = extract_baseline(baseline, "x86", scratch / "x86-baseline", tool)
    assert sha(xold.read_bytes()) == EXPECTED_STOCK["x86"]
    rows = []
    for case, digest in X86.items():
        path = prior / "trial/static-candidates/x86" / case / "libc++_shared.so"
        assert sha(path.read_bytes()) == digest
        earlier = next(r for r in prev["rows"] if r["abi"] == "x86" and r["method"] == case)
        assert earlier["static_gate_passed"] and earlier["candidate"]["sha256"] == digest
        check = compare(tool, xold, path, "x86", xrequired)
        assert check["static_gate_passed"]
        dest = out / "static-candidates/x86" / case
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest / path.name)
        rows.append(dict(check, abi="x86", method=case, exact_prior_candidate_reused=True))
    old, required = extract_baseline(baseline, "armeabi-v7a", scratch / "arm-baseline", tool)
    sdk = sysroot / TRIPLES["armeabi-v7a"][0]
    assert sha(old.read_bytes()) == sha((sdk / "libc++_shared.so").read_bytes()) == EXPECTED_STOCK["armeabi-v7a"]
    archives = [sdk / "libc++_static.a", sdk / "libc++abi.a"]
    builtins = pathlib.Path(run([tool / "armv7a-linux-androideabi21-clang++", "--print-libgcc-file-name"]).strip()).resolve()
    assert builtins.is_file() and builtins.is_relative_to(ndk.resolve()) and builtins.name == "libclang_rt.builtins-arm-android.a"
    unwind = builtins.parent / "arm/libunwind.a"
    assert unwind.is_file()
    (out / "ARM-RUNTIME-ARCHIVE-HASHES.json").write_text(json.dumps({str(p.relative_to(ndk.resolve())):sha(p.read_bytes()) for p in [*(a.resolve() for a in archives), builtins, unwind]}, indent=2))
    (out / "ARM-BASELINE-DYNAMIC-SYMBOLS.txt").write_text(run([tool / "llvm-nm", "--dynamic", "--format=posix", old]))
    platform = {}
    for api in (21,22,26):
        libc = sdk / str(api) / "libc.so"
        defs = sym(tool, libc, "--defined-only")
        names = ["memmove", "__aeabi_memmove", "__aeabi_memmove4", "__aeabi_memmove8"]
        platform[str(api)] = {n: sorted(v for v in defs if v.split("@")[0] == n) for n in names}
    (out / "ARM-LIBC-PROVIDER-SYMBOLS.json").write_text(json.dumps(platform,indent=2))
    for api in (21,22):
        for method in ("implicit-control", "libc-early", "libc-early-retained", "explicit-runtime-order", "explicit-group"):
            r = trial(tool, sdk, old, required, archives, builtins, unwind, out, api, method, app_min)
            rows.append(r)
            print(r["abi"], api, method, r["status"], "additional imports:", r.get("extra_imports"), flush=True)
    source = source_archive(scratch, out)
    result = {"baseline": BASE, "previous_trial_commit": TRIAL_COMMIT, "ndk": properties,
              "baseline_native_entries_verified": verified, "baseline_remaining_findings": 2, "app_min_sdk_unchanged": app_min,
              "exact_x86_candidates_retained": len(X86), "arm_trials": 10,
              "arm_static_candidate_count": sum(r["static_gate_passed"] for r in rows if r["abi"] == "armeabi-v7a"),
              "platform_provider_review": platform, "static_gate_unchanged": True,
              "integrated_count": 0, "publication_approved": False, "source_archive": source, "rows": rows,
              "open_gates": ["Exact original recipe and corresponding-source/license review",
                             "32-bit emulator and physical-device runtime tests",
                             "APK integration, regression and controlled OTA/data preservation",
                             "Native security review and separate release approval"]}
    (out / "ARMV7-RUNTIME-ORDER-TRIAL.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Source archive:", source["status"], "; no APK changes or publication", flush=True)

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4]), pathlib.Path(sys.argv[5]), int(sys.argv[6]))
