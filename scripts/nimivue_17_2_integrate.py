"""17.2: integrate only independently rebuilt JNI bridge; never publish."""
import argparse
import collections
import hashlib
import json
import os
import pathlib
import subprocess
import tempfile
import zipfile

from nimivue_16_1_audit import ABIS, elf
from nimivue_16_4_integrate import file_hashes, is_signature, members, sha

BASE = "047d4dbe82425c9b436eb7a00aab4849be8678c9"
CERT = "9920ebb17fcad8b086b7f1d482c67d8878de7db69aacc4adfa37f2b76b45b33c"

def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def prepare(base, stage, prior, out, tools):
    original = json.loads((prior / "RELEASE-GATE-REPORT.json").read_text())
    trial = json.loads((prior / "isolated-16-6-trial/JNI-ALIGNMENT-AND-ABI.json").read_text())
    new = json.loads((out / "JNI-ALIGNMENT-AND-ABI.json").read_text())
    assert original["candidate_source"] == BASE and original["status"] == "review_required"
    assert len(original["native_alignment_or_wx_findings"]) == 28
    assert set(new) == set(trial) == set(ABIS)
    for abi in ABIS:
        a,b = new[abi],trial[abi]
        assert a["passed"] and b["passed"] and not a["missing_non_jni_exports"]
        for key in ("original_sha256","candidate_sha256","torrserver_sha256","jni_methods","bridge_imports","new_needed"):
            assert a[key] == b[key], (abi,key)
        assert a["original_sha256"] == original["native_review"][f"lib/{abi}/liblibrary.so"]["sha256"]
        assert a["torrserver_sha256"] == original["native_review"][f"lib/{abi}/libtorrserver.so"]["sha256"]
        data = (stage/abi/"liblibrary.so").read_bytes()
        assert sha(data) == a["candidate_sha256"]
        assert all(x["alignment_16k_passed"] and not x["writable_executable"] for x in elf(data,abi))
    out.mkdir(parents=True, exist_ok=True)
    work = out.parent/"unsigned-apks"
    work.mkdir(exist_ok=True)
    hashes = {}
    for variant in ("universal", *ABIS):
        apk = base/f"nimivue-{variant}-beta.apk"
        expected = file_hashes(apk)
        wanted = set(ABIS) if variant=="universal" else {variant}
        replacements = {f"lib/{abi}/liblibrary.so":abi for abi in wanted}
        assert {n for n in expected if n.endswith("/liblibrary.so")} == set(replacements)
        for name,abi in replacements.items():
            assert expected[name] == new[abi]["original_sha256"]
            expected[name] = new[abi]["candidate_sha256"]
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            raw = pathlib.Path(tmp)/"raw.apk"
            aligned = work/f"nimivue-{variant}-unsigned.apk"
            with zipfile.ZipFile(apk) as source, zipfile.ZipFile(raw,"w",allowZip64=False) as dest:
                members(source)
                for entry in source.infolist():
                    if is_signature(entry.filename):
                        continue
                    abi = replacements.get(entry.filename)
                    payload = (stage/abi/"liblibrary.so").read_bytes() if abi else source.read(entry)
                    dest.writestr(entry,payload)
            subprocess.run([str(tools/"zipalign"),"-P","16","-f","4",str(raw),str(aligned)],check=True)
            subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(aligned)],check=True)
            assert file_hashes(aligned)==expected
        hashes[variant]=expected
    write(out/"INTEGRATED-APK-ENTRIES.json",hashes)
    print("PASS: all five unsigned APKs differ only in authenticated JNI wrapper entries")

def verify(base, stage, prior, out, tools):
    old = json.loads((prior/"RELEASE-GATE-REPORT.json").read_text())
    expected = json.loads((out/"INTEGRATED-APK-ENTRIES.json").read_text())
    trial = json.loads((out/"JNI-ALIGNMENT-AND-ABI.json").read_text())
    folder = out.parent/"nimivue-beta"
    records = []
    findings = {}
    assets = []
    for variant, hashes in expected.items():
        apk = folder/f"nimivue-{variant}-beta.apk"
        assert file_hashes(apk)==hashes
        subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(apk)],check=True)
        with zipfile.ZipFile(apk) as z:
            for entry in sorted(members(z)):
                if not entry.startswith("lib/") or not entry.endswith(".so"):
                    continue
                abi = entry.split("/")[1]
                b=z.read(entry)
                loads=elf(b,abi)
                row={"apk":apk.name,"entry":entry,"sha256":sha(b),"alignment_16k_passed":all(x["alignment_16k_passed"] for x in loads),
                    "writable_executable":any(x["writable_executable"] for x in loads)}
                records.append(row)
                if entry.endswith("/liblibrary.so"):
                    assert row["sha256"]==trial[abi]["candidate_sha256"]
                    assert row["alignment_16k_passed"] and not row["writable_executable"]
                else:
                    assert row["sha256"]==old["native_review"][entry]["sha256"]
                if variant!="universal" and (not row["alignment_16k_passed"] or row["writable_executable"]):
                    findings[entry]=row
        size=apk.stat().st_size
        assert 0<size<=300*1024*1024
        assets.append({"name":apk.name,"size":size,"digest":"sha256:"+digest(apk)})
    old_findings={x["entry"]:x for x in old["native_alignment_or_wx_findings"]}
    assert set(findings)=={entry for entry in old_findings if not entry.endswith("/liblibrary.so")}
    assert len(findings)==26 and len(records)==184
    groups=collections.defaultdict(list)
    for entry in sorted(findings):
        for owner in old_findings[entry]["owners"]:
            groups[owner].append(entry)
    report={"base_app_source":BASE,"experiment_commit":os.environ["GITHUB_SHA"],"original_findings":28,"resolved_findings":2,
      "remaining_findings":len(findings),"remaining_by_dependency":dict(groups),
      "apk_count":len(assets),"native_inventory":records,"publication_approved":False,
      "status":"partial_remediation_review_required",
      "license_status":"review_required",
      "open_gates":["Remaining dependency source and alignment remediation","Full corresponding-source and license review","Physical-device functional and playback testing"]}
    write(out/"RELEASE-GATE-REPORT.json",report)
    write(folder/"OTA-RELEASE-PLAN.json",{"tag_name":"nimivue-beta-2002","name":"Nimivue 1.0.1","version_code":2002,
      "source_commit":os.environ["GITHUB_SHA"],"base_app_source":BASE,"draft":True,"prerelease":True,"publication_approved":False,"assets":sorted(assets,key=lambda x:x["name"])})
    write(folder/"PACKAGED-NATIVE-REVIEW.json",report)
    print("PASS: exact signed candidate verification; 28 -> 26 findings; publication approval remains false")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["prepare","verify"])
    for arg in ("base","stage","prior","out","tools"):
        p.add_argument(arg,type=pathlib.Path)
    a=p.parse_args()
    (prepare if a.mode=="prepare" else verify)(a.base,a.stage,a.prior,a.out,a.tools)
