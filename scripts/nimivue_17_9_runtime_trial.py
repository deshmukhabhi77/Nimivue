#!/usr/bin/env python3
"""Experiment 17.9: read-only SDK C++ runtime compatibility trials; no APK integration."""
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

from nimivue_16_1_audit import ABIS, elf

BASE = "9b0403509894fee6c6c610611b18932809c92704"
OWNER = "com.github.jmir1:ffmpeg-kit:1.18"
TARGETS = {"lib/armeabi-v7a/libc++_shared.so", "lib/x86/libc++_shared.so"}
TRIPLES = {"armeabi-v7a": ("arm-linux-androideabi", "armv7a-linux-androideabi"), "x86": ("i686-linux-android", "i686-linux-android")}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def run(args):
    return subprocess.run([str(a) for a in args], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True, timeout=180).stdout

def sym(tool, path, mode):
    raw = run([tool / "llvm-nm", "--dynamic", mode, "--format=posix", path])
    return {x.split()[0]: x.split()[1] for x in raw.splitlines() if len(x.split()) >= 2}

def tags(tool, path, tag):
    return sorted(re.findall(r"\(" + tag + r"\).*?\[([^\]]+)\]", run([tool / "llvm-readelf", "-d", path])))

def inspect(tool, path, abi):
    b = path.read_bytes()
    loads = elf(b, abi)
    return {"sha256": sha(b), "bytes": len(b), "segments": loads,
            "alignment_16k_passed": all(s["alignment_16k_passed"] for s in loads),
            "writable_executable": any(s["writable_executable"] for s in loads),
            "soname": tags(tool, path, "SONAME"), "needed": tags(tool, path, "NEEDED")}

def compare(tool, old, new, abi, required):
    a, b = inspect(tool, old, abi), inspect(tool, new, abi)
    d0, d1 = sym(tool, old, "--defined-only"), sym(tool, new, "--defined-only")
    i0, i1 = sym(tool, old, "--undefined-only"), sym(tool, new, "--undefined-only")
    missing = sorted(d0.keys() - d1.keys())
    required_missing = sorted(required - d1.keys())
    changed = sorted(n for n in d0.keys() & d1.keys() if d0[n] != d1[n])
    extra_imports = sorted(i1.keys() - i0.keys())
    changed_imports = sorted(n for n in i0.keys() & i1.keys() if i0[n] != i1[n])
    extra_needed = sorted(set(b["needed"]) - set(a["needed"]))
    static_pass = (b["alignment_16k_passed"] and not b["writable_executable"] and not missing
                   and not required_missing and not changed and not extra_imports and not changed_imports
                   and not extra_needed and a["soname"] == b["soname"] == ["libc++_shared.so"])
    return {"baseline": a, "candidate": b, "old_export_count": len(d0), "candidate_export_count": len(d1),
            "required_export_count": len(required), "missing_exports": missing, "missing_consumer_exports": required_missing,
            "changed_export_kinds": changed, "extra_imports": extra_imports, "changed_import_kinds": changed_imports,
            "extra_needed": extra_needed, "static_gate_passed": static_pass,
            "status": "static_candidate_only" if static_pass else "rejected_at_static_gate"}

def main(baseline, ndk, out, minsdk):
    out.mkdir(parents=True, exist_ok=True)
    report = json.loads((baseline / "PACKAGED-NATIVE-REVIEW.json").read_text())
    assert report["experiment_commit"] == BASE and report["remaining_findings"] == 2
    assert report["publication_approved"] is False and set(report["remaining_by_dependency"][OWNER]) == TARGETS
    assert {e for entries in report["remaining_by_dependency"].values() for e in entries} == TARGETS
    inventory = {(r["apk"], r["entry"]): r for r in report["native_inventory"]}
    observed = set()
    for abi in (*ABIS, "universal"):
        apk = baseline / f"nimivue-{abi}-beta.apk"
        assert 0 < apk.stat().st_size <= 300 * 1024 * 1024
        with zipfile.ZipFile(apk) as z:
            assert len(z.namelist()) == len(set(z.namelist()))
            for name in z.namelist():
                if not name.startswith("lib/") or not name.endswith(".so"):
                    continue
                data = z.read(name)
                item = inventory[(apk.name, name)]
                assert sha(data) == item["sha256"]
                segs = elf(data, name.split("/")[1])
                failed = not all(s["alignment_16k_passed"] and not s["writable_executable"] for s in segs)
                assert failed == (name in TARGETS), (apk.name, name)
                observed.add((apk.name, name))
    assert observed == set(inventory) and len(observed) == 184
    tool = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    sysroot = tool.parent / "sysroot/usr/lib"
    shutil.copyfile(ndk / "source.properties", out / "NDK-SOURCE-PROPERTIES.txt")
    (out / "CLANG-VERSION.txt").write_text(run([tool / "clang++", "--version"]))
    notices = []
    for p in sorted(ndk.iterdir()):
        if p.is_file() and any(x in p.name.lower() for x in ("notice", "license", "copying")):
            shutil.copyfile(p, out / p.name)
            notices.append({"name": p.name, "sha256": sha(p.read_bytes())})
    rows = []
    for abi, (triple, target) in TRIPLES.items():
        entry = f"lib/{abi}/libc++_shared.so"
        work = out / abi
        work.mkdir(exist_ok=True)
        old_dir = work / "baseline-native"
        old_dir.mkdir(exist_ok=True)
        with zipfile.ZipFile(baseline / f"nimivue-{abi}-beta.apk") as z:
            for name in z.namelist():
                if name.startswith(f"lib/{abi}/") and name.endswith(".so"):
                    (old_dir / name.split("/")[-1]).write_bytes(z.read(name))
        old = old_dir / "libc++_shared.so"
        defs = sym(tool, old, "--defined-only")
        consumers = set()
        for sibling in old_dir.glob("*.so"):
            if sibling != old:
                consumers.update(sym(tool, sibling, "--undefined-only"))
        required = consumers & defs.keys()
        sdk = sysroot / triple
        stock = sdk / "libc++_shared.so"
        static = sdk / "libc++_static.a"
        abi_archive = sdk / "libc++abi.a"
        variants = []
        if stock.is_file():
            variants.append(("sdk_shared", stock, [], ""))
        else:
            rows.append({"abi": abi, "method": "sdk_shared", "status": "missing_sdk_library", "static_gate_passed": False})
        if static.is_file():
            groups = [("relink_static", [static])]
            if abi_archive.is_file():
                groups.append(("relink_static_with_abi", [static, abi_archive]))
            for method, archives in groups:
                dest = work / method / "libc++_shared.so"
                dest.parent.mkdir(exist_ok=True)
                cmd = [tool / f"{target}{minsdk}-clang++", "-shared", "-nostdlib++",
                       "-Wl,-soname,libc++_shared.so,-z,max-page-size=16384,-z,common-page-size=16384,--no-undefined",
                       "-Wl,--whole-archive", *archives, "-Wl,--no-whole-archive", "-Wl,--as-needed",
                       "-ldl", "-lm", "-latomic", "-o", dest]
                inputs = [{"name": str(a.relative_to(ndk)), "sha256": sha(a.read_bytes())} for a in archives]
                try:
                    log = run(cmd)
                    variants.append((method, dest, inputs, log))
                except subprocess.CalledProcessError as e:
                    (work / f"{method}.log").write_text(e.stdout or "")
                    rows.append({"abi": abi, "method": method, "status": "link_trial_failed", "static_gate_passed": False,
                                 "inputs": inputs, "command": [str(x) for x in cmd]})
                else:
                    (work / f"{method}.command.txt").write_text(" ".join(map(str, cmd)) + "\n")
        for method, candidate, inputs, log in variants:
            row = compare(tool, old, candidate, abi, required)
            row.update(abi=abi, method=method, input_archives=inputs,
                       exact_stock_match=(sha(stock.read_bytes()) == sha(old.read_bytes())) if stock.is_file() else False)
            (work / f"{method}.log").write_text(log)
            for label, path in (("baseline", old), (method, candidate)):
                (work / f"{label}-elf.txt").write_text(run([tool / "llvm-readelf", "-h", "-l", "-d", "-V", path]))
            if row["static_gate_passed"]:
                staged = out / "static-candidates" / abi / method
                staged.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(candidate, staged / "libc++_shared.so")
            rows.append(row)
        # Keep only evidence and candidates that cleared the static gate.
        shutil.rmtree(old_dir)
        for folder in work.glob("relink_*"):
            if folder.is_dir():
                shutil.rmtree(folder)
    result = {"baseline": BASE, "ndk": (ndk / "source.properties").read_text(), "min_sdk": minsdk,
              "baseline_native_entries_verified": len(observed), "baseline_remaining_findings": 2,
              "integrated_count": 0, "static_candidate_count": sum(r["static_gate_passed"] for r in rows),
              "rows": rows, "sdk_notice_files": notices, "publication_approved": False,
              "status": "static_trial_only", "open_gates": [
                  "Source provenance and complete corresponding-source/license/relinking review",
                  "Actual 32-bit Android runtime and physical-device verification",
                  "Regression and controlled OTA/data preservation against any integrated candidate",
                  "Native dependency security review; independent release approval required"]}
    (out / "RUNTIME-ALIGNMENT-TRIAL.json").write_text(json.dumps(result, indent=2) + "\n")
    for r in rows:
        print(r["abi"], r["method"], r["status"])
    print("Static candidates:", result["static_candidate_count"], "; unchanged signed baseline; no publication")

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), int(sys.argv[4]))
