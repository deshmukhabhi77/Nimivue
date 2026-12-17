"""Experiment 17.12: read-only native provenance and compliance evidence collection."""
import base64,csv,hashlib,io,json,pathlib,re,shutil,subprocess,sys,tarfile,time,urllib.error,urllib.parse,urllib.request,xml.etree.ElementTree as ET,zipfile
from nimivue_16_1_audit import elf

ABIS={"arm64-v8a","x86_64"}
NAMES={"libandroidx.graphics.path.so","libc++_shared.so","libconscrypt_jni.so","liblibrary.so","libmpv.so","libplayer.so","libxml2.so","libzstd-kmp.so"}
COORD={
"androidx.graphics:graphics-path:1.0.1":("https://dl.google.com/dl/android/maven2",),
"com.github.jmir1:ffmpeg-kit:1.18":("https://jitpack.io",),
"org.conscrypt:conscrypt-android:2.5.3":("https://repo.maven.apache.org/maven2","https://maven-central.storage-download.googleapis.com/maven2"),
"io.github.secozzi:torrserver:0.1.1":("https://repo.maven.apache.org/maven2","https://maven-central.storage-download.googleapis.com/maven2"),
"com.github.aniyomiorg:aniyomi-mpv-lib:1.18.n":("https://jitpack.io",),
"com.squareup.zstd:zstd-kmp-android:0.4.0":("https://repo.maven.apache.org/maven2","https://maven-central.storage-download.googleapis.com/maven2"),
}
ALLOWED={"dl.google.com","maven.google.com","repo.maven.apache.org","maven-central.storage-download.googleapis.com","jitpack.io","github.com","api.github.com","raw.githubusercontent.com","codeload.github.com","release-assets.githubusercontent.com","objects.githubusercontent.com","android.googlesource.com"}
def allowed(url):
    u=urllib.parse.urlparse(url)
    return u.scheme=="https" and u.hostname in ALLOWED and not u.username and not u.password
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl): raise ValueError("unapproved redirect host")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
OPENER=urllib.request.build_opener(Redirect())
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n")
def read(p):return json.loads(p.read_text())
def tsv(p):
    with p.open() as f:return list(csv.DictReader(f,delimiter="\t"))
def fetch(url,p,limit=100*1024*1024):
    assert allowed(url)
    for i in range(2):
        try:
            with OPENER.open(urllib.request.Request(url,headers={"User-Agent":"Nimivue-17.12-provenance-review"}),timeout=45) as res:
                assert allowed(res.geturl())
                data=res.read(limit+1)
                if len(data)>limit:raise ValueError("download exceeds bound")
                p.write_bytes(data)
                return {"status":"retrieved","url":url,"final_url":res.geturl(),"sha256":sha(data),"bytes":len(data),"file":str(p)}
        except urllib.error.HTTPError as e:
            error=f"HTTP {e.code}"
            if e.code in (404,410,403):break
        except Exception as e:
            error=f"{type(e).__name__}: {str(e)[:160]}"
        if i==0:time.sleep(2)
    return {"url":url,"status":"unavailable","error":error}
def notice(n):
    return bool(re.match(r"(?i)^(licen[cs]e|copying|notice|copyright|authors)([._-]|$)",pathlib.PurePosixPath(n).name))
def describe_zip(p,notices):
    entries=[]
    with zipfile.ZipFile(p) as z:
        assert len(z.namelist())==len(set(z.namelist()))
        for zi in z.infolist():
            if zi.is_dir():continue
            if notice(zi.filename) and zi.file_size<=2*1024*1024:
                data=z.read(zi)
                target=notices/(sha(data)+".txt")
                target.write_bytes(data)
                entries.append({"path":zi.filename,"sha256":sha(data),"retained":target.name})
        return {"notice_entries":entries,"native_sources":[n for n in z.namelist() if re.search(r"\.(?:c|cc|cpp|cxx|h|hpp|S|s)$",n)][:200],"native_source_count":sum(bool(re.search(r"\.(?:c|cc|cpp|cxx|h|hpp|S|s)$",n)) for n in z.namelist())}
def describe_tar(p,notices):
    rows=[]; native=0
    with tarfile.open(p,"r:*") as t:
        for m in t:
            if not m.isfile():continue
            native+=bool(re.search(r"\.(?:c|cc|cpp|cxx|h|hpp|S|s)$",m.name))
            if notice(m.name) and m.size<=2*1024*1024:
                f=t.extractfile(m)
                if f is not None:
                    with f:data=f.read()
                    target=notices/(sha(data)+".txt");target.write_bytes(data)
                    rows.append({"path":m.name,"sha256":sha(data),"retained":target.name})
    return {"notice_entries":rows,"native_source_count":native}
def metadata(p):
    root=ET.parse(p).getroot()
    def s(path):
        return (root.findtext(path) or "").strip()
    return {"name":s("{*}name"),"url":s("{*}url"),"scm_url":s("{*}scm/{*}url"),"scm_tag":s("{*}scm/{*}tag"),"licenses":[{"name":(x.findtext("{*}name") or "").strip(),"url":(x.findtext("{*}url") or "").strip()} for x in root.findall("{*}licenses/{*}license")]}
def download_maven(coord,row,folder,notices):
    g,a,v=coord.split(":")
    folder.mkdir(parents=True,exist_ok=True)
    stem=g.replace(".","/")+"/"+a+"/"+v+"/"
    result={"coordinate":coord,"expected_aar_sha256":row["sha256"],"expected_aar_bytes":int(row["bytes"]),"downloads":[]}
    for kind,suffix in (("pom",".pom"),("sources","-sources.jar"),("aar",".aar")):
        filenames=[a+"-"+v+suffix]
        if kind=="aar" and row["artifact"] not in filenames:filenames.append(row["artifact"])
        success=None
        for base in COORD[coord]:
            for name in filenames:
                dst=folder/name
                d=fetch(base+"/"+stem+name,dst,80*1024*1024 if kind=="aar" else 20*1024*1024)
                if d["status"]=="retrieved" and kind=="aar" and (d["sha256"]!=row["sha256"] or d["bytes"]!=int(row["bytes"])):
                    d["status"]="untrusted_hash_mismatch";dst.unlink()
                result["downloads"].append(d)
                if d["status"]=="retrieved":
                    success=dst;break
            if success is not None:break
        if success is None:
            result[kind]={"status":"not_recovered"};continue
        info={"status":"recovered","sha256":digest(success),"file":str(success)}
        try:
            if kind=="pom":info.update(metadata(success))
            else:info.update(describe_zip(success,notices))
        except Exception as e:info["inspection_error"]=type(e).__name__
        result[kind]=info
    return result
def source_archive(name,url,folder,notices):
    dst=folder/(name+".tar.gz")
    r=fetch(url,dst,100*1024*1024)
    if r["status"]=="retrieved":
        try:r.update(describe_tar(dst,notices))
        except Exception as e:r["inspection_error"]=type(e).__name__
    return r
def git_tag(repo,tag):
    assert repo in ("jmir1/mpv-android","square/zstd-kmp")
    try:
        p=subprocess.run(["git","ls-remote","--tags","https://github.com/"+repo+".git","refs/tags/"+tag,"refs/tags/"+tag+"^{}"],capture_output=True,text=True,timeout=60,check=True,env={"PATH":"/usr/bin:/bin","GIT_TERMINAL_PROMPT":"0"})
        refs=dict((b,a) for a,b in (l.split() for l in p.stdout.splitlines() if len(l.split())==2))
        commit=refs.get("refs/tags/"+tag+"^{}") or refs.get("refs/tags/"+tag)
        return commit if commit and re.fullmatch("[a-f0-9]{40}",commit) else None
    except Exception:return None
def main(apks,previous,build,jni,out,workspace):
    out.mkdir(parents=True,exist_ok=True); workspace.mkdir(parents=True,exist_ok=True)
    notices=out/"notices";notices.mkdir(exist_ok=True)
    matrix=read(previous/"NATIVE-LICENSE-MATRIX.json")
    sourcegate=read(previous/"LICENSE-GATE.json")
    assert sourcegate["native_abi_library_count"]==46 and sourcegate["has_source_evidence_family"]==30 and sourcegate["license_clearance"]=="REVIEW_REQUIRED"
    pending={r["entry"]:r for r in matrix if not r["available_source_evidence_family"]}
    assert set(pending)=={f"lib/{abi}/{name}" for abi in ABIS for name in NAMES}
    report=read(apks/"PACKAGED-NATIVE-REVIEW.json")
    assert report["commit"]=="c3166d5424f95814e3c412a4e562e9559bccc70c" and report["version_code"]==2002 and not report["publication_approved"]
    inv={(r["apk"],r["entry"]):r["sha256"] for r in report["native_inventory"]}
    assert len(inv)==92
    all_hashes={}
    with zipfile.ZipFile(apks/"nimivue-universal-beta.apk") as z:
        for r in matrix:
            n=r["entry"];abi=n.split("/")[1]
            data=z.read(n)
            assert sha(data)==r["sha256"]==inv[("nimivue-universal-beta.apk",n)]==inv[(f"nimivue-{abi}-beta.apk",n)]
            with zipfile.ZipFile(apks/f"nimivue-{abi}-beta.apk") as split:assert sha(split.read(n))==sha(data)
            loads=elf(data,abi)
            assert loads and all(x["alignment_16k_passed"] and not x["writable_executable"] for x in loads)
            all_hashes[n]=sha(data)
            if n in pending:
                p=workspace/(abi+"-"+n.split("/")[-1]);p.write_bytes(data)
                notes=out/(abi+"-"+n.split("/")[-1]+".readelf.txt")
                res=subprocess.run(["readelf","-n","-d","-p",".comment","-p",".note.android.ident",str(p)],capture_output=True,text=True,timeout=30)
                notes.write_text(res.stdout+res.stderr)
    assert len(all_hashes)==46
    evidence=tsv(build/"nimivue-security-evidence/preview/EXTERNAL-ARTIFACTS.tsv")
    rows={r["component"]:r for r in evidence if r["component"] in COORD}
    assert set(rows)==set(COORD)
    aar_evidence=tsv(build/"nimivue-security-evidence/preview/AAR-NATIVE-LIBRARIES.tsv")
    fetched={}
    for c,r in rows.items():
        fetched[c]=download_maven(c,r,workspace/c.replace(":","_"),notices)
    upstream=workspace/"upstream";upstream.mkdir(exist_ok=True)
    refs={}
    refs["graphics-path"]=source_archive("graphics-path","https://android.googlesource.com/platform/frameworks/support/+archive/8a05a22af450d589ef911d772a001a49dcb05b71/graphics/graphics-path.tar.gz",upstream,notices)
    license_file=upstream/"androidx-license.b64"
    refs["androidx-root-license"]=fetch("https://android.googlesource.com/platform/frameworks/support/+/8a05a22af450d589ef911d772a001a49dcb05b71/LICENSE?format=TEXT",license_file,1024*1024)
    if refs["androidx-root-license"]["status"]=="retrieved":
        data=base64.b64decode(license_file.read_bytes());(notices/(sha(data)+".txt")).write_bytes(data)
    refs["conscrypt"]=source_archive("conscrypt","https://github.com/google/conscrypt/archive/fd209de6167201e4f3bca5b99c6db9f08d1843c6.tar.gz",upstream,notices)
    refs["mpv-wrapper"]=source_archive("mpv-wrapper","https://github.com/aniyomiorg/aniyomi-mpv-lib/archive/da7c885c18ae117ca27239c562ea7572fce3d4f5.tar.gz",upstream,notices)
    refs["mpv-jitpack-recipe"]=fetch("https://raw.githubusercontent.com/aniyomiorg/aniyomi-mpv-lib/da7c885c18ae117ca27239c562ea7572fce3d4f5/jitpack.yml",upstream/"mpv-jitpack.yml",1024*1024)
    refs["ffmpeg-kit-wrapper"]=source_archive("ffmpeg-kit-wrapper","https://github.com/jmir1/ffmpeg-kit/archive/0f1bfb5d9ca2711e723406b25f0aa6a0c1500826.tar.gz",upstream,notices)
    commit=git_tag("jmir1/mpv-android","1.17.n")
    refs["mpv-release-source"]={"status":"tag_not_resolved"} if commit is None else source_archive("mpv-release-source","https://github.com/jmir1/mpv-android/archive/"+commit+".tar.gz",upstream,notices)
    if commit:refs["mpv-release-source"]["tag_commit"]=commit
    mpv=upstream/"aniyomi-mpv-lib-1.17.n.aar"
    refs["mpv-release-binary"]=fetch("https://github.com/jmir1/mpv-android/releases/download/1.17.n/aniyomi-mpv-lib-1.17.n.aar",mpv,80*1024*1024)
    if refs["mpv-release-binary"]["status"]=="retrieved":
        refs["mpv-release-binary"]["whole_aar_hash_matches"]=digest(mpv)==rows["com.github.aniyomiorg:aniyomi-mpv-lib:1.18.n"]["sha256"]
    zcommit=git_tag("square/zstd-kmp","0.4.0") or git_tag("square/zstd-kmp","v0.4.0")
    refs["zstd-kmp"]={"status":"tag_not_resolved"} if zcommit is None else source_archive("zstd-kmp","https://github.com/square/zstd-kmp/archive/"+zcommit+".tar.gz",upstream,notices)
    if zcommit:refs["zstd-kmp"]["tag_commit"]=zcommit
    # Exact prior JNI source/patch and hash proof, not reconstructed from the original AAR.
    j=read(jni/"JNI-ALIGNMENT-AND-ABI.json")
    tar=jni/"source-review/TORRSERVER-REBUILT-SOURCE.tar.gz"
    assert digest(tar)=="4c4b4600b1135ba2332572217345aa20ee1137c15858a6245fa9e1ddb97df0df"
    assert "PASS: Android JNI start, loopback HTTP response, and stop returned" in (jni/"JNI-RUNTIME.txt").read_text()
    for abi in ABIS:assert j[abi]["passed"] and j[abi]["candidate_sha256"]==pending[f"lib/{abi}/liblibrary.so"]["sha256"]
    for n in ("JNI-ALIGNMENT-AND-ABI.json","JNI-SOURCE.patch","JNI-RUNTIME.txt","library.cpp.original.txt","library.cpp.patched.txt","TORRSERVER-LICENSE.txt"):
        shutil.copy2(jni/n,out/n)
    refs["jni-rebuilt-source"]={"status":"exact_candidate_hash_bound_to_prior_rebuild_and_runtime_evidence","sha256":digest(tar),"archive":describe_tar(tar,notices),"patch_sha256":digest(jni/"JNI-SOURCE.patch")}
    updated=[]
    for r in matrix:
        n=r["entry"];q=dict(r)
        if n in pending:
            owners=r["exact_original_aar_matches"]
            assert len(owners)==1 and owners[0] in fetched
            c=owners[0];family=fetched[c]
            orig=[x for x in aar_evidence if x["component"]==c and x["native_entry"].split("/",1)[-1]==n.split("/",1)[-1] and x["sha256"]==r["original_sha256"]]
            assert orig
            q["owner_reverified"]=c
            q["exact_original_aar_receipt"]=family["aar"]["status"]=="recovered"
            if q["exact_original_aar_receipt"]:
                with zipfile.ZipFile(family["aar"]["file"]) as z:
                    e=orig[0]["native_entry"]
                    assert sha(z.read(e))==r["original_sha256"]
            q["source_receipt_status"]="PARTIAL_SOURCE_EVIDENCE_REVIEW_REQUIRED"
            if n.endswith("/liblibrary.so"):
                q["source_receipt_status"]="EXACT_PRIOR_REBUILD_EVIDENCE_AND_PATCH_REVIEW_REQUIRED"
                q["available_source_evidence_family"]="torrserver-jni-rebuild"
            else:
                q["source_receipt_status"]="ORIGINAL_AAR_OWNER_VERIFIED_SOURCE_TO_BINARY_REVIEW_REQUIRED"
            q["license_clearance"]="unresolved"
        updated.append(q)
    materials=out/"source-materials";materials.mkdir(exist_ok=True)
    for c,rec in fetched.items():
        dest=materials/c.replace(":","_");dest.mkdir(exist_ok=True)
        for kind in ("pom","sources"):
            if rec[kind]["status"]=="recovered":
                p=pathlib.Path(rec[kind]["file"])
                shutil.copy2(p,dest/p.name)
                rec[kind]["retained_evidence"]=str((dest/p.name).relative_to(out))
    for key,receipt in refs.items():
        if receipt.get("status")=="retrieved" and "file" in receipt:
            p=pathlib.Path(receipt["file"])
            if p.suffix!=".aar":
                shutil.copy2(p,materials/p.name)
                receipt["retained_evidence"]=str((materials/p.name).relative_to(out))
    shutil.copy2(tar,materials/tar.name)
    refs["jni-rebuilt-source"]["retained_evidence"]=str((materials/tar.name).relative_to(out))
    (out/"SOURCE-MATERIAL-SHA256SUMS.txt").write_text("".join(f"{digest(p)}  {p.relative_to(out)}\n" for p in sorted(materials.rglob("*")) if p.is_file()))
    write(out/"MAVEN-RECEIPTS.json",fetched)
    write(out/"UPSTREAM-SOURCE-RECEIPTS.json",refs)
    write(out/"NATIVE-LICENSE-MATRIX-UPDATED.json",updated)
    write(out/"LICENSE-GATE.json",{"publication_approved":False,"license_clearance":"REVIEW_REQUIRED","verified_native_abi_entries":len(all_hashes),
        "targeted_abi_entries":len(pending),"exact_prior_jni_rebuild_entries":2,
        "original_aar_owner_rows_verified":len(pending),
        "exact_aar_redownload_count":sum(x["aar"]["status"]=="recovered" for x in fetched.values()),
        "pom_receipts":sum(x["pom"]["status"]=="recovered" for x in fetched.values()),
        "source_jar_receipts":sum(x["sources"]["status"]=="recovered" for x in fetched.values()),
        "remaining_targeted_source_to_binary_review":14,"physical_device_runtime_status":"not_run",
        "notes":"Pinned upstream archives and Maven source jars establish additional evidence, not necessarily complete corresponding source. Establish actual NDK/LLVM, BoringSSL, MPV, libxml2, zstd and linked dependency revisions/build inputs; review licenses, compatibility and relinking/notice obligations with qualified advice. No APK or signing changes."})
    print("PASS: 46 retained native ABI entries and 16 targeted owner rows verified; exact prior JNI rebuild evidence recovered for two entries. Remaining legal provenance review required.")
if __name__=="__main__":
    if len(sys.argv)!=7:raise SystemExit("usage: APKS PREVIOUS_LICENSE BUILD_EVIDENCE JNI_EVIDENCE OUTPUT WORKSPACE")
    main(*(pathlib.Path(x) for x in sys.argv[1:]))
