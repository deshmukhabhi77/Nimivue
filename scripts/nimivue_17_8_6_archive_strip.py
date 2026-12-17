"""Optimize only non-runtime debug data in the authenticated Exp 17.6 Libarchive payloads."""
import json
import pathlib
import subprocess
import sys
import tempfile
import zipfile

from nimivue_17_8_5_strip import compare, sha
from nimivue_16_1_audit import ABIS, elf
from nimivue_17_3_ffkit_trial import sym, dyn

# Experiment 17.5 candidate hashes independently authenticated against the
# 17.6 signed baseline package and universal payload before stripping.
EXPECTED={
    "arm64-v8a":"cfb83af40c71313be9bd61ff10236dc488672b1a4d9a82264962b8485c1fc0ba",
    "armeabi-v7a":"2d65a08b61e2502fd8b4f867dac70801347a08358c140d94ab8e9d9ab8f2745c",
    "x86":"eac121bf000cc2c5f95e83334457f6f1ca5eaa1610304987b72aac41df4bb711",
    "x86_64":"209dfe0183896f470269b9b08cab1ac3c0ec0ee45a3f900fbb545c327f167688",
}

def optimize(baseline,stage,tool,evidence):
    evidence.mkdir(parents=True,exist_ok=True)
    base=json.loads((baseline/"PACKAGED-NATIVE-REVIEW.json").read_text())
    assert base["experiment_commit"]=="cc1cbf5b986d8f396e5281d4b46fe79b37a63e74"
    inv={(row["apk"],row["entry"]):row["sha256"] for row in base["native_inventory"]}
    report={}
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(baseline/"nimivue-universal-beta.apk") as universal:
        for abi in ABIS:
            entry=f"lib/{abi}/libarchive-jni.so"
            apk=baseline/f"nimivue-{abi}-beta.apk"
            with zipfile.ZipFile(apk) as z:
                raw=z.read(entry)
            assert raw==universal.read(entry)
            assert sha(raw)==EXPECTED[abi]==inv[(apk.name,entry)]==inv[("nimivue-universal-beta.apk",entry)]
            old=pathlib.Path(tmp)/f"{abi}-libarchive-jni.so"
            old.write_bytes(raw)
            dest=stage/abi/"libarchive-jni.so"
            dest.parent.mkdir(parents=True,exist_ok=True)
            subprocess.run([str(tool/"llvm-strip"),"--strip-debug","-o",str(dest),str(old)],check=True)
            after=dest.read_bytes()
            r=compare(raw,after)
            assert sym(tool,old,"--defined-only")==sym(tool,dest,"--defined-only")
            assert sym(tool,old,"--undefined-only")==sym(tool,dest,"--undefined-only")
            assert dyn(tool,old,"NEEDED")==dyn(tool,dest,"NEEDED")
            assert dyn(tool,old,"SONAME")==dyn(tool,dest,"SONAME")
            assert all(s["alignment_16k_passed"] and not s["writable_executable"] for s in elf(after,abi))
            r.update(entry=entry,dynamic_exports_identical=True,dynamic_imports_identical=True,
                     soname_identical=True,needed_identical=True,alignment_16k_passed=True,writable_executable=False)
            report[abi]=r
            print(f"{abi} Libarchive {r['before_bytes']} -> {r['after_bytes']} bytes; all allocated data and dynamic ABI identical")
    assert set(report)==set(ABIS)
    total=sum(x["saved_bytes"] for x in report.values())
    (evidence/"ARCHIVE-DEBUG-STRIP-REPORT.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(f"PASS: four Libarchive debug-only optimizations saved {total} bytes without changing runtime sections or ABI.")

if __name__=="__main__":
    optimize(*(pathlib.Path(p) for p in sys.argv[1:]))
