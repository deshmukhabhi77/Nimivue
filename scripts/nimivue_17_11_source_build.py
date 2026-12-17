"""Experiment 17.11: compare a fresh Gradle build and reuse authenticated 64-bit native inputs."""
import argparse
import csv
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import zipfile
from nimivue_16_1_audit import elf
from nimivue_16_4_integrate import file_hashes, is_signature, members, sha
from nimivue_17_10_64bit import KEEP, VARIANTS, APK, CERT, abis, verify_apk, digest, write

BASE = "418d29149c1bc93a63cac1be43f12614cad2f734"
def so(n):
    return bool(re.fullmatch(r"lib/[^/]+/[^/]+\.so",n))
def check_variants(path, wanted, variant):
    assert abis(wanted)==(KEEP if variant=="universal" else {variant}),path
    assert all(n.split("/")[1] in KEEP for n in wanted if n.startswith("lib/") and so(n))
def build(raw,base,original,out,evidence,tools):
    report=json.loads((base/"PACKAGED-NATIVE-REVIEW.json").read_text())
    assert report["experiment_commit"]==BASE and report["remaining_findings_for_packaged_abis"]==0
    assert report["publication_approved"] is False
    verified={(r["apk"],r["entry"]):r["sha256"] for r in report["native_inventory"]}
    assert len(verified)==92
    with (original/"NATIVE-LIBRARIES.tsv").open() as f:
        orig={(r["apk"],r["native_entry"]):r["sha256"] for r in csv.DictReader(f,delimiter="\t")}
    assert len(orig)==184
    assert {p.name for p in raw.glob("*.apk")}=={f"app-{v}-preview.apk" for v in VARIANTS}
    out.mkdir(parents=True,exist_ok=True)
    inventory=[]
    expected={}
    differences={}
    for v in VARIANTS:
        apk=raw/f"app-{v}-preview.apk"
        baseapk=base/APK(v)
        fresh=file_hashes(apk)
        previous=file_hashes(baseapk)
        check_variants(apk,fresh,v)
        check_variants(baseapk,previous,v)
        assert {n for n in fresh if so(n)}=={n for n in previous if so(n)}
        changed_names=sorted(set(fresh)^set(previous))
        changed_payloads=sorted(n for n in fresh.keys() & previous.keys() if not so(n) and fresh[n]!=previous[n])
        differences[v]={"only_in_fresh":sorted(set(fresh)-set(previous)),"only_in_baseline":sorted(set(previous)-set(fresh)),"non_native_byte_differences":changed_payloads}
        write(evidence/"SOURCE-APK-DIFFERENCES.json",differences)
        # Fresh code is expected to have new generated build identity. No added or
        # lost payload names or manifest changes are accepted without review.
        assert not changed_names,(v,changed_names)
        assert fresh["AndroidManifest.xml"]==previous["AndroidManifest.xml"],"Manifest drift"
        assert fresh.keys()==previous.keys()
        target=dict(fresh)
        with zipfile.ZipFile(apk) as iz, zipfile.ZipFile(baseapk) as bz, tempfile.TemporaryDirectory(dir=out) as td:
            members(iz);members(bz)
            temp=pathlib.Path(td)/"raw.apk"
            with zipfile.ZipFile(temp,"w",allowZip64=False) as oz:
                for entry in iz.infolist():
                    n=entry.filename
                    if is_signature(n):continue
                    if so(n):
                        original_sha=orig[(APK(v),n)]
                        assert fresh[n]==original_sha,(v,n,"Fresh native differs from authenticated original")
                        data=bz.read(n)
                        assert sha(data)==previous[n]==verified[(APK(v),n)],(v,n)
                        abi=n.split("/")[1]
                        loads=elf(data,abi)
                        assert loads and all(x["alignment_16k_passed"] and not x["writable_executable"] for x in loads)
                        target[n]=sha(data)
                        inventory.append({"apk":APK(v),"entry":n,"fresh_original_sha256":original_sha,"sha256":sha(data),"alignment_16k_passed":True,"writable_executable":False})
                    else:
                        data=iz.read(entry)
                    oz.writestr(entry,data)
            aligned=out/f"nimivue-{v}-unsigned.apk"
            subprocess.run([str(tools/"zipalign"),"-P","16","-f","4",str(temp),str(aligned)],check=True)
            subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(aligned)],check=True)
            assert file_hashes(aligned)==target
            assert 0<aligned.stat().st_size<300*1024*1024
        expected[v]=target
    assert len(inventory)==92
    write(evidence/"EXPECTED-ENTRIES.json",expected)
    write(evidence/"RESTORED-NATIVE-INVENTORY.json",inventory)
    print("PASS: fresh source APKs retain exact manifest and payload entry inventory; authenticated 92 retained native entries restored; all 64-bit ELF checks passed")
def signed(base,out,evidence,tools):
    expected=json.loads((evidence/"EXPECTED-ENTRIES.json").read_text())
    rows=json.loads((evidence/"RESTORED-NATIVE-INVENTORY.json").read_text())
    assert set(expected)==set(VARIANTS) and len(rows)==92
    assets=[]
    for v in VARIANTS:
        apk=out/APK(v)
        verify_apk(apk,v,tools,expected[v])
        assets.append({"name":apk.name,"size":apk.stat().st_size,"digest":"sha256:"+digest(apk)})
    report={"experiment":"17.11","commit":os.environ["GITHUB_SHA"],"baseline_commit":BASE,"source_app_build_executed":True,
            "native_inventory":rows,"remaining_packaged_elf_findings":0,"version":"1.0.1","version_code":2002,
            "certificate_sha256":CERT,"license_status":"review_required","physical_device_runtime_status":"not_run",
            "controlled_ota_status":"separate_required_job","publication_approved":False}
    write(out/"PACKAGED-NATIVE-REVIEW.json",report);write(evidence/"RELEASE-GATE-REPORT.json",report)
    write(out/"OTA-RELEASE-PLAN.json",{"tag_name":"nimivue-beta-2002","name":"Nimivue 1.0.1","version_code":2002,"source_commit":os.environ["GITHUB_SHA"],
        "base_app_source":BASE,"draft":True,"prerelease":True,"publication_approved":False,
        "assets":sorted([a for a in assets if a["name"] in {APK(x) for x in KEEP}],key=lambda a:a["name"]),"unsupported_abis":["armeabi-v7a","x86"],"universal_ota_asset_allowed":False})
    write(evidence/"SIGNED-APK-SIZES.json",assets)
    print("PASS: all three fresh-source candidates permanently signed; verified manifest identity and reviewed native inventory")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="stage",required=True)
    for name,args in (("build",("raw","base","original","out","evidence","tools")),("signed",("base","out","evidence","tools"))):
        s=sub.add_parser(name)
        for arg in args:s.add_argument(arg,type=pathlib.Path)
    a=p.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True)
    if a.stage=="build":build(a.raw,a.base,a.original,a.out,a.evidence,a.tools)
    else:signed(a.base,a.out,a.evidence,a.tools)
