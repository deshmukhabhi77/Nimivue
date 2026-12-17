"""Experiment 17.15.1: verify pinned native candidates, stage local tests, and replace only reviewed native entries."""
import hashlib,json,os,pathlib,re,shutil,subprocess,sys,tempfile,zipfile
from nimivue_16_1_audit import elf
from nimivue_16_4_integrate import file_hashes,is_signature,members,sha
from nimivue_17_10_64bit import KEEP,VARIANTS,APK,CERT,verify_apk,digest,write

P=pathlib.Path
BASE="c3166d5424f95814e3c412a4e562e9559bccc70c"
CANDIDATE_COMMIT="f22577fbbe884495cde66ed77f4556714a07b7be"
TARGETS={"libmpv.so","libplayer.so","libxml2.so"}
RUNTIME=TARGETS|{"libavcodec.so","libavdevice.so","libavfilter.so","libavformat.so","libavutil.so","libpostproc.so","libswresample.so","libswscale.so","libc++_shared.so"}
PINS={"libass":"e46aedea0a0d17da4c4ef49d84b94a7994664ab5","libplacebo":"1fd3c7bde7b943fe8985c893310b5269a09b46c5","freetype2":"42608f77f20749dd6ddc9e0536788eaad70ea4b5"}
def read(p):return json.loads(p.read_text())
def elf_ok(data,abi):
    loads=elf(data,abi)
    assert loads and all(x["alignment_16k_passed"] and not x["writable_executable"] for x in loads),(abi,"ELF gate")
def verify_inputs(base,artifacts,tools):
    report=read(base/"PACKAGED-NATIVE-REVIEW.json")
    assert report["commit"]==BASE and report["version_code"]==2002 and report["certificate_sha256"]==CERT and not report["publication_approved"]
    inv={(x["apk"],x["entry"]):x["sha256"] for x in report["native_inventory"]}
    assert len(inv)==92
    for v in VARIANTS:
        apk=base/APK(v);verify_apk(apk,v,tools,file_hashes(apk))
        with zipfile.ZipFile(apk) as z:
            native={n for n in z.namelist() if re.fullmatch(r"lib/[^/]+/[^/]+\.so",n)}
            assert native=={n for a,n in inv if a==apk.name}
            for n in native:
                data=z.read(n); assert sha(data)==inv[(apk.name,n)]
                elf_ok(data,n.split("/")[1])
    result={}
    for abi in sorted(KEEP):
        d=artifacts/abi;g=read(d/"GATE.json");review=read(d/"ABI-REVIEW.json")
        assert g["abi"]==abi and g["candidate_native_libraries"]==3 and g["pinned_build_inputs"] and g["baseline_ffmpeg_binaries_reused"]
        assert g["static_abi_gate"]=="PASS" and g["apk_integration"]=="NOT_RUN" and not g["publication_approved"] and g["version_code"]==2002
        assert set(review)==TARGETS
        receipts=read(d/"PINNED-SOURCE-RECEIPTS.json")
        assert all(receipts[k]["commit"]==v and all(not x.startswith(("-","+","U")) for x in receipts[k]["submodules"]) for k,v in PINS.items())
        cfg=(d/"MPV-config.h").read_text()
        for k in ("HAVE_ANDROID","HAVE_ANDROID_MEDIA_NDK","HAVE_EGL_ANDROID","HAVE_GL","HAVE_LIBASS","HAVE_LIBPLACEBO","HAVE_LUA","HAVE_OPENSLES"):
            assert re.search(r"(?m)^#define "+k+r"\s+1\s*$",cfg),(abi,k)
        c=d/"candidates"/abi
        assert {p.name for p in c.glob("*.so")}==TARGETS
        assert {p.name for p in (d/"runtime-libs").glob("*.so")}==RUNTIME
        candidate={}
        with zipfile.ZipFile(base/APK(abi)) as z:
            for name in sorted(RUNTIME):
                n=f"lib/{abi}/{name}"
                original=z.read(n);base_hash=sha(original)
                assert base_hash==inv[(APK(abi),n)]==inv[(APK("universal"),n)]
                runtime=d/"runtime-libs"/name
                if name in TARGETS:
                    r=review[name];data=(c/name).read_bytes()
                    assert r["baseline_sha256"]==base_hash
                    assert sha(data)==r["candidate_sha256"]==digest(runtime)
                    assert r["alignment_16k"] and r["same_soname"] and not r["missing_required_exports"] and not r["unknown_needed"]
                    elf_ok(data,abi);candidate[n]={"baseline_sha256":base_hash,"candidate_sha256":sha(data)}
                else:assert digest(runtime)==base_hash
        result[abi]={"candidates":candidate,"smoke_sha256":digest(d/"native-playback-smoke"),"runtime_hashes":{n:digest(d/"runtime-libs"/n) for n in sorted(RUNTIME)}}
    return result
def stage(base,artifacts,tools,out,stage_dir):
    result=verify_inputs(base,artifacts,tools);out.mkdir(parents=True,exist_ok=True)
    write(out/"RUNTIME-INPUTS.json",result)
    abi="x86_64"
    for label in ("baseline","candidate"):(stage_dir/label).mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(base/APK(abi)) as z:
        for n in sorted(RUNTIME):
            (stage_dir/"baseline"/n).write_bytes(z.read(f"lib/{abi}/{n}"))
            shutil.copy2(artifacts/abi/"runtime-libs"/n,stage_dir/"candidate"/n)
    shutil.copy2(artifacts/abi/"native-playback-smoke",stage_dir/"native-playback-smoke")
    print("PASS: exact six candidates, two ABI feature configurations and runtime FFmpeg byte identity verified; baseline and candidate smoke inputs staged")
def pack(base,artifacts,tools,runtime,out,evidence):
    inputs=verify_inputs(base,artifacts,tools)
    assert inputs==read(runtime/"RUNTIME-INPUTS.json")
    gate=read(runtime/"RUNTIME-PASS.json")
    assert gate["runtime"]=="PASS" and gate["inputs_sha256"]==digest(runtime/"RUNTIME-INPUTS.json") and gate["candidate_commit"]==CANDIDATE_COMMIT
    for label in ("baseline","candidate"):
        result=runtime/f"{label}-runtime.txt"
        assert "PASS: JNI library loaded, XML parser, local audio and video playback EOF" in result.read_text()
        assert gate["logs"][label]==digest(result)
    evidence.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
    expected={};inventory=[];count=0
    for v in VARIANTS:
        old=base/APK(v);original=file_hashes(old);wanted=dict(original);changed=set()
        with zipfile.ZipFile(old) as iz,tempfile.TemporaryDirectory(dir=out) as td:
            members(iz);raw=P(td)/"raw.apk"
            with zipfile.ZipFile(raw,"w",allowZip64=False) as oz:
                for e in iz.infolist():
                    n=e.filename
                    if is_signature(n):continue
                    data=iz.read(e)
                    if re.fullmatch(r"lib/[^/]+/[^/]+\.so",n):
                        abi,lib=n.split("/")[1:]
                        if lib in TARGETS:
                            r=inputs[abi]["candidates"][n]
                            assert sha(data)==r["baseline_sha256"]
                            data=(artifacts/abi/"candidates"/abi/lib).read_bytes()
                            assert sha(data)==r["candidate_sha256"]
                            changed.add(n);count+=1
                        elf_ok(data,abi)
                        inventory.append({"apk":APK(v),"entry":n,"sha256":sha(data),"baseline_sha256":original[n],"alignment_16k_passed":True,"writable_executable":False,"changed":n in changed})
                    wanted[n]=sha(data);oz.writestr(e,data)
            aligned=out/f"nimivue-{v}-unsigned.apk"
            subprocess.run([str(tools/"zipalign"),"-P","16","-f","4",str(raw),str(aligned)],check=True)
            subprocess.run([str(tools/"zipalign"),"-c","-P","16","4",str(aligned)],check=True)
            assert file_hashes(aligned)==wanted
        assert len(changed)==(6 if v=="universal" else 3)
        assert {n for n in original if original[n]!=wanted[n]}==changed and original.keys()==wanted.keys()
        assert original["AndroidManifest.xml"]==wanted["AndroidManifest.xml"]
        expected[v]=wanted
    assert count==12 and len(inventory)==92
    write(evidence/"EXPECTED-ENTRIES.json",expected);write(evidence/"REPLACEMENT-INVENTORY.json",inventory)
    shutil.copy2(runtime/"RUNTIME-PASS.json",evidence/"RUNTIME-PASS.json")
    shutil.copy2(runtime/"RUNTIME-INPUTS.json",evidence/"RUNTIME-INPUTS.json")
    print("PASS: exactly 12 packaged entries (six unique ABI candidates) replaced; all app code, resources, manifests and other native payloads byte-identical")
def signed(base,tools,out,evidence):
    expected=read(evidence/"EXPECTED-ENTRIES.json");rows=read(evidence/"REPLACEMENT-INVENTORY.json")
    assert len(rows)==92 and sum(r["changed"] for r in rows)==12
    assets=[]
    for v in VARIANTS:
        apk=out/APK(v);verify_apk(apk,v,tools,expected[v])
        assert (base/APK(v)).is_file()
        assets.append({"name":apk.name,"size":apk.stat().st_size,"digest":"sha256:"+digest(apk)})
    report={"experiment":"17.15.1","commit":os.environ["GITHUB_SHA"],"baseline_commit":BASE,"candidate_commit":CANDIDATE_COMMIT,
            "native_inventory":rows,"remaining_packaged_elf_findings":0,"version":"1.0.1","version_code":2002,"certificate_sha256":CERT,"license_status":"review_required","physical_device_runtime_status":"not_run","x86_64_native_local_playback_status":"PASS","controlled_ota_status":"separate_required_job","publication_approved":False}
    write(out/"PACKAGED-NATIVE-REVIEW.json",report);write(evidence/"RELEASE-GATE-REPORT.json",report)
    write(out/"OTA-RELEASE-PLAN.json",{"tag_name":"nimivue-beta-2002","name":"Nimivue 1.0.1","version_code":2002,"source_commit":os.environ["GITHUB_SHA"],"draft":True,"prerelease":True,"publication_approved":False,"assets":sorted([a for a in assets if a["name"] in {APK(x) for x in KEEP}],key=lambda a:a["name"]),"unsupported_abis":["armeabi-v7a","x86"],"universal_ota_asset_allowed":False,"same_version_ota_allowed":False})
    write(evidence/"SIGNED-APK-SIZES.json",assets)
    print("PASS: all three private candidate APKs validated with original permanent signing and exact expected payload hashes")
if __name__=="__main__":
    action=sys.argv[1];args=[P(x) for x in sys.argv[2:]]
    {"stage":stage,"pack":pack,"signed":signed}[action](*args)
