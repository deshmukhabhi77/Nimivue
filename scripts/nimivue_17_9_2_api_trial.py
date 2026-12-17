#!/usr/bin/env python3
"""Read-only Experiment 17.9.2: compare pinned r27c relinks across API levels."""
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import zipfile

from nimivue_16_1_audit import ABIS, elf
from nimivue_17_9_runtime_trial import BASE, OWNER, TARGETS, TRIPLES, compare, run, sha, sym

EXPECTED_STOCK = {
    "armeabi-v7a": "4df8b2e81690dd1393a94f65c18b41e5b91494b10b21415823a94ab6bb81018a",
    "x86": "9eef90154d953ed3dc39abb4af5a8ca6fc76474c2f07e66e44c8fcbd60572f05",
}
PREVIOUS_RELINK = {
    "armeabi-v7a": "46f4f3b28790398036b782ef2c76a093fb9669b8846975d6b97148fa5b5987d4",
    "x86": "01db27a2f1a53a91c494f493dd4ed7bcfd2fe6df670f6478182baeba3eec3191",
}

def full_inventory(baseline, report):
    assert report["experiment_commit"] == BASE and report["publication_approved"] is False
    assert report["remaining_findings"] == 2
    assert set(report["remaining_by_dependency"][OWNER]) == TARGETS
    assert {entry for group in report["remaining_by_dependency"].values() for entry in group} == TARGETS
    inv = {(r["apk"], r["entry"]): r for r in report["native_inventory"]}
    actual = set()
    for abi in (*ABIS, "universal"):
        apk = baseline / f"nimivue-{abi}-beta.apk"
        assert 0 < apk.stat().st_size < 300 * 1024 * 1024
        with zipfile.ZipFile(apk) as z:
            assert len(z.namelist()) == len(set(z.namelist()))
            for n in z.namelist():
                if not n.startswith("lib/") or not n.endswith(".so"):
                    continue
                b = z.read(n)
                key = (apk.name, n)
                assert sha(b) == inv[key]["sha256"], key
                segs = elf(b, n.split("/")[1])
                failed = not all(s["alignment_16k_passed"] and not s["writable_executable"] for s in segs)
                assert failed == (n in TARGETS)
                actual.add(key)
    assert actual == set(inv) and len(actual) == 184
    return len(actual)

def normalized(name):
    return name.replace("@@", "@")

def api_symbol_review(tool, sdk, app_min, requested, needed):
    # Supplementary evidence only: check versioned imports against the exact SDK platform stubs.
    providers = {}
    for lib in sorted(set(needed)):
        path = sdk / str(app_min) / lib
        if path.is_file():
            exports = {normalized(n) for n in sym(tool, path, "--defined-only")}
            providers[lib] = {"sha256": sha(path.read_bytes()), "exports": exports}
    records = []
    for name in sorted(set(requested)):
        matches = sorted(lib for lib, info in providers.items() if normalized(name) in info["exports"])
        records.append({"symbol": name, "stub_providers": matches, "verified": bool(matches)})
    return {"scope": "NDK platform stubs at declared app minimum API; not runtime proof or a waiver",
            "api": app_min, "platform_stub_hashes": {lib: x["sha256"] for lib, x in providers.items()},
            "symbols": records, "all_additional_imports_found": all(r["verified"] for r in records)}

def main(baseline, ndk, prior, out, app_min):
    assert app_min == 26, "Unexpected app minimum API; review required before adapting the trial"
    out.mkdir(parents=True, exist_ok=True)
    report = json.loads((baseline / "PACKAGED-NATIVE-REVIEW.json").read_text())
    verified_count = full_inventory(baseline, report)
    previous = json.loads((prior / "trial/RUNTIME-ALIGNMENT-TRIAL.json").read_text())
    assert previous["baseline"] == BASE and previous["static_candidate_count"] == 0
    assert previous["integrated_count"] == 0 and previous["publication_approved"] is False
    for abi in TRIPLES:
        rows = [r for r in previous["rows"] if r["abi"] == abi]
        stock = next(r for r in rows if r["method"] == "sdk_shared")
        relink = next(r for r in rows if r["method"] == "relink_static_with_abi")
        assert stock["exact_stock_match"] and stock["candidate"]["sha256"] == EXPECTED_STOCK[abi]
        assert relink["candidate"]["sha256"] == PREVIOUS_RELINK[abi]
        assert relink["candidate"]["alignment_16k_passed"] and not relink["static_gate_passed"]
    properties = (ndk / "source.properties").read_text()
    assert "Pkg.Revision = 27.2.12479018" in properties
    tool = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    sysroot = tool.parent / "sysroot/usr/lib"
    (out / "NDK-SOURCE-PROPERTIES.txt").write_text(properties)
    (out / "CLANG-VERSION.txt").write_text(run([tool / "clang++", "--version"]))
    notices = []
    for p in sorted(ndk.iterdir()):
        if p.is_file() and any(x in p.name.lower() for x in ("notice", "license", "copying")):
            shutil.copyfile(p, out / p.name)
            notices.append({"name": p.name, "sha256": sha(p.read_bytes())})
    rows = []
    for abi, (triple, target) in TRIPLES.items():
        work = out / abi
        work.mkdir(exist_ok=True)
        base_dir = work / "baseline-native"
        base_dir.mkdir(exist_ok=True)
        with zipfile.ZipFile(baseline / f"nimivue-{abi}-beta.apk") as z:
            for name in z.namelist():
                if name.startswith(f"lib/{abi}/") and name.endswith(".so"):
                    (base_dir / name.split("/")[-1]).write_bytes(z.read(name))
        old = base_dir / "libc++_shared.so"
        sdk = sysroot / triple
        stock = sdk / "libc++_shared.so"
        assert sha(old.read_bytes()) == sha(stock.read_bytes()) == EXPECTED_STOCK[abi]
        defs = sym(tool, old, "--defined-only")
        consumers = set()
        for p in base_dir.glob("*.so"):
            if p != old:
                consumers.update(sym(tool, p, "--undefined-only"))
        required = consumers & defs.keys()
        archives = [sdk / "libc++_static.a", sdk / "libc++abi.a"]
        inputs = [{"name": str(a.relative_to(ndk)), "sha256": sha(a.read_bytes())} for a in archives]
        (work / "baseline-elf.txt").write_text(run([tool / "llvm-readelf", "-h", "-l", "-d", "-V", old]))
        for api in range(21, app_min + 1):
            for gc in (False, True):
                name = f"api{api}-{'gc' if gc else 'default'}"
                case = work / name
                case.mkdir(exist_ok=True)
                candidate = case / "libc++_shared.so"
                cmd = [tool / f"{target}{api}-clang++", "-shared", "-nostdlib++",
                       "-Wl,-soname,libc++_shared.so,-z,max-page-size=16384,-z,common-page-size=16384,--no-undefined",
                       *(["-Wl,--gc-sections"] if gc else []),
                       "-Wl,--whole-archive", *archives, "-Wl,--no-whole-archive", "-Wl,--as-needed",
                       "-ldl", "-lm", "-latomic", "-o", candidate]
                row = {"abi": abi, "link_api": api, "app_min_sdk_unchanged": app_min, "gc_sections": gc,
                       "case": name, "input_archives": inputs, "command": [str(x) for x in cmd]}
                (case / "command.txt").write_text(" ".join(map(str, cmd)) + "\n")
                try:
                    log = run(cmd)
                except subprocess.CalledProcessError as e:
                    (case / "link.log").write_text(e.stdout or "")
                    row.update(status="link_trial_failed", static_gate_passed=False)
                else:
                    (case / "link.log").write_text(log)
                    check = compare(tool, old, candidate, abi, required)
                    row.update(check)
                    row["additional_import_platform_review"] = api_symbol_review(
                        tool, sdk, app_min, check["extra_imports"], check["candidate"]["needed"])
                    row["matches_prior_relink"] = check["candidate"]["sha256"] == PREVIOUS_RELINK[abi]
                    # Never use stub availability to bypass the original strict comparison gate.
                    if check["static_gate_passed"]:
                        staged = out / "static-candidates" / abi / name
                        staged.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(candidate, staged / "libc++_shared.so")
                    (case / "candidate-elf.txt").write_text(run([tool / "llvm-readelf", "-h", "-l", "-d", "-V", candidate]))
                    candidate.unlink()
                rows.append(row)
                print(abi, name, row["status"], "extra imports:", len(row.get("extra_imports", [])))
        shutil.rmtree(base_dir)
    assert len(rows) == 24
    result = {"baseline": BASE, "previous_trial_commit": "e54d21f8172216dee8619f8ca5e4e12d951946fb",
              "ndk": properties, "app_min_sdk_unchanged": app_min, "baseline_native_entries_verified": verified_count,
              "baseline_remaining_findings": 2, "original_stock_hashes": EXPECTED_STOCK,
              "trials_count": len(rows), "static_candidate_count": sum(r["static_gate_passed"] for r in rows),
              "static_gate_unchanged": True, "integrated_count": 0, "rows": rows, "sdk_notice_files": notices,
              "publication_approved": False, "status": "static_trial_only",
              "open_gates": ["Source and full license/relinking review", "Actual 32-bit runtime and physical device tests",
                            "Regression and controlled OTA/data preservation after any integration",
                            "Native dependency security review and separate release approval"]}
    (out / "API-IMPORT-ALIGNMENT-TRIAL.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Static candidates:", result["static_candidate_count"], "; signed APKs unchanged; no publication")

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4]), int(sys.argv[5]))
