#!/usr/bin/env python3
"""Private, deterministic 17.9.9 ARMv7 ADB kit builder. No device operation."""
import hashlib
import json
import pathlib
import stat
import sys
import zipfile

SOURCE = "71fcdd90d734b0ab7616d92d597475f90cdfd1bdb9ca1295a784c4e66ad7fd1a"
ORIGINAL = "4df8b2e81690dd1393a94f65c18b41e5b91494b10b21415823a94ab6bb81018a"
CANDIDATE = "3d32e37a745fd263c9391606e4cf11f0be1320e1108e72ad77fca88d6a486d0b"
MANIFEST = "9f91e9891152163aa421782b1c67dc4842f93dffc1274db8b4fb007d34272afe"
def sha(data):
    return hashlib.sha256(data).hexdigest()
def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
def put(z,name,data):
    assert "\\" not in name and not name.startswith("/") and ".." not in pathlib.PurePosixPath(name).parts
    i=zipfile.ZipInfo(name,(2026,12,17,0,0,0))
    i.create_system=3
    i.external_attr=(stat.S_IFREG|0o644)<<16
    i.compress_type=zipfile.ZIP_DEFLATED
    z.writestr(i,data,compresslevel=6)
def build(source,script,readme,out):
    assert digest(source)==SOURCE,"Prepared payload ZIP hash mismatch"
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(source) as inz:
        names=inz.namelist()
        assert len(names)==len(set(names))==53
        raw=inz.read("evidence/RUNTIME-PAYLOADS.json")
        assert sha(raw)==MANIFEST
        manifest=json.loads(raw)
        assert manifest["abi"]=="armeabi-v7a" and manifest["candidate_sha256"]==CANDIDATE
        assert manifest["old"]["libc++_shared.so"]==ORIGINAL and manifest["new"]["libc++_shared.so"]==CANDIDATE
        assert len(manifest["old"])==len(manifest["new"])==25 and manifest["old"].keys()==manifest["new"].keys()
        assert {n for n in manifest["old"] if manifest["old"][n]!=manifest["new"][n]}=={"libc++_shared.so"}
        expected={"runtime/consumers.txt","evidence/RUNTIME-PAYLOADS.json","evidence/CANDIDATE-PLAN.json"}
        for mode in ("old","new"):
            for filename,value in manifest[mode].items():
                assert filename and "/" not in filename and "\\" not in filename and filename not in {".",".."}
                name=f"runtime/{mode}/{filename}"
                expected.add(name)
                assert sha(inz.read(name))==value,name
        assert set(names)==expected
        assert inz.read("runtime/consumers.txt").decode().splitlines()==manifest["consumers"] and len(manifest["consumers"])==7
        provenance={"experiment":"17.9.9","source_run":50024738523,"successful_preparation_job":154206921087,
                    "source_commit":"872dbd3606a2ca4840cf65300d92dedccce4a780","source_artifact":17102370657,
                    "source_artifact_sha256":SOURCE,"manifest_sha256":MANIFEST,"original_armv7_sha256":ORIGINAL,
                    "candidate_armv7_sha256":CANDIDATE,"runtime_payload_files_verified":50,
                    "app_version_name":"1.0.1","app_version_code":2002,"physical_runtime_verified":False,
                    "apk_modified":False,"publication_approved":False}
        contents={}
        with zipfile.ZipFile(out,"w",allowZip64=False) as oz:
            for name in sorted(expected):
                data=inz.read(name);put(oz,name,data);contents[name]=sha(data)
            for name,data in [("Run-ARMv7-Test.ps1",script.read_bytes()),("README.txt",readme.read_bytes()),
                              ("KIT-PROVENANCE.json",(json.dumps(provenance,indent=2,sort_keys=True)+"\n").encode())]:
                put(oz,name,data);contents[name]=sha(data)
            put(oz,"KIT-SHA256SUMS.txt","".join(f"{value}  {name}\n" for name,value in sorted(contents.items())).encode())
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(contents)+1
        for name,value in contents.items(): assert sha(z.read(name))==value,name
    checksum=digest(out)
    out.with_suffix(out.suffix+".sha256.txt").write_text(f"{checksum}  {out.name}\n")
    print(f"PASS: kit saved, {out.stat().st_size} bytes, SHA-256 {checksum}, 50 authenticated native payload files. Physical runtime not executed.")
if __name__=="__main__":
    if len(sys.argv)!=5: raise SystemExit("Usage: <payload.zip> <script.ps1> <README.txt> <output.zip>")
    build(*(pathlib.Path(x) for x in sys.argv[1:]))
