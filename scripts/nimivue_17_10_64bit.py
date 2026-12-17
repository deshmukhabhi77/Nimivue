"""Experiment 17.10: retire 32-bit APK payloads, without changing retained code."""
import argparse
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

BASE = "9b0403509894fee6c6c610611b18932809c92704"
CERT = "9920ebb17fcad8b086b7f1d482c67d8878de7db69aacc4adfa37f2b76b45b33c"
KEEP = {"arm64-v8a", "x86_64"}
DROP = {"armeabi-v7a", "x86"}
VARIANTS = ("universal", "arm64-v8a", "x86_64")
ALL_VARIANTS = (*VARIANTS, "armeabi-v7a", "x86")
APK = lambda variant: f"nimivue-{variant}-beta.apk"

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")

def command(*args):
    return subprocess.check_output([str(a) for a in args], text=True)

def abis(hashes):
    return {n.split("/")[1] for n in hashes if re.fullmatch(r"lib/[^/]+/[^/]+\.so", n)}

def removed(name):
    return name.startswith("lib/") and len(name.split("/")) >= 3 and name.split("/")[1] in DROP

def verify_apk(path, variant, tools, wanted):
    assert file_hashes(path) == wanted, path
    cert = command(tools/"apksigner", "verify", "--print-certs", path)
    assert re.findall(r"(?m)^Signer #\d+ certificate SHA-256 digest: (\w+)$", cert) == [CERT]
    badging = command(tools/"aapt", "dump", "badging", path)
    package = badging.splitlines()[0]
    for token in ("name='com.dhiyugata.nimivue.beta'", "versionCode='2002'", "versionName='1.0.1'"):
        assert token in package, package
    assert "application-label:'Nimivue'" in badging.splitlines()
    assert not re.search(r"(?m)^application-debuggable", badging)
    native = re.findall(r"'([^']+)'", next(l for l in badging.splitlines() if l.startswith("native-code:")))
    assert set(native) == (KEEP if variant=="universal" else {variant}), native
    subprocess.run([str(tools/"zipalign"), "-c", "-P", "16", "4", str(path)], check=True)
    assert 0 < path.stat().st_size <= 300 * 1024 * 1024

def prepare(base, out, evidence, tools):
    report = json.loads((base/"PACKAGED-NATIVE-REVIEW.json").read_text())
    assert report["experiment_commit"] == BASE and report["remaining_findings"] == 2
    assert not report["publication_approved"]
    findings = {n for rows in report["remaining_by_dependency"].values() for n in rows}
    assert findings == {"lib/armeabi-v7a/libc++_shared.so", "lib/x86/libc++_shared.so"}
    prior = {(r["apk"],r["entry"]):r for r in report["native_inventory"]}
    assert len(prior) == len(report["native_inventory"]) == 184
    hashes = {v:file_hashes(base/APK(v)) for v in ALL_VARIANTS}
    assert abis(hashes["universal"]) == KEEP | DROP
    for variant in ALL_VARIANTS:
        if variant != "universal":
            assert abis(hashes[variant]) == {variant}
        with zipfile.ZipFile(base/APK(variant)) as z:
            for n in sorted(members(z)):
                if not re.fullmatch(r"lib/[^/]+/[^/]+\.so", n):
                    continue
                r = prior[(APK(variant), n)]
                data = z.read(n)
                assert sha(data) == r["sha256"] == hashes[variant][n]
                if variant != "universal":
                    assert hashes["universal"][n] == r["sha256"]
    expected = {n:h for n,h in hashes["universal"].items() if not removed(n)}
    dropped = {n:h for n,h in hashes["universal"].items() if removed(n)}
    assert abis(expected) == KEEP
    assert {n for n in dropped if n.endswith(".so")} == {n for n in hashes["universal"] if n.startswith("lib/") and n.split("/")[1] in DROP and n.endswith(".so")}
    assert len([n for n in dropped if n.endswith(".so")]) == 46
    out.mkdir(parents=True, exist_ok=True)
    unsigned = out.parent/"unsigned-universal.apk"
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        raw = pathlib.Path(td)/"raw.apk"
        with zipfile.ZipFile(base/APK("universal")) as iz, zipfile.ZipFile(raw,"w",allowZip64=False) as oz:
            members(iz)
            for entry in iz.infolist():
                if not is_signature(entry.filename) and not removed(entry.filename):
                    oz.writestr(entry, iz.read(entry))
        subprocess.run([str(tools/"zipalign"),"-P","16","-f","4",str(raw),str(unsigned)],check=True)
        subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(unsigned)],check=True)
    assert file_hashes(unsigned) == expected
    assert unsigned.stat().st_size < (base/APK("universal")).stat().st_size
    for abi in KEEP:
        shutil.copy2(base/APK(abi),out/APK(abi))
        assert digest(out/APK(abi)) == digest(base/APK(abi))
        verify_apk(out/APK(abi), abi, tools, hashes[abi])
    rows=[]
    for variant,apk,wanted in [("universal",unsigned,expected),*((a,out/APK(a),hashes[a]) for a in sorted(KEEP))]:
        with zipfile.ZipFile(apk) as z:
            for n in sorted(wanted):
                if not re.fullmatch(r"lib/[^/]+/[^/]+\.so",n):
                    continue
                abi=n.split("/")[1]
                assert abi in KEEP
                data=z.read(n)
                loads=elf(data,abi)
                assert loads and all(x["alignment_16k_passed"] and not x["writable_executable"] for x in loads),(variant,n)
                assert sha(data)==prior[(APK(variant),n)]["sha256"],(variant,n)
                rows.append({"apk":APK(variant),"entry":n,"sha256":sha(data),"alignment_16k_passed":True,"writable_executable":False})
    assert len(rows)==92
    write(evidence/"EXPECTED-ENTRIES.json",{"universal":expected, **{a:hashes[a] for a in KEEP}})
    write(evidence/"DROPPED-32BIT-ENTRIES.json",dropped)
    write(evidence/"RETAINED-ELF-INVENTORY.json",rows)
    print("PASS: precisely 46 legacy native entries retired, all 92 retained native APK entries verified; 0 retained ELF findings. Signing and OTA pending.")

def verify(base,out,evidence,tools):
    expected=json.loads((evidence/"EXPECTED-ENTRIES.json").read_text())
    assert set(expected)==set(VARIANTS)
    assert {p.name for p in out.glob("*.apk")}=={APK(v) for v in VARIANTS}
    assets=[]
    records=[]
    for v in VARIANTS:
        apk=out/APK(v)
        verify_apk(apk,v,tools,expected[v])
        if v in KEEP:
            assert digest(apk)==digest(base/APK(v))
        old_size=(base/APK(v)).stat().st_size
        if v=="universal":
            assert apk.stat().st_size<old_size
        records.append({"variant":v,"baseline_bytes":old_size,"candidate_bytes":apk.stat().st_size})
        assets.append({"name":apk.name,"size":apk.stat().st_size,"digest":"sha256:"+digest(apk)})
    write(evidence/"APK-SIZES.json", records)
    report={"experiment":"17.10","experiment_commit":os.environ["GITHUB_SHA"],"base_app_source":BASE,
            "supported_abis":sorted(KEEP),"retired_abis":sorted(DROP),
            "apk_count":3,"native_inventory":json.loads((evidence/"RETAINED-ELF-INVENTORY.json").read_text()),
            "previous_findings":2,"remaining_findings_for_packaged_abis":0,
            "finding_disposition":"Retired with unsupported 32-bit ABIs, not fixed on those ABIs",
            "app_code_recompiled":False,"arm64_and_x86_64_apks_byte_identical":True,
            "license_status":"review_required","physical_device_runtime_status":"not_run",
            "controlled_ota_status":"separate_required_job","publication_approved":False}
    write(out/"PACKAGED-NATIVE-REVIEW.json",report)
    write(evidence/"RELEASE-GATE-REPORT.json",report)
    # Never offer a universal fallback to the existing 32-bit updater. Keep
    # the universal APK as a private sideload/test artifact, not an OTA asset.
    ota=[a for a in assets if a["name"] in {APK(x) for x in KEEP}]
    assert len(ota)==2
    write(out/"OTA-RELEASE-PLAN.json",{"tag_name":"nimivue-beta-2002","name":"Nimivue 1.0.1","version_code":2002,
          "source_commit":os.environ["GITHUB_SHA"],"base_app_source":BASE,
          "draft":True,"prerelease":True,"publication_approved":False,
          "assets":sorted(ota,key=lambda a:a["name"]),"unsupported_abis":sorted(DROP),
          "universal_ota_asset_allowed":False})
    print("PASS: signed candidates match original retained bytes; OTA plan has exactly two 64-bit-specific assets; no publication.")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=["prepare","verify"])
    for name in ("baseline","output","evidence","tools"):
        p.add_argument(name,type=pathlib.Path)
    a=p.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True)
    {"prepare":prepare,"verify":verify}[a.stage](a.baseline,a.output,a.evidence,a.tools)
