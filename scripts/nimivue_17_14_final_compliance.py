"""Experiment 17.14: evidence-only final compliance package assembly."""
import hashlib,json,pathlib,re,shutil,subprocess,sys,tarfile,zipfile
import nimivue_17_12_native_provenance as p
import nimivue_17_13_linked_sources as prev
from nimivue_16_1_audit import elf
P=pathlib.Path
ABI=("arm64-v8a","x86_64")
TARGET=("libmpv.so","libplayer.so","libxml2.so")
SOURCE_ARTIFACTS={"torrserver":17011991283,"ffmpeg-kit":17083036595,"libarchive":17082854732,"sqlite":17085415029,"image":17087200035,"quickjs":17085817433}
p.ALLOWED.update({"www.lua.org","download.savannah.gnu.org","savannah.gnu.org","download-mirror.savannah.gnu.org"})
VERSION_PAT=re.compile(r"(?i)(?:dav1d|libass|libplacebo|libxml2|harfbuzz|freetype|fribidi|unibreak).{0,100}(?:version|v?[0-9]+\.[0-9]+(?:\.[0-9]+)?|[0-9a-f]{7,40})|(?:version|v?[0-9]+\.[0-9]+(?:\.[0-9]+)?).{0,60}(?:dav1d|libass|libplacebo)")
def copy_tree(a,b):
    if a.is_dir(): shutil.copytree(a,b,dirs_exist_ok=True)
def api(url,work,key):
    dest=work/(key+".json")
    receipt=p.fetch(url,dest,4*1024*1024)
    if receipt["status"]=="retrieved":
        try:return prev.clean(receipt),p.read(dest)
        except Exception:pass
    return prev.clean(receipt),None
def binary_strings(data,path):
    path.write_bytes(data)
    proc=subprocess.run(["strings","-a","-n","5",str(path)],capture_output=True,text=True,errors="replace",timeout=45,check=True)
    matches=sorted({line[:350] for line in proc.stdout.splitlines() if VERSION_PAT.search(line)})
    return matches[:250]
def main(apks,old12,old13,old11,source_zips,out,work):
    out.mkdir(exist_ok=True);work.mkdir(exist_ok=True)
    src=out/"source-materials";notices=out/"notices";src.mkdir(exist_ok=True);notices.mkdir(exist_ok=True)
    gate=p.read(old13/"LICENSE-GATE.json"); assert gate["verified_native_abi_entries"]==46 and gate["license_clearance"]=="REVIEW_REQUIRED" and not gate["publication_approved"]
    matrix=p.read(old13/"NATIVE-LICENSE-MATRIX-UPDATED.json");assert len(matrix)==46
    report=p.read(apks/"PACKAGED-NATIVE-REVIEW.json");assert report["commit"]==prev.BASE and report["version_code"]==2002 and not report["publication_approved"]
    inv={(r["apk"],r["entry"]):r["sha256"] for r in report["native_inventory"]};assert len(inv)==92
    strings={}
    with zipfile.ZipFile(apks/"nimivue-universal-beta.apk") as z:
        for row in matrix:
            name=row["entry"];abi=name.split("/")[1];data=z.read(name)
            assert p.sha(data)==row["sha256"]==inv[("nimivue-universal-beta.apk",name)]==inv[(f"nimivue-{abi}-beta.apk",name)]
            with zipfile.ZipFile(apks/f"nimivue-{abi}-beta.apk") as split:assert p.sha(split.read(name))==row["sha256"]
            loads=elf(data,abi);assert loads and all(x["alignment_16k_passed"] and not x["writable_executable"] for x in loads)
            if name.split("/")[-1] in TARGET:strings[name]=binary_strings(data,work/(abi+"-"+name.split("/")[-1]))
    p.write(out/"MPV-BINARY-VERSION-MARKERS.json",strings)
    receipts=p.read(old13/"LINKED-SOURCE-RECEIPTS.json")
    assert all(receipts["ndk"]["abi"][a]["exact"] for a in ABI)
    # Authenticate published release metadata and publicly available original CI records.
    release_sha="484373b7cb772d43405c4312af1ad4f508f6dbd0"
    release_api="https://api.github.com/repos/jmir1/mpv-android"
    rr,rd=api(release_api+"/releases/tags/1.17.n",work,"release")
    ar,ad=api(release_api+"/actions/runs?head_sha="+release_sha+"&per_page=30",work,"runs")
    upstream={"release_receipt":rr,"runs_receipt":ar,"release_record":None,"original_workflow_runs":[]}
    if isinstance(rd,dict):
        upstream["release_record"]={k:rd.get(k) for k in ("tag_name","target_commitish","created_at","published_at","html_url")}
        upstream["release_record"]["assets"]=[{k:a.get(k) for k in ("name","size","digest","created_at","updated_at")} for a in rd.get("assets",[])]
    if isinstance(ad,dict):
        upstream["original_workflow_runs"]=[{k:r.get(k) for k in ("id","name","head_sha","event","status","conclusion","created_at","html_url")} for r in ad.get("workflow_runs",[]) if r.get("head_sha")==release_sha]
    # Public build logs, if retained and anonymously accessible, can provide stronger clues.
    # Never assume a release date or a version string identifies a git commit.
    upstream["public_build_log_receipts"]=[]
    for run in upstream["original_workflow_runs"][:3]:
        if run.get("status")!="completed" or not isinstance(run.get("id"),int):continue
        dest=work/f"upstream-run-{run['id']}-logs.zip"
        rr=p.fetch(release_api+f"/actions/runs/{run['id']}/logs",dest,40*1024*1024)
        row={"run_id":run["id"],"receipt":prev.clean(rr),"dependency_version_lines":[]}
        if rr["status"]=="retrieved":
            try:
                with zipfile.ZipFile(dest) as z:
                    for item in z.infolist():
                        if item.is_dir() or item.file_size>8*1024*1024:continue
                        for line in z.read(item).decode(errors="replace").splitlines():
                            if VERSION_PAT.search(line) and any(dep in line.lower() for dep in ("dav1d","libass","libplacebo")):
                                # Retain only dependency-specific version text, not unrelated log context.
                                match=VERSION_PAT.search(line)
                                row["dependency_version_lines"].append(match.group(0)[:200])
                                if len(row["dependency_version_lines"])>=200:break
                        if len(row["dependency_version_lines"])>=200:break
            except (zipfile.BadZipFile,OSError):row["inspection_status"]="unavailable"
            dest.unlink(missing_ok=True)
        upstream["public_build_log_receipts"].append(row)
    p.write(out/"MPV-UPSTREAM-RELEASE-EVIDENCE.json",upstream)
    # Complete the recipe-pinned dependency source candidates. No floating version guesses.
    candidates={
        "lua-5.2.4":["https://www.lua.org/ftp/lua-5.2.4.tar.gz"],
        "libunibreak-6.1":["https://github.com/adah1972/libunibreak/archive/refs/tags/libunibreak_6_1.tar.gz"],
        "harfbuzz-10.1.0":["https://github.com/harfbuzz/harfbuzz/archive/refs/tags/10.1.0.tar.gz"],
        "fribidi-1.0.16":["https://github.com/fribidi/fribidi/archive/refs/tags/v1.0.16.tar.gz"],
        "freetype-2.13.3":["https://download.savannah.gnu.org/releases/freetype/freetype-2.13.3.tar.gz","https://github.com/freetype/freetype/archive/refs/tags/VER-2-13-3.tar.gz"],
        "mbedtls-3.6.2":["https://github.com/Mbed-TLS/mbedtls/archive/refs/tags/mbedtls-3.6.2.tar.gz"],
        "ffmpeg-n7.1":["https://github.com/FFmpeg/FFmpeg/archive/refs/tags/n7.1.tar.gz"]}
    candidate_receipts={name:prev.archive(name,urls,src,notices) for name,urls in candidates.items()}
    p.write(out/"MPV-PINNED-DEPENDENCY-SOURCE-RECEIPTS.json",candidate_receipts)
    # Preserve prior dossiers' byte-verified source material and notices, without ephemeral redirects.
    for label,root in (("17.12",old12),("17.13",old13)):
        copy_tree(root/"source-materials",src/label);copy_tree(root/"notices",notices/label)
    copy_tree(old12/"app-license-texts",notices/"app-packaged-license-texts")
    prior_docs=out/"prior-evidence";prior_docs.mkdir(exist_ok=True)
    copy_tree(old11/"source-references",prior_docs/"17.11-source-references")
    for root,label,files in [(old12,"17.12",("MAVEN-RECEIPTS.json","UPSTREAM-SOURCE-RECEIPTS.json","NATIVE-LICENSE-MATRIX-UPDATED.json","LICENSE-GATE.json","JNI-SOURCE.patch","JNI-RUNTIME.txt","THIRD_PARTY_REVIEW.md","PINNED-ARTIFACTS.txt")),(old13,"17.13",("LINKED-SOURCE-RECEIPTS.json","LICENSE-GATE.json","NDK-source.properties","CONSCRYPT-BORINGSSL-BUILD-RESOURCE.txt","MPV-DEPINFO.sh.txt","MPV-DOWNLOAD-DEPS.sh.txt","ZSTD-GITMODULES.txt","PINNED-ARTIFACTS.txt")),(old11,"17.11",("SOURCE-ARCHIVE-NOTICE-INVENTORY.json","NATIVE-LICENSE-MATRIX.json","LICENSE-GATE.json","PINNED-ARTIFACTS.txt"))]:
        dest=prior_docs/label;dest.mkdir(exist_ok=True)
        for name in files:
            f=root/name
            if not f.is_file():continue
            if f.suffix==".json":p.write(dest/name,prev.clean(p.read(f)))
            else:shutil.copy2(f,dest/name)
    # Recover exact archived build source for each of the six earlier rebuilt families.
    inventory=p.read(old11/"SOURCE-ARCHIVE-NOTICE-INVENTORY.json")
    archived={}
    for family,aid in SOURCE_ARTIFACTS.items():
        zpath=source_zips/(str(aid)+".zip");dest=src/"earlier-rebuilds"/family;dest.mkdir(parents=True,exist_ok=True)
        expected=inventory[family]["archives"];rows=[]
        if not zpath.is_file():
            archived[family]={"status":"not_recovered","artifact_id":aid,"archives_expected":len(expected)};continue
        with zipfile.ZipFile(zpath) as z:
            for exp in expected:
                matches=[x for x in z.infolist() if not x.is_dir() and P(x.filename).name==exp["filename"] and x.file_size<=300*1024*1024]
                result={"name":exp["filename"],"sha256_expected":exp["sha256"],"status":"not_recovered"}
                for item in matches:
                    tmp=work/"source-candidate"
                    with z.open(item) as a,tmp.open("wb") as b:shutil.copyfileobj(a,b)
                    if p.digest(tmp)==exp["sha256"]:
                        final=dest/exp["filename"];shutil.move(tmp,final)
                        result={"name":exp["filename"],"sha256_expected":exp["sha256"],"status":"exact_hash_match","relative_path":str(final.relative_to(out))}
                        result["archive_notice_inventory"]=p.describe_tar(final,notices)
                        break
                    tmp.unlink(missing_ok=True)
                rows.append(result)
        archived[family]={"status":"complete" if all(r["status"]=="exact_hash_match" for r in rows) else "partial","artifact_id":aid,"archives":rows}
    p.write(out/"EARLIER-REBUILD-SOURCE-RECOVERY.json",archived)
    # Floating clone revisions: version strings are clues, not signed commit receipts.
    floating={}
    for dep in ("dav1d","libass","libplacebo"):
        evidence={name:[s for s in lines if dep in s.lower()] for name,lines in strings.items()}
        floating[dep]={"status":"EXACT_COMMIT_NOT_ESTABLISHED","binary_version_markers":{k:v for k,v in evidence.items() if v},"reason":"Original shallow clone was not pinned. Version markers or tag dates cannot alone establish a commit and all build inputs."}
    p.write(out/"MPV-FLOATING-DEPENDENCY-REVIEW.json",floating)
    for row in matrix:
        name=row["entry"].split("/")[-1]
        if name=="libc++_shared.so":row["binary_origin_status"]="EXACT_OFFICIAL_NDK_R27C_BINARY_MATCH";row["corresponding_source_review"]="LLVM runtime source mapping and applicable notice review still required"
        if name in TARGET:row["floating_dependency_review"]="UNRESOLVED_MPV_BUILD_INPUTS"
        row["license_clearance"]="unresolved"
    p.write(out/"NATIVE-LICENSE-MATRIX-FINAL-REVIEW.json",matrix)
    prior_count=sum(len(v.get("archives",[])) for v in archived.values())
    exact_count=sum(sum(r["status"]=="exact_hash_match" for r in v.get("archives",[])) for v in archived.values())
    candidate_count=sum(v["status"]=="retrieved" for v in candidate_receipts.values())
    g={"verified_native_abi_entries":46,"packaged_native_entries":92,"exact_ndk_binary_origin_entries":2,"remaining_targeted_corresponding_source_review_entries":14,"unpinned_mpv_dependencies":list(floating),"previous_rebuild_archives_expected":sum(len(v["archives"]) for v in inventory.values()),"previous_rebuild_archives_recovered_exact":exact_count,"recipe_pinned_candidates_recovered":candidate_count,"recipe_pinned_candidates_expected":len(candidates),"license_clearance":"REVIEW_REQUIRED","publication_approved":False,"physical_device_runtime_status":"not_run","same_version_ota_allowed":False}
    p.write(out/"LICENSE-GATE.json",g)
    lines=["# Nimivue 1.0.1 (2002) — Experiment 17.14 production compliance review package","","**TECHNICAL EVIDENCE ONLY. NOT A RELEASE OR LEGAL CLEARANCE.**","","## Verified baseline","- All 46 unique native ABI entries and 92 packaged entries match the unchanged signed baseline.","- Exact official NDK r27c runtime binary matches for two ABIs; prior 17.13 source receipts retained.","- No APK rebuild, signing-key access, package/version change, OTA change, main-branch modification or release.","","## Source recovery",f"- Earlier rebuilt source archives: {exact_count}/{g['previous_rebuild_archives_expected']} exact SHA-256 matches.",f"- Additional MPV recipe-pinned source candidates: {candidate_count}/{len(candidates)} retrieved.","- Original MPV release metadata and available CI-run index retained; binary version markers retained separately.","- Floating dav1d, libass and libplacebo commit identities remain unverified; do not infer a revision from release dates.","","## Production gate checklist","- Confirm complete corresponding source and all linked/submodule/build inputs, patches, configurations and reproducibility.","- Review license compatibility and distribution rights, including any applicable notice, source, offer and relinking obligations, with qualified advice.","- Arrange durable source/notice availability; CI artifacts expire and are not a public source distribution.","- Physical ARM64 and 16 KiB runtime test; physical testing was not performed here.","- Use a strictly higher version code for a future OTA (current 2002 is unchanged).","","No release is authorized by this package."]
    (out/"PRODUCTION-COMPLIANCE-REVIEW.md").write_text("\n".join(lines)+"\n")
    files=sorted(x for folder in (src,notices,prior_docs) for x in folder.rglob("*") if x.is_file())
    (out/"SOURCE-MATERIAL-SHA256SUMS.txt").write_text("".join(f"{p.digest(x)}  {x.relative_to(out)}\n" for x in files))
if __name__=="__main__":main(*(P(a) for a in sys.argv[1:]))
