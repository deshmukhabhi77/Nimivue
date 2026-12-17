"""Experiment 17.16: prepare an ARM64 physical-device test kit and updated source review."""
import hashlib,json,pathlib,re,shutil,sys,zipfile
from nimivue_16_1_audit import elf
from nimivue_16_4_integrate import file_hashes,sha
from nimivue_17_10_64bit import KEEP,VARIANTS,APK,CERT,verify_apk,digest,write
from nimivue_17_15_1_runtime_integration import verify_inputs, RUNTIME, TARGETS
import nimivue_17_12_native_provenance as prov
import nimivue_17_13_linked_sources as linked
P=pathlib.Path
SIGNED_COMMIT="cb0d9006ffe312f34870f1d3a201f4a411a57e82"
CANDIDATE_COMMIT="f22577fbbe884495cde66ed77f4556714a07b7be"
BASE="c3166d5424f95814e3c412a4e562e9559bccc70c"
ARTIFACTS=[
 ("17.11 signed baseline",17111195165,"200bf2442adbe88163eba55ecd79863394a35f1314d6c5a93f1cdcdadb37c782",BASE),
 ("17.14 prior source dossier",17113046389,"959fe9ce14302981e16af8cf8850e0de8f5c4680089b92cdd8c91216277286d1","4ab2bfbc384076631bdb4aa5ca41770da8ff2da6"),
 ("17.15 ARM64 build",17116118330,"00becb2916c28c6eebbdcf76bbccd231ae180f1278117374795d0adbd7c8137f",CANDIDATE_COMMIT),
 ("17.15 x86_64 build",17129125988,"fefd449269e926e7b5a4dc278d2dcc1886ffa2dac9f0bffa8db2609338cbb740",CANDIDATE_COMMIT),
 ("17.15.1 signed test APKs",17130796273,"ef30d1c7788c4e74d343a60600f01cc6b61b1b6a71fbd063ef7c7a31b01e3893",SIGNED_COMMIT),
 ("17.15.1 native runtime",17131215239,"7c421797501dab2f6de404d1f56f22cae711f43568cf303fb22d28a57af0edad",SIGNED_COMMIT),
 ("17.15.1 integration evidence",17130881143,"7fcfcf5a644f1ed3df9e69ff7bbe91074581b06b14082d626463faa5859e3a44",SIGNED_COMMIT),
 ("17.15.1 controlled OTA",17129304112,"f9a5f228e2b6a480e484f0faa3d856630db908c4791c91458538afc6d90e8adf",SIGNED_COMMIT)]
def read(p):return json.loads(p.read_text())
def checksum_tree(root):
    files=sorted(p for p in root.rglob("*") if p.is_file() and p.name!="SHA256SUMS.txt")
    (root/"SHA256SUMS.txt").write_text("".join(f"{digest(p)}  {p.relative_to(root).as_posix()}\n" for p in files))
def main(root,kit,dossier,tools,fixtures,repo):
    kit.mkdir(parents=True,exist_ok=True);dossier.mkdir(parents=True,exist_ok=True)
    base=root/"base";apks=root/"signed";arts=root/"candidates";runtime=root/"runtime";integration=root/"integration";ota=root/"ota"
    inputs=verify_inputs(base,arts,tools)
    prior=read(runtime/"RUNTIME-INPUTS.json");assert inputs==prior
    g=read(runtime/"RUNTIME-PASS.json");assert g["runtime"]=="PASS" and g["candidate_commit"]==CANDIDATE_COMMIT and g["inputs_sha256"]==digest(runtime/"RUNTIME-INPUTS.json")
    for name in ("baseline","candidate"):
        f=runtime/(name+"-runtime.txt")
        assert digest(f)==g["logs"][name] and "PASS: JNI library loaded, XML parser, local audio and video playback EOF" in f.read_text()
    ota_result=(ota/"result.txt").read_text()
    for marker in ("PASS: real background update notification","PASS: wrong SHA-256 rejected","PASS: Android installed higher version without uninstall","PASS: app-private sentinel, shared preferences and UID preserved","PASS: direct update shortcut from More menu","PASS: same version not offered again","PASS: synthetic SQLite database byte-for-byte and row preservation across actual OTA installer"):
        assert marker in ota_result,marker
    report=read(apks/"PACKAGED-NATIVE-REVIEW.json")
    assert report==read(integration/"RELEASE-GATE-REPORT.json")
    assert report["commit"]==SIGNED_COMMIT and report["baseline_commit"]==BASE and report["candidate_commit"]==CANDIDATE_COMMIT
    assert report["certificate_sha256"]==CERT and report["version_code"]==2002 and report["version"]=="1.0.1" and report["remaining_packaged_elf_findings"]==0 and not report["publication_approved"]
    inv={(r["apk"],r["entry"]):r for r in report["native_inventory"]};assert len(inv)==92 and sum(r["changed"] for r in inv.values())==12
    for variant in VARIANTS:
        before=file_hashes(base/APK(variant));after=file_hashes(apks/APK(variant))
        assert before.keys()==after.keys()
        verify_apk(apks/APK(variant),variant,tools,after)
        changed={n for n in before if before[n]!=after[n]}
        expected={n for a,n in inv if a==APK(variant) and inv[(a,n)]["changed"]}
        assert changed==expected and len(changed)==(6 if variant=="universal" else 3)
        with zipfile.ZipFile(apks/APK(variant)) as z:
            for (a,n),r in inv.items():
                if a!=APK(variant):continue
                data=z.read(n);abi=n.split("/")[1]
                assert sha(data)==r["sha256"]==after[n] and before[n]==r["baseline_sha256"]
                loads=elf(data,abi);assert loads and all(x["alignment_16k_passed"] and not x["writable_executable"] for x in loads)
    # Physical kit: byte-identical runtimes from both signed APKs, no new build.
    dirs={label:kit/"runtime"/label for label in ("baseline","candidate")}
    for d in dirs.values():d.mkdir(parents=True)
    abi="arm64-v8a";arm=arts/abi
    for label,src in (("baseline",base),("candidate",apks)):
        with zipfile.ZipFile(src/APK(abi)) as z:
            for n in sorted(RUNTIME):
                data=z.read(f"lib/{abi}/{n}");(dirs[label]/n).write_bytes(data)
                if label=="candidate":assert sha(data)==inputs[abi]["runtime_hashes"][n]
        shutil.copy2(arm/"native-playback-smoke",dirs[label]/"native-playback-smoke")
        assert digest(dirs[label]/"native-playback-smoke")==inputs[abi]["smoke_sha256"]
        for n in ("audio.wav","video.mp4"):shutil.copy2(fixtures/n,dirs[label]/n)
    (kit/"apk").mkdir();apk=kit/"apk/Nimivue-1.0.1-2002-ARM64-test.apk"
    shutil.copy2(apks/APK(abi),apk);assert digest(apk)==digest(apks/APK(abi))
    for f in ("Run-ARM64-Test.ps1","README-ARM64-TEST.md"):shutil.copy2(repo/"docs/nimivue-17-16"/f,kit/f)
    metadata={"version":"1.0.1","version_code":2002,"app_package":"com.dhiyugata.nimivue.beta","apk_sha256":digest(apk),"apk_certificate_sha256":CERT,"candidate_commit":SIGNED_COMMIT,"native_candidate_commit":CANDIDATE_COMMIT,"scope":"Physical ARM64 local WAV/H264 media decode EOF, native JNI loader and XML parser. No installed app modification by the script.","physical_runtime":"NOT_RUN","publication_approved":False}
    write(kit/"KIT-METADATA.json",metadata)
    checksum_tree(kit)
    # Source review: retain complete new per-ABI source snapshot and build receipts.
    previous=root/"17.14.zip"
    with zipfile.ZipFile(previous) as z:
        old_gate=json.loads(z.read("LICENSE-GATE.json"));matrix=json.loads(z.read("NATIVE-LICENSE-MATRIX-FINAL-REVIEW.json"))
        assert old_gate["previous_rebuild_archives_recovered_exact"]==34 and old_gate["remaining_targeted_corresponding_source_review_entries"]==14 and not old_gate["publication_approved"]
        prior_dir=dossier/"prior-17.14";prior_dir.mkdir()
        for n in ("LICENSE-GATE.json","PRODUCTION-COMPLIANCE-REVIEW.md","SOURCE-MATERIAL-SHA256SUMS.txt","EARLIER-REBUILD-SOURCE-RECOVERY.json","MPV-FLOATING-DEPENDENCY-REVIEW.json"):
            (prior_dir/n).write_bytes(z.read(n))
    notices=dossier/"notices";notices.mkdir()
    source_archive_inventory={}
    for abi in sorted(KEEP):
        src=arts/abi;dest=dossier/"pinned-mpv-sources"/abi;dest.mkdir(parents=True)
        configs=dossier/"build-evidence"/abi;configs.mkdir(parents=True)
        receipts=read(src/"PINNED-SOURCE-RECEIPTS.json")
        archives={}
        for n,r in sorted(receipts.items()):
            a=src/"source-inputs"/(n+".tar.gz")
            expected=r.get("archive_sha256",r.get("sha256"));assert expected and digest(a)==expected
            b=dest/a.name;shutil.copy2(a,b);assert digest(b)==expected
            archives[n]={"sha256":expected,"path":str(b.relative_to(dossier)),"notice_inventory":prov.describe_tar(b,notices)}
        source_archive_inventory[abi]=archives
        for n in ("PINNED-SOURCE-RECEIPTS.json","GATE.json","ABI-REVIEW.json","TOOLCHAIN-VERSIONS.txt","NDK-source.properties","DEPINFO-original.sh.txt","DEPINFO-rebuilt.sh.txt","BUILDALL-original.sh.txt","BUILDALL-rebuilt.sh.txt","crossfile.txt","config.mak","MPV-config.h","MPV-intro-buildoptions.json","MPV-intro-dependencies.json","MPV-FEATURE-CHECK.json"):
            f=src/n
            if f.is_file():shutil.copy2(f,configs/n)
        for f in src.glob("NDK-NOTICE*"):
            if f.is_file():shutil.copy2(f,configs/f.name)
    write(dossier/"MPV-SOURCE-AND-NOTICE-INVENTORY.json",source_archive_inventory)
    shutil.copy2(repo/"scripts/nimivue_17_15_mpv_rebuild.py",dossier/"nimivue_17_15_mpv_rebuild.py")
    new_rows={n:r for (a,n),r in inv.items() if a==APK("universal")}
    assert len(matrix)==len(new_rows)==46
    changed=0
    for row in matrix:
        n=row["entry"];r=new_rows[n]
        assert row["sha256"]==r["baseline_sha256"]
        if r["changed"]:
            abi=n.split("/")[1];assert n in inputs[abi]["candidates"]
            row["previous_native_sha256"]=row["sha256"];row["sha256"]=r["sha256"];row["native_origin_status"]="HASH_BOUND_TO_PINNED_17_15_BUILD"
            row["candidate_source_artifact_id"]=17116118330 if abi=="arm64-v8a" else 17129125988
            row["build_source_receipt"]=f"build-evidence/{abi}/PINNED-SOURCE-RECEIPTS.json"
            row["historical_mpv_floating_clone_status"]="REPLACED_WITH_EXPLICITLY_PINNED_LIBASS_AND_LIBPLACEBO; VERIFIED_FFMPEG_DAV1D_REUSED"
            changed+=1
        else:assert row["sha256"]==r["sha256"]
        row["license_clearance"]="unresolved"
    assert changed==6
    write(dossier/"NATIVE-LICENSE-MATRIX-UPDATED.json",matrix)
    write(dossier/"PINNED-ARTIFACT-REFERENCES.json",[{"role":a,"artifact_id":i,"sha256":h,"commit":c} for a,i,h,c in ARTIFACTS])
    for n in ("LICENSE","NOTICE","PRIVACY.md","docs/THIRD_PARTY_REVIEW.md"):shutil.copy2(repo/n,dossier/P(n).name)
    write(dossier/"LICENSE-GATE.json",{"verified_native_abi_entries":46,"packaged_entries":92,"previous_targeted_entries":14,"new_pinned_candidate_source_bindings":6,"unchanged_targeted_entries_requiring_review":8,"license_clearance":"REVIEW_REQUIRED","physical_arm64_runtime_status":"KIT_PREPARED_NOT_RUN","physical_16k_runtime_status":"NOT_RUN","prior_controlled_ota":"PASS_2001_TO_2002","publication_approved":False,"same_version_ota_allowed":False})
    (dossier/"REVIEW-SUMMARY.md").write_text("""# Nimivue 17.16 native source review
**Technical evidence only; no publication or legal clearance.**

- The exact permanently signed 17.15.1 APKs retain 46 unique native ABI entries, 92 packaged entries and version 1.0.1 (2002).
- Six newly rebuilt native entries are hash-bound to preserved pinned build inputs, compiler/configuration evidence and candidate artifact receipts. Historical unpinned libass/libplacebo clones have been replaced; the verified FFmpeg/dav1d binaries remain unchanged.
- Eight other previously targeted entries still require review of corresponding-source and obligations. All 46 remain subject to licensing review.
- The previous 17.14 consolidated source dossier is referenced by exact artifact ID and SHA-256; retain that archive separately. This updated dossier adds the complete new per-ABI MPV source snapshots and notices, not a replacement for every earlier source archive.
- Durable corresponding-source, applicable notices and build/relinking obligations require qualified review. No approval to distribute, publish or offer an equal-version OTA.
- Physical ARM64 and actual 16 KiB-device runtime still await the user's test result. The x86_64 emulator native and controlled 2001-to-2002 OTA tests passed. The ARM64 test kit is prepared, not executed on a physical phone.
""")
    checksum_tree(dossier)
    print("PASS: signed baseline and all candidate hashes verified; ARM64 kit assembled; six new pinned source bindings and eight unchanged targeted entries recorded. Physical runtime and licensing clearance remain open.")
if __name__=="__main__":main(*(P(x) for x in sys.argv[1:]))
