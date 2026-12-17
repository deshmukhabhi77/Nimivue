"""Experiment 17.8.7: reuse verified optimization and verify exact SHA-256 inventory fields."""
import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import zipfile

from nimivue_16_1_audit import ABIS,elf
from nimivue_16_4_integrate import file_hashes,is_signature,members,sha
from nimivue_17_8_5_strip import compare
from nimivue_17_8_6_archive_strip import EXPECTED as ARCHIVE_EXPECTED

BASE="cc1cbf5b986d8f396e5281d4b46fe79b37a63e74"
NAMES={"libimagedecoder.so","libquickjs.so","libarchive-jni.so"}
FAMILIES={"image":("com.github.tachiyomiorg:image-decoder:41c059e540","libimagedecoder.so"),
          "quickjs":("app.cash.quickjs:quickjs-android:0.9.2","libquickjs.so")}

def write(p,obj):
    p.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n")

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def inputs(base,stage,trial):
    old=json.loads((base/"PACKAGED-NATIVE-REVIEW.json").read_text())
    assert old["experiment_commit"]==BASE and old["remaining_findings"]==10 and not old["publication_approved"]
    plan={}
    for family,(owner,name) in FAMILIES.items():
        report=json.loads((trial/f"{family}-trial.json").read_text())
        assert report["family"]==family and report["dependency"]==owner
        assert report["baseline"]==BASE and report["target_count"]==4 and report["static_candidate_pass_count"]==4
        assert not report["publication_approved"] and report["integrated_count"]==0
        rows={x["entry"]:x for x in report["rows"] if x.get("static_gate_passed")}
        assert set(rows)==set(old["remaining_by_dependency"][owner])=={f"lib/{abi}/{name}" for abi in ABIS}
        plan.update(rows)
    assert set(plan)=={f"lib/{abi}/{name}" for abi in ABIS for name in NAMES-{"libarchive-jni.so"}}
    inv={(x["apk"],x["entry"]):x for x in old["native_inventory"]}
    archive_report=json.loads((trial/"ARCHIVE-DEBUG-STRIP-REPORT.json").read_text())
    assert set(archive_report)==set(ABIS)
    with zipfile.ZipFile(base/"nimivue-universal-beta.apk") as universal:
        for abi in ABIS:
            name=f"lib/{abi}/libarchive-jni.so"
            apk=base/f"nimivue-{abi}-beta.apk"
            with zipfile.ZipFile(apk) as z:
                raw=z.read(name)
            assert raw==universal.read(name)
            assert sha(raw)==ARCHIVE_EXPECTED[abi]==inv[(apk.name,name)]["sha256"]==inv[("nimivue-universal-beta.apk",name)]["sha256"]
            after=(stage/abi/"libarchive-jni.so").read_bytes()
            checks=compare(raw,after)
            record=archive_report[abi]
            assert record["entry"]==name and all(record[k]==v for k,v in checks.items())
            assert all(record[k] is True for k in ("dynamic_exports_identical","dynamic_imports_identical","soname_identical","needed_identical","alignment_16k_passed"))
            assert record["writable_executable"] is False
            plan[name]={"old_sha256":checks["before_sha256"],"candidate_sha256":checks["after_sha256"],
                        "alignment_16k_passed":True,"writable_executable":False,"missing_exports":[],
                        "missing_required_exports":[],"extra_needed":[],"extra_imports":[],"soname_unchanged":True}
    assert set(plan)=={f"lib/{abi}/{name}" for abi in ABIS for name in NAMES}
    for name,x in plan.items():
        abi,lib=name.split("/")[1:]
        assert x["alignment_16k_passed"] and not x["writable_executable"]
        assert not x["missing_exports"] and not x["missing_required_exports"] and not x["extra_needed"] and not x["extra_imports"]
        assert x["soname_unchanged"]
        with zipfile.ZipFile(base/f"nimivue-{abi}-beta.apk") as z:
            assert sha(z.read(name))==x["old_sha256"]==inv[(f"nimivue-{abi}-beta.apk",name)]["sha256"]
        data=(stage/abi/lib).read_bytes()
        assert sha(data)==x["candidate_sha256"]
        assert all(s["alignment_16k_passed"] and not s["writable_executable"] for s in elf(data,abi))
    return old,plan

def prepare_runtime(base,stage,trial,out,tools):
    _,plan=inputs(base,stage,trial)
    root=out.parent/"runtime-inputs"
    for mode in ("old","new"):
        d=root/mode/"lib"
        d.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(base/"nimivue-x86_64-beta.apk") as z:
            for n in members(z):
                if n.startswith("lib/x86_64/") and n.endswith(".so"):
                    name=n.split("/")[-1]
                    data=z.read(n)
                    if mode=="new" and n in plan:
                        data=(stage/"x86_64"/name).read_bytes()
                    (d/name).write_bytes(data)
    before={p.name:digest(p) for p in (root/"old/lib").glob("*.so")}
    after={p.name:digest(p) for p in (root/"new/lib").glob("*.so")}
    assert before.keys()==after.keys()
    assert {n for n in before if before[n]!=after[n]}==NAMES
    write(out/"RUNTIME-INPUT-HASHES.json",{"old":before,"new":after})
    print("PASS: exact old and new x86_64 test payloads differ only in the exact image/QuickJS and debug-only optimized Libarchive libraries")

def integrate(base,stage,trial,out,tools):
    _,plan=inputs(base,stage,trial)
    assert (out/"IMAGE-QUICKJS-RUNTIME-GATE.txt").read_text().strip()=="PASS: corrected HEIC geometry, five unchanged image formats and QuickJS cross-bytecode fixtures verified"
    assert (out/"POST-STRIP-REGRESSION.txt").read_text().strip()=="PASS: all 18 corrected candidate pixel digests and 40 case results exactly match Experiment 17.8.5"
    assert (out/"ARCHIVE-SQLITE-RUNTIME-GATE.txt").read_text().strip()=="PASS: old/new archive and SQLite fixtures and cross-read migration matched"
    for phase in ("create","cross"):
        assert (out/f"old-native-{phase}.txt").read_bytes()==(out/f"new-native-{phase}.txt").read_bytes()
    # Every case is required. Three exact original HEIC failures are baseline controls.
    cases={}
    for line in (out/"RUNTIME-CASE-RESULTS.tsv").read_text().splitlines()[1:]:
        label,status,code=line.split("\t")
        assert label not in cases
        cases[label]=(status,code)
    expected={f"{mode}-quickjs-{case}":("PASS","0") for mode in ("old","new") for case in ("create","cross")}
    for mode in ("old","new"):
        for kind in ("jpeg","png","webp","heic","avif","jxl"):
            for scenario in ("full","region","sample"):
                label=f"{mode}-image-{kind}-{scenario}"
                if mode=="old" and kind=="heic":
                    expected[label]=("FAIL","1")
                    log=(out/"runtime-cases"/f"{label}-output.txt").read_text()
                    assert f"DIMENSIONS heic {scenario} actual=64x48 expected=65x49 contextValid=true" in log
                    assert f"ASSERTION FAILURE heic {scenario}: incorrect decoder dimensions heic: actual=64x48 expected=65x49" in log
                else:
                    expected[label]=("PASS","0")
    assert cases==expected
    geometry=json.loads((out/"HEIC-FIXTURE-GEOMETRY.json").read_text())
    assert geometry["visible_dimensions"]==[65,49] and geometry["coded_dimensions"]==[66,64]
    original=(out/"old-image-pixels.txt").read_text().splitlines()
    candidate=(out/"new-image-pixels.txt").read_text().splitlines()
    assert len(original)==15 and len(candidate)==18
    assert original==[line for line in candidate if not line.startswith("IMAGE heic ")]
    actual_heic=[line.split()[:4] for line in candidate if line.startswith("IMAGE heic ")]
    assert actual_heic==[["IMAGE","heic","full","65x49"],["IMAGE","heic","region","16x16"],["IMAGE","heic","sample","8x8"]]

    work=out.parent/"unsigned-apks"
    work.mkdir(exist_ok=True)
    record={}
    for variant in ("universal",*ABIS):
        src=base/f"nimivue-{variant}-beta.apk"
        expected=file_hashes(src)
        wanted=set(ABIS) if variant=="universal" else {variant}
        targets={n:x for n,x in plan.items() if n.split("/")[1] in wanted}
        assert set(targets)=={n for n in expected if n.split("/")[-1] in NAMES and n.startswith("lib/")}
        for name,row in targets.items():
            assert expected[name]==row["old_sha256"]
            expected[name]=row["candidate_sha256"]
        with tempfile.TemporaryDirectory(dir=work) as td:
            raw=pathlib.Path(td)/"raw.apk"
            aligned=work/f"nimivue-{variant}-unsigned.apk"
            with zipfile.ZipFile(src) as iz, zipfile.ZipFile(raw,"w",allowZip64=False) as oz:
                members(iz)
                for zi in iz.infolist():
                    if is_signature(zi.filename):continue
                    n=zi.filename
                    data=(stage/n.split("/")[1]/n.split("/")[-1]).read_bytes() if n in targets else iz.read(zi)
                    oz.writestr(zi,data)
            subprocess.run([str(tools/"zipalign"),"-P","16","-f","4",str(raw),str(aligned)],check=True)
            subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(aligned)],check=True)
            assert file_hashes(aligned)==expected
        record[variant]=expected
    write(out/"INTEGRATED-APK-ENTRIES.json",record)
    print("PASS: five APKs retain all payloads except eight verified image/QuickJS entries and four debug-only stripped archive entries")

def verify(base,stage,trial,out,tools):
    old,plan=inputs(base,stage,trial)
    expected=json.loads((out/"INTEGRATED-APK-ENTRIES.json").read_text())
    inv={(x["apk"],x["entry"]):x for x in old["native_inventory"]}
    folder=out.parent/"nimivue-beta"
    assets,records=[],[]
    findings=set()
    for variant,hashes in expected.items():
        apk=folder/f"nimivue-{variant}-beta.apk"
        assert file_hashes(apk)==hashes
        subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(apk)],check=True)
        with zipfile.ZipFile(apk) as z:
            for entry in sorted(members(z)):
                if not entry.startswith("lib/") or not entry.endswith(".so"):
                    continue
                abi=entry.split("/")[1]
                b=z.read(entry)
                loads=elf(b,abi)
                row={"apk":apk.name,"entry":entry,"sha256":sha(b),"alignment_16k_passed":all(x["alignment_16k_passed"] for x in loads),"writable_executable":any(x["writable_executable"] for x in loads)}
                records.append(row)
                assert row["sha256"]==(plan[entry]["candidate_sha256"] if entry in plan else inv[(apk.name,entry)]["sha256"])
                if entry in plan:
                    assert row["alignment_16k_passed"] and not row["writable_executable"]
                if variant!="universal" and (not row["alignment_16k_passed"] or row["writable_executable"]):
                    findings.add(entry)
        assert 0<apk.stat().st_size<=300*1024*1024
        assets.append({"name":apk.name,"size":apk.stat().st_size,"digest":"sha256:"+digest(apk)})
    grouped={owner:[n for n in entries if n not in plan] for owner,entries in old["remaining_by_dependency"].items()}
    grouped={owner:entries for owner,entries in grouped.items() if entries}
    assert findings=={n for entries in grouped.values() for n in entries} and len(findings)==2 and len(records)==184
    report={"base_app_source":old["base_app_source"],"experiment_commit":os.environ["GITHUB_SHA"],
            "previous_candidate":BASE,"original_findings":10,"resolved_findings":8,"remaining_findings":2,
            "remaining_by_dependency":grouped,"image_trial_commit":"a9cf88e7baaeb21d207bba2e9786bf617241be23","archive_debug_optimization_commit":"f7cbf6001371416737b87353e141f263d5faabc4",
            "quickjs_trial_commit":"9720095c1659b955dd04f75ca1d09f5b095fd228",
            "archive_trial_commit":old.get("archive_trial_commit"),"sqlite_trial_commit":old.get("sqlite_trial_commit"),
            "ffmpeg_source_tag":old.get("ffmpeg_source_tag"),"ffmpeg_source_commit":old.get("ffmpeg_source_commit"),
            "apk_count":5,"native_inventory":records,"publication_approved":False,
            "status":"partial_remediation_review_required","license_status":"review_required",
            "runtime_scope":"Disposable x86_64 emulator: candidate six image formats including corrected integer HEIC clean aperture through JNI and benign QuickJS Java/JNI; three original HEIC geometry failures retained as controls; other 15 image digests identical; all 18 candidate digests identical to 17.8.5; synthetic archive/SQLite creation and cross-read preserved after Libarchive debug removal; four ABIs static tested; controlled OTA separate; physical devices pending.",
            "open_gates":["Remaining two FFmpeg Kit 32-bit C++ runtime alignment findings","Native dependency security, complete corresponding-source/license review","Physical device and 16 KiB runtime tests"]}
    write(out/"RELEASE-GATE-REPORT.json",report)
    write(folder/"PACKAGED-NATIVE-REVIEW.json",report)
    write(folder/"OTA-RELEASE-PLAN.json",{"tag_name":"nimivue-beta-2002","name":"Nimivue 1.0.1","version_code":2002,"source_commit":os.environ["GITHUB_SHA"],
           "base_app_source":old["base_app_source"],"draft":True,"prerelease":True,"publication_approved":False,"assets":sorted(assets,key=lambda x:x["name"])})
    print("PASS: exact signed candidate verification; 10 -> 2 findings; publication approval remains false")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["prepare-runtime","integrate","verify"])
    for arg in ("base","stage","trial","out","tools"):
        p.add_argument(arg,type=pathlib.Path)
    a=p.parse_args()
    {"prepare-runtime":prepare_runtime,"integrate":integrate,"verify":verify}[a.mode](a.base,a.stage,a.trial,a.out,a.tools)
