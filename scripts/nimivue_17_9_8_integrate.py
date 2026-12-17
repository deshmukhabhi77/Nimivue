#!/usr/bin/env python3
"""17.9.8: require pinned prior x86 runtime pass and current actual ARM runtime pass before integration."""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

from nimivue_16_1_audit import ABIS, elf
from nimivue_16_4_integrate import file_hashes, is_signature, members, sha
from nimivue_17_9_runtime_trial import BASE, TRIPLES, compare, tags
from nimivue_17_9_2_api_trial import EXPECTED_STOCK, full_inventory
from nimivue_17_9_3_arm_trial import extract_baseline

TRIAL = "86d1f7bc1737a5526921658cacfeddcbf11f7cf0"
CANDIDATES = {
    "armeabi-v7a": ("api21-libc-early", "3d32e37a745fd263c9391606e4cf11f0be1320e1108e72ad77fca88d6a486d0b"),
    "x86": ("api21-gc", "d3243e97e8eac674026736ced6ee6707fe740fe2b54538c3f8f717b7c538d94f"),
}
VARIANTS = ("universal", *ABIS)

def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n")

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def inputs(base, prior, stage, evidence, tools):
    old = json.loads((base/"PACKAGED-NATIVE-REVIEW.json").read_text())
    assert full_inventory(base,old)==184
    report = json.loads((prior/"trial/ARMV7-RUNTIME-ORDER-TRIAL.json").read_text())
    assert report["baseline"]==BASE and report["static_gate_unchanged"]
    assert report["arm_static_candidate_count"]==8 and report["exact_x86_candidates_retained"]==2
    assert not report["publication_approved"] and report["integrated_count"]==0
    archive = prior/"trial/source-archive-evidence/llvm-runtime-source.tar.gz"
    assert digest(archive)==report["source_archive"]["archive_sha256"]=="a56b6e7134cbee79d154e5dee92f60313aaefedb840a9cae5b2c0d401e8e2458"
    plan={}
    inv={(x["apk"],x["entry"]):x for x in old["native_inventory"]}
    for abi,(case,expected) in CANDIDATES.items():
        path=prior/"trial/static-candidates"/abi/case/"libc++_shared.so"
        assert digest(path)==expected
        row=next(r for r in report["rows"] if r["abi"]==abi and (r["method"]==case if abi=="x86" else f"api{r['api']}-{r['method']}"==case))
        assert row["static_gate_passed"] and row["candidate"]["sha256"]==expected
        with tempfile.TemporaryDirectory() as tmp:
            oldpath,required=extract_baseline(base,abi,pathlib.Path(tmp),tools)
            assert digest(oldpath)==EXPECTED_STOCK[abi]
            checked=compare(tools,oldpath,path,abi,required)
            assert checked["static_gate_passed"] and checked["candidate"]["sha256"]==expected
        entry=f"lib/{abi}/libc++_shared.so"
        assert EXPECTED_STOCK[abi]==inv[(f"nimivue-{abi}-beta.apk",entry)]["sha256"]==inv[("nimivue-universal-beta.apk",entry)]["sha256"]
        dest=stage/abi/"libc++_shared.so"
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,dest)
        plan[entry]={"old_sha256":EXPECTED_STOCK[abi],"candidate_sha256":expected,"case":case,"checked":checked}
    write(evidence/"CANDIDATE-PLAN.json",plan)
    return old,plan

def prepare(base,prior,stage,evidence,ndk,abi,root):
    tool=ndk/"toolchains/llvm/prebuilt/linux-x86_64/bin"
    _,plan=inputs(base,prior,stage,evidence,tool)
    root.mkdir(parents=True,exist_ok=True)
    old_dir=root/"old"
    new_dir=root/"new"
    old_dir.mkdir(exist_ok=True)
    new_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(base/f"nimivue-{abi}-beta.apk") as z:
        for n in members(z):
            if n.startswith(f"lib/{abi}/") and n.endswith(".so"):
                name=n.split("/")[-1]
                data=z.read(n)
                (old_dir/name).write_bytes(data)
                (new_dir/name).write_bytes((stage/abi/name).read_bytes() if n in plan else data)
    old_hash={p.name:digest(p) for p in old_dir.glob("*.so")}
    new_hash={p.name:digest(p) for p in new_dir.glob("*.so")}
    assert old_hash.keys()==new_hash.keys()
    assert {k for k in old_hash if old_hash[k]!=new_hash[k]}=={"libc++_shared.so"}
    consumers={p.name for p in old_dir.glob("*.so") if p.name!="libc++_shared.so" and "libc++_shared.so" in tags(tool,p,"NEEDED")}
    for name in ("libffmpegkit.so","libffmpegkit_abidetect.so","libavutil.so","libavcodec.so","libavformat.so"):
        assert name in old_hash, name
        consumers.add(name)
    assert len(consumers)>=5
    (root/"consumers.txt").write_text("\n".join(sorted(consumers))+"\n")
    fixture=pathlib.Path("scripts/nimivue_17_9_5_runtime.cpp").resolve()
    compiler=tool/f"{TRIPLES[abi][1]}26-clang++"
    common=[str(compiler),"-std=c++17","-O2","-fexceptions","-frtti","-nostdlib++","-Wl,--no-undefined,-z,max-page-size=16384",
            f"-L{old_dir}"]
    subprocess.run(common+["-shared","-fPIC","-DBUILD_FIXTURE","-Wl,-soname,libnimivue_fixture.so",str(fixture),"-lc++_shared","-ldl","-o",str(old_dir/"libnimivue_fixture.so")],check=True)
    subprocess.run(common+["-fPIE","-pie",str(fixture),"-lnimivue_fixture","-lc++_shared","-ldl","-o",str(old_dir/"runtime-fixture")],check=True)
    for n in ("libnimivue_fixture.so","runtime-fixture"):
        shutil.copyfile(old_dir/n,new_dir/n)
    write(evidence/"RUNTIME-PAYLOADS.json",{"abi":abi,"consumers":sorted(consumers),"old":{p.name:digest(p) for p in old_dir.iterdir()},
                                            "new":{p.name:digest(p) for p in new_dir.iterdir()},"candidate_sha256":CANDIDATES[abi][1]})
    print("Authenticated native inputs and fixture for",abi)

def gates(evidence, runtime):
    actual={}
    for abi,(_,expected) in CANDIDATES.items():
        folder=runtime/abi
        gate=json.loads((folder/"NATIVE-RUNTIME-GATE.json").read_text())
        payload=json.loads((folder/"RUNTIME-PAYLOADS.json").read_text())
        assert gate["abi"]==abi and gate["candidate_sha256"]==expected and gate["baseline_commit"]==BASE
        expected_commit = "d8aed35bed73e6cbb5c0d3b6a8e5b54d99999b02" if abi == "x86" else os.environ["GITHUB_SHA"]
        assert gate["git_commit"]==expected_commit and gate["passed"] is True
        if abi == "x86":
            # This exact successful test artifact is authenticated by ID, ZIP SHA-256,
            # original run/job/commit, candidate and output digests in the workflow.
            assert gate["guest_machine"]=="i686" and gate["guest_api"]==29
            assert gate["page_size"]==4096 and gate["consumer_count"]==7
            assert gate["old_output_sha256"]==gate["new_output_sha256"]=="51dc63c85f4aa34e77be0dee32b1aa3399fb0037530c81103d2b310a649076f4"
        else:
            assert gate["guest_machine"] in ("armv7l","armv8l","aarch64") and gate["guest_api"]>=26
        assert gate["guest_native_abi_verified"] is True and gate["guest_isolation_verified"] is True
        assert gate["old_output_sha256"]==gate["new_output_sha256"]==digest(folder/"old-runtime.txt")==digest(folder/"new-runtime.txt")
        assert gate["page_size"] in (4096,16384) and payload["candidate_sha256"]==expected
        assert payload["old"]["libc++_shared.so"]==EXPECTED_STOCK[abi] and payload["new"]["libc++_shared.so"]==expected
        assert "PASS: native runtime fixture complete" in (folder/"old-runtime.txt").read_text().splitlines()
        actual[abi]=gate
    write(evidence/"NATIVE-RUNTIME-GATES.json",actual)

def integrate(base,prior,stage,evidence,ndk,runtime):
    old,plan=inputs(base,prior,stage,evidence,ndk/"toolchains/llvm/prebuilt/linux-x86_64/bin")
    gates(evidence,runtime)
    tools=pathlib.Path(os.environ["ANDROID_HOME"])/"build-tools/35.0.1"
    work=evidence.parent/"unsigned-apks"
    work.mkdir(exist_ok=True)
    record={}
    for variant in VARIANTS:
        src=base/f"nimivue-{variant}-beta.apk"
        expected=file_hashes(src)
        wanted=set(ABIS) if variant=="universal" else {variant}
        targets={n:x for n,x in plan.items() if n.split("/")[1] in wanted}
        for name,row in targets.items():
            assert expected[name]==row["old_sha256"]
            expected[name]=row["candidate_sha256"]
        with tempfile.TemporaryDirectory(dir=work) as td:
            raw=pathlib.Path(td)/"raw.apk"
            aligned=work/f"nimivue-{variant}-unsigned.apk"
            with zipfile.ZipFile(src) as iz, zipfile.ZipFile(raw,"w",allowZip64=False) as oz:
                members(iz)
                for zi in iz.infolist():
                    n=zi.filename
                    if is_signature(n):continue
                    data=(stage/n.split("/")[1]/n.split("/")[-1]).read_bytes() if n in targets else iz.read(zi)
                    oz.writestr(zi,data)
            subprocess.run([str(tools/"zipalign"),"-P","16","-f","4",str(raw),str(aligned)],check=True)
            subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(aligned)],check=True)
            assert file_hashes(aligned)==expected
            assert aligned.stat().st_size<300*1024*1024
        record[variant]=expected
    write(evidence/"INTEGRATED-APK-ENTRIES.json",record)
    print("PASS: only two authorized runtime entries changed, including their universal copies; all other payload hashes preserved")

def verify(base,prior,stage,evidence,ndk,runtime):
    old,plan=inputs(base,prior,stage,evidence,ndk/"toolchains/llvm/prebuilt/linux-x86_64/bin")
    gates(evidence,runtime)
    expected=json.loads((evidence/"INTEGRATED-APK-ENTRIES.json").read_text())
    inv={(x["apk"],x["entry"]):x for x in old["native_inventory"]}
    folder=evidence.parent/"nimivue-beta"
    tools=pathlib.Path(os.environ["ANDROID_HOME"])/"build-tools/35.0.1"
    assets,records=[],[]
    for variant,hashes in expected.items():
        apk=folder/f"nimivue-{variant}-beta.apk"
        assert file_hashes(apk)==hashes
        subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(apk)],check=True)
        with zipfile.ZipFile(apk) as z:
            for entry in sorted(members(z)):
                if not entry.startswith("lib/") or not entry.endswith(".so"):continue
                b=z.read(entry); abi=entry.split("/")[1]; loads=elf(b,abi)
                row={"apk":apk.name,"entry":entry,"sha256":sha(b),"alignment_16k_passed":all(x["alignment_16k_passed"] for x in loads),
                     "writable_executable":any(x["writable_executable"] for x in loads)}
                assert row["sha256"]==(plan[entry]["candidate_sha256"] if entry in plan else inv[(apk.name,entry)]["sha256"])
                assert row["alignment_16k_passed"] and not row["writable_executable"]
                records.append(row)
        assert 0<apk.stat().st_size<300*1024*1024
        assets.append({"name":apk.name,"size":apk.stat().st_size,"digest":"sha256:"+digest(apk)})
    assert len(records)==184 and len(assets)==5 and set(expected)==set(VARIANTS)
    report={"base_app_source":old["base_app_source"],"experiment_commit":os.environ["GITHUB_SHA"],"previous_candidate":BASE,
            "static_trial_commit":TRIAL,"original_findings":2,"resolved_findings":2,"remaining_findings":0,"remaining_by_dependency":{},
            "native_inventory":records,"apk_count":5,"publication_approved":False,"status":"alignment_candidate_review_required",
            "license_status":"review_required","runtime_scope":"Pinned successful 17.9.7 x86 guest and current actual ARMv7 guest on exact selected runtimes; prior HEIC, QuickJS, libarchive and SQLite payloads unchanged; controlled x86_64 OTA separate.",
            "open_gates":["Complete corresponding-source/license and security review","Physical-device and real 16 KiB runtime testing","Controlled OTA job and separate publication approval"]}
    write(evidence/"RELEASE-GATE-REPORT.json",report)
    write(folder/"PACKAGED-NATIVE-REVIEW.json",report)
    write(folder/"OTA-RELEASE-PLAN.json",{"tag_name":"nimivue-beta-2002","name":"Nimivue 1.0.1","version_code":2002,
          "source_commit":os.environ["GITHUB_SHA"],"draft":True,"prerelease":True,"publication_approved":False,"assets":sorted(assets,key=lambda x:x["name"])})
    print("PASS: five signed candidates, all 184 native records match expected hashes, zero ELF alignment or W+X findings")

if __name__=="__main__":
    mode=sys.argv[1]
    base,prior,stage,evidence,ndk=map(pathlib.Path,sys.argv[2:7])
    if mode=="prepare":
        prepare(base,prior,stage,evidence,ndk,sys.argv[7],pathlib.Path(sys.argv[8]))
    elif mode in ("integrate","verify"):
        {"integrate":integrate,"verify":verify}[mode](base,prior,stage,evidence,ndk,pathlib.Path(sys.argv[7]))
    else:
        raise ValueError(mode)
