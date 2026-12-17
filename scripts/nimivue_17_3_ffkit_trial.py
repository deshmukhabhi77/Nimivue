"""Report-only native ABI trial against the exact 17.2 APKs. No application integration."""
import collections
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import zipfile

from nimivue_16_1_audit import ABIS, elf

OWNER = "com.github.jmir1:ffmpeg-kit:1.18"
BASE = "4c76ade531abbe749554d27dad929f6c98edb301"
TARGETS = {"libffmpegkit.so", "libffmpegkit_abidetect.so", "libc++_shared.so"}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def sym(tool, path, mode):
    text = subprocess.check_output([str(tool/"llvm-nm"), "--dynamic", mode, "--format=posix", str(path)], text=True, timeout=60)
    return {line.split()[0] for line in text.splitlines() if line.strip()}

def dyn(tool,path,tag):
    text = subprocess.check_output([str(tool/"llvm-readelf"), "-d", str(path)], text=True, timeout=60)
    return sorted(re.findall(r"\("+tag+r"\).*?\[([^\]]+)\]",text))

def main(baseline, stage, tool, out):
    report=json.loads((baseline/"PACKAGED-NATIVE-REVIEW.json").read_text())
    assert report["experiment_commit"]==BASE and report["remaining_findings"]==26 and not report["publication_approved"]
    targets=set(report["remaining_by_dependency"][OWNER])
    assert len(targets)==10 and all(x.split("/")[-1] in TARGETS for x in targets)
    inventory={(x["apk"],x["entry"]):x for x in report["native_inventory"]}
    rows=[]
    for abi in ABIS:
        apk=baseline/f"nimivue-{abi}-beta.apk"
        dest=out/"baseline-native"/abi
        dest.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(apk) as z:
            for info in z.infolist():
                n=info.filename
                if not n.startswith(f"lib/{abi}/") or not n.endswith(".so"):
                    continue
                name=n.split("/")[-1]
                b=z.read(info)
                assert sha(b)==inventory[(apk.name,n)]["sha256"]
                (dest/name).write_bytes(b)
        for entry in sorted(x for x in targets if x.split("/")[1]==abi):
            name=entry.split("/")[-1]
            old=dest/name
            new=stage/abi/name
            row={"entry":entry,"old_sha256":sha(old.read_bytes()),"candidate_exists":new.is_file(),"integrated":False}
            if not new.is_file():
                row["status"]="missing_candidate"; rows.append(row); continue
            b=new.read_bytes()
            loads=elf(b,abi)
            defs0=sym(tool,old,"--defined-only")
            defs1=sym(tool,new,"--defined-only")
            imp0=sym(tool,old,"--undefined-only")
            imp1=sym(tool,new,"--undefined-only")
            needed0=dyn(tool,old,"NEEDED")
            needed1=dyn(tool,new,"NEEDED")
            soname0=dyn(tool,old,"SONAME")
            soname1=dyn(tool,new,"SONAME")
            consumers=set()
            for sibling in dest.glob("*.so"):
                if sibling != old:
                    consumers |= sym(tool,sibling,"--undefined-only")
            required=consumers & defs0
            jni={x for x in defs0 if x.startswith("Java_") or x=="JNI_OnLoad"}
            missing=sorted((required|jni)-defs1)
            extra_needed=sorted(set(needed1)-set(needed0))
            extra_imports=sorted(imp1-imp0)
            alignment=all(x["alignment_16k_passed"] for x in loads)
            wx=any(x["writable_executable"] for x in loads)
            row.update(candidate_sha256=sha(b),alignment_16k_passed=alignment,writable_executable=wx,
                       old_exports=len(defs0),candidate_exports=len(defs1),missing_exports=sorted(defs0-defs1),
                       missing_required_exports=missing,extra_needed=extra_needed,extra_imports=extra_imports,
                       soname_unchanged=soname0==soname1,old_needed=needed0,candidate_needed=needed1)
            row["static_gate_passed"] = alignment and not wx and not missing and not extra_needed and not extra_imports and defs0<=defs1 and soname0==soname1
            row["status"]="static_candidate_only" if row["static_gate_passed"] else "further_review_required"
            rows.append(row)
    assert len(rows)==10
    result={"baseline":BASE,"target_count":10,"candidate_count":sum(x["candidate_exists"] for x in rows),
        "static_candidate_pass_count":sum(x.get("static_gate_passed",False) for x in rows),
        "integrated_count":0,"remaining_packaged_findings":26,"rows":rows,
        "publication_approved":False,"status":"trial_only",
        "open_gates":["Exact historical transitive source provenance not established","Compare actual FFmpeg core build config and runtime behavior",
                       "Runtime and physical device tests","Third-party source, license and relinking review"]}
    (out/"FFMPEG-KIT-TRIAL.json").write_text(json.dumps(result,indent=2)+"\n")
    print("FFmpeg Kit trial:",result["target_count"],"targets;",result["static_candidate_pass_count"],"static candidates; no APK changes")
    for x in rows:
        print(x["entry"],x["status"],"alignment",x.get("alignment_16k_passed"))

if __name__=="__main__":
    main(*(pathlib.Path(x) for x in sys.argv[1:]))
