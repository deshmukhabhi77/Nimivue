"""Verified eight-wrapper integration only, after local-media runtime comparison."""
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

BASE="4c76ade531abbe749554d27dad929f6c98edb301"
NAMES={"libffmpegkit.so","libffmpegkit_abidetect.so"}

def write(p,obj):
    p.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n")

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def inputs(base,stage,trial):
    old=json.loads((base/"PACKAGED-NATIVE-REVIEW.json").read_text())
    report=json.loads((trial/"FFMPEG-KIT-TRIAL.json").read_text())
    assert old["experiment_commit"]==BASE and old["remaining_findings"]==26
    assert report["baseline"]==BASE and report["target_count"]==10 and report["static_candidate_pass_count"]==8
    assert not report["publication_approved"] and report["integrated_count"]==0
    plan={x["entry"]:x for x in report["rows"] if x.get("static_gate_passed")}
    assert set(plan)=={f"lib/{abi}/{name}" for abi in ABIS for name in NAMES}
    inv={(x["apk"],x["entry"]):x for x in old["native_inventory"]}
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
    print("PASS: exact old and new x86_64 test payloads differ only in two verified wrappers")

def integrate(base,stage,trial,out,tools):
    _,plan=inputs(base,stage,trial)
    assert (out/"FFMPEG-RUNTIME-GATE.txt").read_text().strip()=="PASS: baseline and candidate local audio/video processing and probe results matched"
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
    print("PASS: five APKs retain all payloads except the eight authenticated FFmpeg Kit ABI entries")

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
    assert findings=={n for entries in grouped.values() for n in entries} and len(findings)==18 and len(records)==184
    report={"base_app_source":old["base_app_source"],"experiment_commit":os.environ["GITHUB_SHA"],
            "previous_candidate":BASE,"ffmpeg_wrapper_trial_commit":os.environ["GITHUB_SHA"],"ffmpeg_source_tag":"n7.1","ffmpeg_source_commit":"b08d7969c550a804a59511c7b83f2dd8cc0499b8",
            "original_findings":26,"resolved_findings":8,"remaining_findings":18,"remaining_by_dependency":grouped,
            "apk_count":5,"native_inventory":records,"publication_approved":False,
            "status":"partial_remediation_review_required","license_status":"review_required",
            "runtime_scope":"Disposable x86_64 emulator local audio, video, FFprobe and decoded output comparison; all four ABIs static only; physical devices pending.",
            "open_gates":["Remaining alignment sources","Exact FFmpeg core and third party corresponding-source/license review","Physical device tests"]}
    write(out/"RELEASE-GATE-REPORT.json",report)
    write(folder/"PACKAGED-NATIVE-REVIEW.json",report)
    write(folder/"OTA-RELEASE-PLAN.json",{"tag_name":"nimivue-beta-2002","name":"Nimivue 1.0.1","version_code":2002,"source_commit":os.environ["GITHUB_SHA"],
           "base_app_source":old["base_app_source"],"draft":True,"prerelease":True,"publication_approved":False,"assets":sorted(assets,key=lambda x:x["name"])})
    print("PASS: exact signed candidate verification; 26 -> 18 findings; publication approval remains false")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["prepare-runtime","integrate","verify"])
    for arg in ("base","stage","trial","out","tools"):
        p.add_argument(arg,type=pathlib.Path)
    a=p.parse_args()
    {"prepare-runtime":prepare_runtime,"integrate":integrate,"verify":verify}[a.mode](a.base,a.stage,a.trial,a.out,a.tools)
