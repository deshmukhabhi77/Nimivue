"""Static comparison for the replacement JNI library; does not modify any APK."""
import collections
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import zipfile
from nimivue_16_1_audit import ABIS, elf

def symbols(tool, path, mode):
    s=subprocess.check_output([str(tool/"llvm-nm"),"--dynamic",mode,"--format=posix",str(path)],text=True)
    return {x.split()[0].split("@")[0] for x in s.splitlines() if x.strip()}

def dynamic(tool, path, tag):
    s=subprocess.check_output([str(tool/"llvm-readelf"),"-d",str(path)],text=True)
    return sorted(re.findall(r"\("+tag+r"\).*?\[([^\]]+)\]",s))

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main(baseline, stage, tool, evidence):
    prior=json.loads((evidence/"RELEASE-GATE-REPORT.json").read_text())
    report={}
    bridge={"freeStr","tsAddTrackers","tsInitLogCallback","tsStart","tsStop","tsWait"}
    jni={"Java_xyz_secozzi_torrserver_TorrServer_"+s for s in ("startServer","stopServer","wait","addTrackers","registerLogCallback")}
    for abi in ABIS:
        folder=stage/abi
        original=folder/"original.so"
        replacement=folder/"liblibrary.so"
        torr=folder/"libtorrserver.so"
        with zipfile.ZipFile(baseline/f"nimivue-{abi}-beta.apk") as z:
            for name,path in [("liblibrary.so",original),("libtorrserver.so",torr)]:
                entry=f"lib/{abi}/{name}"
                data=z.read(entry)
                assert sha(data)==prior["native_review"][entry]["sha256"]
                if path.exists(): assert path.read_bytes()==data
                else:path.write_bytes(data)
        defs_before=symbols(tool,original,"--defined-only")
        defs_after=symbols(tool,replacement,"--defined-only")
        required=defs_before & jni
        assert required==jni and required <= defs_after
        assert bridge <= symbols(tool,replacement,"--undefined-only")
        assert bridge <= symbols(tool,torr,"--defined-only")
        loads=elf(replacement.read_bytes(),abi)
        assert all(s["alignment_16k_passed"] and not s["writable_executable"] for s in loads)
        before=dynamic(tool,original,"NEEDED")
        after=dynamic(tool,replacement,"NEEDED")
        assert "libtorrserver.so" in after and not (set(after)-set(before)),(abi,before,after)
        assert dynamic(tool,original,"SONAME")==dynamic(tool,replacement,"SONAME")==["liblibrary.so"]
        report[abi]={"original_sha256":sha(original.read_bytes()),"candidate_sha256":sha(replacement.read_bytes()),
                     "torrserver_sha256":sha(torr.read_bytes()),"jni_methods":sorted(jni),"bridge_imports":sorted(bridge),
                     "old_needed":before,"new_needed":after,"old_export_count":len(defs_before),
                     "new_export_count":len(defs_after),"missing_non_jni_exports":sorted(defs_before-defs_after),
                     "load_segments":loads,"passed":True}
    (evidence/"JNI-ALIGNMENT-AND-ABI.json").write_text(json.dumps(report,indent=2)+"\n")
    print("PASS: all four candidate JNI wrappers preserve five JNI methods, six bridge functions and 16 KiB alignment")
    groups=collections.defaultdict(list)
    for item in prior["native_alignment_or_wx_findings"]:
        if item["entry"].endswith("/liblibrary.so"):continue
        for owner in item["owners"]:groups[owner].append(item["entry"])
    (evidence/"REMAINING-ALIGNMENT-GATES.json").write_text(json.dumps({
        "candidate_only":True,"integrated":False,"production_release_approved":False,
        "old_unique_findings":len(prior["native_alignment_or_wx_findings"]),
        "candidate_alignment_repairs":2,"remaining_if_integrated":dict(groups),
        "status":"Further source provenance, compatibility, security, license and physical-device review required"
    },indent=2)+"\n")

if __name__=="__main__":
    main(*(pathlib.Path(x) for x in sys.argv[1:]))
