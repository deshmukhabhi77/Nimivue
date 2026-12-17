"""Experiment 17.7: report-only exact-source Image Decoder and QuickJS trial."""
import hashlib
import json
import pathlib
import sys
import tempfile
import zipfile

from nimivue_16_1_audit import ABIS, elf
from nimivue_17_3_ffkit_trial import sym, dyn

BASE = "cc1cbf5b986d8f396e5281d4b46fe79b37a63e74"
FAMILIES = {
    "image": ("com.github.tachiyomiorg:image-decoder:41c059e540", "libimagedecoder.so"),
    "quickjs": ("app.cash.quickjs:quickjs-android:0.9.2", "libquickjs.so"),
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def review(family, baseline, stage, tool, out):
    owner, name = FAMILIES[family]
    report = json.loads((baseline / "PACKAGED-NATIVE-REVIEW.json").read_text())
    assert report["experiment_commit"] == BASE
    assert report["remaining_findings"] == 10 and not report["publication_approved"]
    targets = set(report["remaining_by_dependency"][owner])
    assert targets == {f"lib/{abi}/{name}" for abi in ABIS}, targets
    inventory = {(x["apk"], x["entry"]): x for x in report["native_inventory"]}
    rows = []
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(baseline / "nimivue-universal-beta.apk") as universal:
        for abi in ABIS:
            entry = f"lib/{abi}/{name}"
            apk = baseline / f"nimivue-{abi}-beta.apk"
            dest = pathlib.Path(temp) / abi
            dest.mkdir()
            with zipfile.ZipFile(apk) as z:
                for info in z.infolist():
                    n = info.filename
                    if n.startswith(f"lib/{abi}/") and n.endswith(".so"):
                        b = z.read(info)
                        assert sha(b) == inventory[(apk.name, n)]["sha256"]
                        assert b == universal.read(n)
                        (dest / n.rsplit("/", 1)[-1]).write_bytes(b)
            old = dest / name
            new = stage / abi / name
            old_bytes = old.read_bytes()
            row = {"entry": entry, "old_sha256": sha(old_bytes),
                   "old_alignment_16k_passed": all(x["alignment_16k_passed"] for x in elf(old_bytes, abi)),
                   "candidate_exists": new.is_file(), "integrated": False, "static_gate_passed": False}
            rows.append(row)
            if not new.is_file():
                row["status"] = "missing_candidate"
                continue
            try:
                b = new.read_bytes()
                loads = elf(b, abi)
                defs0 = sym(tool, old, "--defined-only")
                defs1 = sym(tool, new, "--defined-only")
                imp0 = sym(tool, old, "--undefined-only")
                imp1 = sym(tool, new, "--undefined-only")
                needed0 = dyn(tool, old, "NEEDED")
                needed1 = dyn(tool, new, "NEEDED")
                soname0 = dyn(tool, old, "SONAME")
                soname1 = dyn(tool, new, "SONAME")
                consumers = set()
                for sibling in dest.glob("*.so"):
                    if sibling != old:
                        consumers |= sym(tool, sibling, "--undefined-only")
                required = consumers & defs0
                jni = {x for x in defs0 if x.startswith("Java_") or x in {"JNI_OnLoad", "JNI_OnUnload"}}
                missing = sorted((required | jni) - defs1)
                extra_needed = sorted(set(needed1) - set(needed0))
                extra_imports = sorted(imp1 - imp0)
                alignment = all(x["alignment_16k_passed"] for x in loads)
                wx = any(x["writable_executable"] for x in loads)
                row.update(candidate_sha256=sha(b), alignment_16k_passed=alignment, writable_executable=wx,
                           old_exports=len(defs0), candidate_exports=len(defs1),
                           missing_exports=sorted(defs0-defs1), missing_required_exports=missing,
                           extra_needed=extra_needed, extra_imports=extra_imports,
                           soname_unchanged=soname0==soname1, old_needed=needed0, candidate_needed=needed1)
                row["static_gate_passed"] = (alignment and not wx and not missing and not extra_needed
                    and not extra_imports and defs0<=defs1 and soname0==soname1)
                row["status"] = "static_candidate_only" if row["static_gate_passed"] else "further_review_required"
            except Exception as exc:
                row["status"] = "comparison_failed"
                row["comparison_error"] = str(exc)
    assert len(rows) == 4
    result = {"baseline": BASE, "family": family, "dependency": owner, "target_count": 4,
              "candidate_count": sum(x["candidate_exists"] for x in rows),
              "static_candidate_pass_count": sum(x["static_gate_passed"] for x in rows),
              "integrated_count": 0, "remaining_packaged_findings": 10,
              "publication_approved": False, "status": "trial_only", "rows": rows,
              "open_gates": ["Review exact source and static dependency license obligations",
                             "Confirm source provenance relative to original AAR",
                             "Old/new image decoding or JavaScript JNI behavior on representative benign fixtures",
                             "Android runtime, 16 KiB device, OTA and user-data preservation",
                             "Historical engines retained for ABI continuity; updated native-security and complete license review before distribution"]}
    out.mkdir(parents=True, exist_ok=True)
    (out / "NATIVE-ALIGNMENT-TRIAL.json").write_text(json.dumps(result, indent=2) + "\n")
    for row in rows:
        print(row["entry"], row["status"], "alignment", row.get("alignment_16k_passed"))
    print(f"{family}: {result['static_candidate_pass_count']}/4 static candidates; no APK changes")
    if result["static_candidate_pass_count"] != 4:
        raise SystemExit("Static compatibility not completely verified; integration prohibited.")

if __name__ == "__main__":
    review(sys.argv[1], *(pathlib.Path(x) for x in sys.argv[2:]))
