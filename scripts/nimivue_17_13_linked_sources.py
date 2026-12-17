"""Experiment 17.13: linked source provenance, no APK or release modifications."""
import base64, io, json, pathlib, re, shutil, sys, tarfile, zipfile
from urllib.parse import urlsplit, urlunsplit
import nimivue_17_12_native_provenance as prior
from nimivue_16_1_audit import elf

P=pathlib.Path
ABIS={"arm64-v8a":"aarch64-linux-android","x86_64":"x86_64-linux-android"}
BASE="c3166d5424f95814e3c412a4e562e9559bccc70c"
ZWRAP="4fbdf35df030888d2a0cce4a84329d107438134f"
ZSTD="1dbc2e09084e843f6c0dcc2d0791610015c50979"
MPV="d82701962f99051a18d65c215b70d41ebadd9a22"
LLVM="d8003a456d14a3deb8054cdaa529ffbf02d9b262"
GRAPHICS="8a05a22af450d589ef911d772a001a49dcb05b71"
prior.ALLOWED.update({"boringssl.googlesource.com","gitlab.gnome.org","download.gnome.org"})
def clean(x):
    if isinstance(x,list):return [clean(v) for v in x]
    if isinstance(x,dict):
        return {k:clean(v) for k,v in x.items() if k not in ("final_url","file")}
    return x
def archive(name,urls,src,notices):
    attempts=[]
    for url in urls:
        r=prior.source_archive(name,url,src,notices)
        attempts.append(clean(r))
        if r["status"]=="retrieved" and not r.get("inspection_error"):
            return {"status":"retrieved","archive":name+".tar.gz","selected":clean(r),"attempts":attempts}
        (src/(name+".tar.gz")).unlink(missing_ok=True)
    return {"status":"not_recovered","attempts":attempts}
def readmember(tar,suffix):
    with tarfile.open(tar,"r:*") as t:
        members=[m for m in t if m.isfile() and m.name.endswith(suffix) and m.size<=1024*1024]
        assert len(members)==1,(suffix,len(members))
        return t.extractfile(members[0]).read()
def main(apks,old,out,work,ndk):
    out.mkdir(exist_ok=True); work.mkdir(exist_ok=True)
    src=out/"source-materials"; src.mkdir(exist_ok=True)
    notices=out/"notices";notices.mkdir(exist_ok=True)
    matrix=prior.read(old/"NATIVE-LICENSE-MATRIX-UPDATED.json")
    gate=prior.read(old/"LICENSE-GATE.json")
    assert gate["verified_native_abi_entries"]==46 and gate["remaining_targeted_source_to_binary_review"]==14 and gate["license_clearance"]=="REVIEW_REQUIRED"
    assert len(matrix)==46 and len({r["entry"] for r in matrix})==46
    report=prior.read(apks/"PACKAGED-NATIVE-REVIEW.json")
    assert report["commit"]==BASE and report["version_code"]==2002 and not report["publication_approved"]
    inv={(r["apk"],r["entry"]):r["sha256"] for r in report["native_inventory"]}
    assert len(inv)==92
    packaged={}
    with zipfile.ZipFile(apks/"nimivue-universal-beta.apk") as z:
        for r in matrix:
            name=r["entry"]; abi=name.split("/")[1]; data=z.read(name)
            assert prior.sha(data)==r["sha256"]==inv[("nimivue-universal-beta.apk",name)]==inv[(f"nimivue-{abi}-beta.apk",name)]
            with zipfile.ZipFile(apks/f"nimivue-{abi}-beta.apk") as split:assert prior.sha(split.read(name))==r["sha256"]
            loads=elf(data,abi);assert loads and all(x["alignment_16k_passed"] and not x["writable_executable"] for x in loads)
            packaged[name]=r["sha256"]
    receipts=prior.read(old/"MAVEN-RECEIPTS.json")
    assert len(receipts)==6 and all(v["aar"]["status"]=="recovered" for v in receipts.values())
    linked={}
    # Compare official pinned NDK binaries against the actual packaged hashes.
    ndk_result={"requested_revision":"27.2.12479018","abi":{}}
    props=ndk/"source.properties"
    if props.is_file():
        data=props.read_text(); assert re.search(r"(?m)^Pkg.Revision\s*=\s*27\.2\.12479018\s*$",data)
        shutil.copy2(props,out/"NDK-source.properties")
        for p in ndk.glob("NOTICE*"):
            if p.is_file() and p.stat().st_size<=20*1024*1024:shutil.copy2(p,notices/("NDK-"+p.name))
        for abi,triple in ABIS.items():
            matches=list(ndk.glob("toolchains/llvm/prebuilt/*/sysroot/usr/lib/"+triple+"/libc++_shared.so"))
            key=f"lib/{abi}/libc++_shared.so"
            if len(matches)==1:
                p=matches[0]; h=prior.digest(p)
                ndk_result["abi"][abi]={"candidate_sha256":h,"packaged_sha256":packaged[key],"exact":h==packaged[key],"relative_path":str(p.relative_to(ndk))}
            else:ndk_result["abi"][abi]={"exact":False,"status":"candidate_missing_or_ambiguous"}
    else:ndk_result["status"]="pinned_ndk_not_installed"
    linked["ndk"]=ndk_result
    linked["llvm_source_candidate"]={"commit_from_compiler_comment":LLVM,"qualification":"Compiler comment is not proof of exact linked runtime source.","components":{}}
    for component in ("libcxx","libcxxabi","libunwind","compiler-rt"):
        linked["llvm_source_candidate"]["components"][component]=archive("llvm-"+component,[f"https://android.googlesource.com/toolchain/llvm-project/+archive/{LLVM}/{component}.tar.gz"],src,notices)
    # Check the embedded Conscrypt build resource, not a guessed BoringSSL revision.
    cr=receipts["org.conscrypt:conscrypt-android:2.5.3"]
    aar=work/"conscrypt.aar"; attempts=[]; recovered=False
    for root in prior.COORD[cr["coordinate"]]:
        r=prior.fetch(root+"/org/conscrypt/conscrypt-android/2.5.3/conscrypt-android-2.5.3.aar",aar,80*1024*1024)
        attempts.append(clean(r))
        if r["status"]=="retrieved" and r["sha256"]==cr["expected_aar_sha256"] and r["bytes"]==cr["expected_aar_bytes"]:
            recovered=True;break
        aar.unlink(missing_ok=True)
    b={"aar_exact":recovered,"attempts":attempts,"revision_candidates":[]}
    if recovered:
        with zipfile.ZipFile(aar) as a,zipfile.ZipFile(io.BytesIO(a.read("classes.jar"))) as j:
            for n in j.namelist():
                if n.endswith("conscrypt.properties") or n=="META-INF/MANIFEST.MF":
                    data=j.read(n)
                    if len(data)>65536:continue
                    txt=data.decode("utf-8",errors="replace")
                    revisions=re.findall(r"(?im)^(?:org\.conscrypt\.boringssl\.version|BoringSSL-Version)\s*[:=]\s*([a-f0-9]{40})\s*$",txt)
                    if revisions:
                        (out/"CONSCRYPT-BORINGSSL-BUILD-RESOURCE.txt").write_text(txt)
                        b["revision_candidates"].extend(x.lower() for x in revisions)
        b["revision_candidates"]=sorted(set(b["revision_candidates"]))
        if len(b["revision_candidates"])==1:
            rev=b["revision_candidates"][0]
            b["source"]=archive("boringssl",[f"https://boringssl.googlesource.com/boringssl/+archive/{rev}.tar.gz",f"https://github.com/google/boringssl/archive/{rev}.tar.gz"],src,notices)
    linked["conscrypt_boringssl"]=b
    # Exact MPV release recipe was already hash-bound to the original AAR in 17.12.
    recipe=old/"source-materials/mpv-release-source.tar.gz"
    dep=readmember(recipe,"/buildscripts/include/depinfo.sh")
    download=readmember(recipe,"/buildscripts/include/download-deps.sh")
    (out/"MPV-DEPINFO.sh.txt").write_bytes(dep);(out/"MPV-DOWNLOAD-DEPS.sh.txt").write_bytes(download)
    assert MPV.encode() in dep and b"2.13.5" in dep
    linked["mpv"]={"release_source_commit":"484373b7cb772d43405c4312af1ad4f508f6dbd0","source_commit":MPV,"source":archive("mpv",[f"https://github.com/mpv-player/mpv/archive/{MPV}.tar.gz"],src,notices),"recipe_pins":dep.decode(errors="replace"),"floating_dependencies":["dav1d","libass","libplacebo"],"qualification":"Recipe pins are not a reproducible-build proof; floating dependencies unresolved."}
    linked["libxml2"]={"recipe_version":"2.13.5","source":archive("libxml2-2.13.5",["https://gitlab.gnome.org/GNOME/libxml2/-/archive/v2.13.5/libxml2-v2.13.5.tar.gz","https://github.com/GNOME/libxml2/archive/refs/tags/v2.13.5.tar.gz"],src,notices)}
    linked["zstd"]={"wrapper_tag":"parent-0.4.0","wrapper_commit":ZWRAP,"native_gitlink_commit":ZSTD,"wrapper_source":archive("zstd-kmp",[f"https://github.com/square/zstd-kmp/archive/{ZWRAP}.tar.gz"],src,notices),"native_source":archive("zstd",[f"https://github.com/facebook/zstd/archive/{ZSTD}.tar.gz"],src,notices)}
    tree=work/"zstd-tree.json"
    rr=prior.fetch(f"https://api.github.com/repos/square/zstd-kmp/git/trees/{ZWRAP}",tree,1024*1024)
    linked["zstd"]["gitlink_reverified"]=False
    if rr["status"]=="retrieved":
        rows=[x for x in prior.read(tree)["tree"] if x["path"]=="zstd"]
        linked["zstd"]["gitlink_reverified"]=len(rows)==1 and rows[0]["mode"]=="160000" and rows[0]["sha"]==ZSTD
    if linked["zstd"]["wrapper_source"]["status"]=="retrieved":
        gm=readmember(src/"zstd-kmp.tar.gz","/.gitmodules")
        assert b"https://github.com/facebook/zstd.git" in gm
        (out/"ZSTD-GITMODULES.txt").write_bytes(gm)
    lic=work/"androidx-license.b64"
    linked["androidx"]={"module_commit_candidate":GRAPHICS,"root_license_attempts":[]}
    for name in ("LICENSE.txt","LICENSE"):
        r=prior.fetch(f"https://android.googlesource.com/platform/frameworks/support/+/{GRAPHICS}/{name}?format=TEXT",lic,1024*1024)
        linked["androidx"]["root_license_attempts"].append(clean(r))
        if r["status"]=="retrieved":
            data=base64.b64decode(lic.read_bytes())
            if b"Apache License" in data:
                (notices/"AndroidX-root-LICENSE.txt").write_bytes(data); linked["androidx"]["root_license_sha256"]=prior.sha(data);break
    # Keep earlier material receipts and all open gates, without transient redirect URLs.
    prior.write(out/"PRIOR-MAVEN-RECEIPTS.json",clean(receipts))
    prior.write(out/"PRIOR-UPSTREAM-SOURCE-RECEIPTS.json",clean(prior.read(old/"UPSTREAM-SOURCE-RECEIPTS.json")))
    for n in ("SOURCE-MATERIAL-SHA256SUMS.txt","LICENSE-GATE.json","COMPLIANCE-REVIEW-DRAFT.md","THIRD_PARTY_REVIEW.md","JNI-SOURCE.patch"):
        shutil.copy2(old/n,out/("PRIOR-"+n))
    shutil.copy2(old/"prior/SOURCE-ARCHIVE-NOTICE-INVENTORY.json",out/"PRIOR-SOURCE-ARCHIVE-NOTICE-INVENTORY.json")
    evidence_map={"libandroidx.graphics.path.so":"androidx","libc++_shared.so":"ndk","libconscrypt_jni.so":"conscrypt_boringssl","libmpv.so":"mpv","libplayer.so":"mpv","libxml2.so":"libxml2","libzstd-kmp.so":"zstd"}
    for row in matrix:
        name=row["entry"].split("/")[-1]
        if name in evidence_map:row["linked_source_evidence_key"]=evidence_map[name];row["linked_source_review_status"]="EVIDENCE_COLLECTED_REVIEW_REQUIRED"
    prior.write(out/"LINKED-SOURCE-RECEIPTS.json",linked)
    prior.write(out/"NATIVE-LICENSE-MATRIX-UPDATED.json",matrix)
    prior.write(out/"LICENSE-GATE.json",{"verified_native_abi_entries":46,"exact_prior_jni_rebuild_entries":2,"remaining_targeted_source_to_binary_review":14,"license_clearance":"REVIEW_REQUIRED","publication_approved":False,"physical_device_runtime_status":"not_run","same_version_ota_allowed":False,"notes":"Candidate source retrieval and recipe pins are not complete corresponding source or proof of license compliance."})
    files=sorted(p for d in (src,notices) for p in d.rglob("*") if p.is_file())
    (out/"SOURCE-MATERIAL-SHA256SUMS.txt").write_text("".join(f"{prior.digest(p)}  {p.relative_to(out)}\n" for p in files))
    lines=["# Nimivue 17.13 linked source review","", "**REVIEW REQUIRED — NO PUBLICATION APPROVAL.**","","46 unique native ABI entries and 92 packaged entries hash-verified against the signed 17.11 baseline. No APK, key, version, OTA or app source changes.","","## Evidence"]
    lines.extend(f"- {k}: {('retrieved' if v.get('source',{}).get('status')=='retrieved' else 'see detailed receipt')}" for k,v in linked.items())
    lines+=["","## Open gates","- Exact source-to-binary proof for the 14 targeted remaining entries; complete build inputs and floating dependencies.","- Distribution license obligations, compatibility, notices, source and relinking materials require qualified review.","- Physical ARM64 / 16 KiB runtime remains outstanding.","- Version 2002 cannot update an installed version 2002 via normal version-increasing OTA.","","The previous dossier, all new pinned source material and its hashes, receipt details and the updated 46-entry review matrix form the technical evidence package."]
    (out/"COMPLIANCE-REVIEW.md").write_text("\n".join(lines)+"\n")
if __name__=="__main__":main(*(P(a) for a in sys.argv[1:]))
