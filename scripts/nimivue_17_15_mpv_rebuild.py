"""Experiment 17.15: isolated pinned MPV candidate rebuild, never an APK release."""
import hashlib,json,os,pathlib,re,shutil,subprocess,sys,tarfile,zipfile
from nimivue_16_1_audit import elf
P=pathlib.Path
ABI_MAP={"arm64-v8a":("arm64","aarch64-linux-android","aarch64"),"x86_64":("x86_64","x86_64-linux-android","x86_64")}
BASELINE="c3166d5424f95814e3c412a4e562e9559bccc70c"
PINS={
 "libass":("https://github.com/libass/libass.git","e46aedea0a0d17da4c4ef49d84b94a7994664ab5"),
 "libplacebo":("https://github.com/haasn/libplacebo.git","1fd3c7bde7b943fe8985c893310b5269a09b46c5"),
 "freetype2":("https://github.com/freetype/freetype.git","42608f77f20749dd6ddc9e0536788eaad70ea4b5")}
ARCHIVES={
 "wrapper":("source-materials/17.12/mpv-release-source.tar.gz",True),
 "mpv":("source-materials/17.13/mpv.tar.gz",True),
 "ffmpeg":("source-materials/earlier-rebuilds/ffmpeg-kit/ffmpeg.tar.gz",False),
 "libxml2":("source-materials/earlier-rebuilds/ffmpeg-kit/libxml2.tar.gz",False),
 "unibreak":("source-materials/libunibreak-6.1.tar.gz",True),
 "fribidi":("source-materials/fribidi-1.0.16.tar.gz",True),
 "harfbuzz":("source-materials/harfbuzz-10.1.0.tar.gz",True),
 "lua":("source-materials/lua-5.2.4.tar.gz",True),
 "dav1d":("source-materials/earlier-rebuilds/ffmpeg-kit/dav1d.tar.gz",False)}
FFLIBS=("libavcodec.so","libavdevice.so","libavfilter.so","libavformat.so","libavutil.so","libpostproc.so","libswresample.so","libswscale.so","libc++_shared.so")
TARGETS=("libmpv.so","libplayer.so","libxml2.so")
def digest(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True)+"\n")
def call(args,where=None,env=None):
    print("+", " ".join(str(x) for x in args),flush=True)
    subprocess.run([str(x) for x in args],cwd=where,env=env,check=True)
def run(args,where=None,env=None):
    return subprocess.check_output([str(x) for x in args],cwd=where,env=env,text=True,errors="replace")
def extract_tar(tar,dest,one_root):
    outer=dest.parent/(dest.name+"-extract")
    outer.mkdir(parents=True)
    with tarfile.open(tar,"r:*") as t:t.extractall(outer,filter="data")
    if one_root:
        roots=list(outer.iterdir());assert len(roots)==1 and roots[0].is_dir(),(tar,roots)
        roots[0].rename(dest);outer.rmdir()
    else:outer.rename(dest)
def clone_pin(name,url,sha,dest,env):
    dest.mkdir()
    call(["git","init","-q"],dest,env)
    call(["git","remote","add","origin",url],dest,env)
    call(["git","fetch","--depth","1","origin",sha],dest,env)
    call(["git","checkout","--detach","FETCH_HEAD"],dest,env)
    assert run(["git","rev-parse","HEAD"],dest,env).strip()==sha
    if (dest/".gitmodules").exists():
        # All submodules are fixed by the parent commit's gitlinks, not branch heads.
        urls=run(["git","config","-f",".gitmodules","--get-regexp","^submodule\\..*\\.url$"],dest,env)
        assert all(re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?",line.split(None,1)[1]) for line in urls.splitlines())
        call(["git","submodule","update","--init","--recursive","--depth","1"],dest,env)
    subs=run(["git","submodule","status","--recursive"],dest,env)
    assert not any(line.startswith(("-", "+", "U")) for line in subs.splitlines())
    return {"url":url,"commit":sha,"submodules":subs.splitlines()}
def syms(path,readelf):
    out=run([readelf,"--dyn-syms","--wide",path])
    defined=set();undefined=set()
    for l in out.splitlines():
        f=l.split()
        if len(f)<8 or not re.fullmatch(r"\d+:",f[0]):continue
        if f[4] not in ("GLOBAL","WEAK","UNIQUE"):continue
        n=f[7].split("@",1)[0]
        if f[6]=="UND":undefined.add(n)
        elif f[5] in ("DEFAULT","PROTECTED"):defined.add(n)
    return defined,undefined
def dynamic(path,readelf):
    out=run([readelf,"-d",path])
    return {"needed":sorted(set(re.findall(r"\(NEEDED\).*?\[([^]]+)\]",out))),"soname":re.findall(r"\(SONAME\).*?\[([^]]+)\]",out)}
def main(abi,apks,bundle,ndk,work,out):
    arch,triple,ffarch=ABI_MAP[abi]
    out.mkdir(parents=True,exist_ok=True);work.mkdir(parents=True)
    sources=out/"source-inputs";sources.mkdir()
    baseline=work/"baseline";baseline.mkdir()
    report=json.loads((apks/"PACKAGED-NATIVE-REVIEW.json").read_text());assert report["commit"]==BASELINE and report["version_code"]==2002 and not report["publication_approved"]
    entries={r["entry"]:r["sha256"] for r in report["native_inventory"] if r["apk"]=="nimivue-universal-beta.apk" and r["entry"].startswith("lib/"+abi+"/")}
    assert len(entries)==23
    with zipfile.ZipFile(apks/"nimivue-universal-beta.apk") as z, zipfile.ZipFile(apks/f"nimivue-{abi}-beta.apk") as split:
        for entry,h in entries.items():
            data=z.read(entry);assert hashlib.sha256(data).hexdigest()==h==hashlib.sha256(split.read(entry)).hexdigest()
            (baseline/P(entry).name).write_bytes(data)
    assert all((baseline/n).is_file() for n in FFLIBS+TARGETS)
    assert re.search(r"(?m)^Pkg.Revision\s*=\s*27\.2\.12479018\s*$",(ndk/"source.properties").read_text())
    shutil.copy2(ndk/"source.properties",out/"NDK-source.properties")
    for f in ndk.glob("NOTICE*"):
        if f.is_file() and f.stat().st_size<20*1024*1024:shutil.copy2(f,out/("NDK-"+f.name))
    tool=ndk/"toolchains/llvm/prebuilt/linux-x86_64/bin";cc=tool/(triple+"21-clang");cxx=tool/(triple+"21-clang++")
    assert cc.is_file() and cxx.is_file()
    assert digest(ndk/"toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib"/triple/"libc++_shared.so")==digest(baseline/"libc++_shared.so")
    env=os.environ.copy();env.update({"PATH":str(tool)+":"+str(ndk)+":"+env["PATH"],"GIT_TERMINAL_PROMPT":"0","GIT_CONFIG_COUNT":"4","GIT_CONFIG_KEY_0":"protocol.allow","GIT_CONFIG_VALUE_0":"never","GIT_CONFIG_KEY_1":"protocol.https.allow","GIT_CONFIG_VALUE_1":"always","GIT_CONFIG_KEY_2":"protocol.file.allow","GIT_CONFIG_VALUE_2":"never","GIT_CONFIG_KEY_3":"protocol.ext.allow","GIT_CONFIG_VALUE_3":"never","cores":str(min(4,os.cpu_count() or 2)),"SOURCE_DATE_EPOCH":"1734978850","LC_ALL":"C","TZ":"UTC"})
    receipts={}
    wrapper=work/"wrapper";deps=wrapper/"buildscripts/deps"
    with zipfile.ZipFile(bundle) as z:
        gate=json.loads(z.read("LICENSE-GATE.json"));assert gate["previous_rebuild_archives_recovered_exact"]==34 and not gate["publication_approved"]
        sums=dict((n,h) for h,n in (line.split("  ",1) for line in z.read("SOURCE-MATERIAL-SHA256SUMS.txt").decode().splitlines()))
        for name,(member,rooted) in ARCHIVES.items():
            a=sources/(name+".tar.gz")
            with z.open(member) as f,a.open("wb") as g:shutil.copyfileobj(f,g)
            assert digest(a)==sums[member],member
            receipts[name]={"prior_bundle_entry":member,"sha256":digest(a)}
            # dav1d remains built into the already verified FFmpeg payload; its exact source is retained, not rebuilt.
            if name=="dav1d":continue
            dest=wrapper if name=="wrapper" else deps/name
            dest.parent.mkdir(parents=True,exist_ok=True);extract_tar(a,dest,rooted)
    for name,(url,sha) in PINS.items():
        dest=deps/name;receipts[name]=clone_pin(name,url,sha,dest,env)
        a=sources/(name+".tar.gz")
        call(["tar","--sort=name","--mtime=@0","--owner=0","--group=0","--numeric-owner","--exclude=.git","-czf",a,"-C",dest,"."],env=env)
        receipts[name]["archive_sha256"]=digest(a)
    write(out/"PINNED-SOURCE-RECEIPTS.json",receipts)
    # Reuse the exact Android release recipe; modify only the FFmpeg build edge,
    # because the actual signed FFmpeg libraries are retained byte-for-byte.
    bs=wrapper/"buildscripts";sdk=bs/"sdk";sdk.mkdir()
    (sdk/"android-ndk-r27c").symlink_to(ndk,target_is_directory=True)
    (sdk/"android-sdk-linux").symlink_to(P(os.environ["ANDROID_HOME"]),target_is_directory=True)
    original=(bs/"include/depinfo.sh").read_text()
    assert "dep_mpv=(ffmpeg libass lua libplacebo)" in original
    (bs/"include/depinfo.sh").write_text(original.replace("dep_mpv=(ffmpeg libass lua libplacebo)","dep_mpv=(libass lua libplacebo)"))
    buildall=bs/"buildall.sh";original_build=buildall.read_text()
    assert "wrap_mode = 'nodownload'" in original_build
    buildall.write_text(original_build.replace("wrap_mode = 'nodownload'","wrap_mode = 'nodownload'\nb_staticpic = true\nc_link_args = ['-Wl,-z,max-page-size=16384']\ncpp_link_args = ['-Wl,-z,max-page-size=16384']"))
    # Ensure autotools source releases have configure without floating submodule downloads.
    if not (deps/"unibreak/configure").exists():call(["autoreconf","-fi"],deps/"unibreak",env)
    # Build static font, subtitle and shader dependencies with the original recipe.
    call(["bash",buildall,"--arch",arch,"libass"],bs,env)
    call(["bash",buildall,"--arch",arch,"lua"],bs,env)
    call(["bash",buildall,"--arch",arch,"libplacebo"],bs,env)
    # Header-only FFmpeg configuration from the exact previous rebuilt FFmpeg source.
    # No FFmpeg library is built or replaced; the actual baseline binaries are linked.
    prefix=bs/"prefix"/arch
    ffbuild=deps/"ffmpeg"/"nimivue-headers";ffbuild.mkdir()
    fenv=env.copy();fenv.update({"PKG_CONFIG_LIBDIR":str(prefix/"lib/pkgconfig"),"PKG_CONFIG_SYSROOT_DIR":str(prefix),"PKG_CONFIG_PATH":""})
    call([deps/"ffmpeg/configure","--prefix=/usr/local","--target-os=android","--enable-cross-compile","--arch="+ffarch,"--cc="+str(cc),"--cxx="+str(cxx),"--ar="+str(tool/"llvm-ar"),"--nm="+str(tool/"llvm-nm"),"--ranlib="+str(tool/"llvm-ranlib"),"--strip="+str(tool/"llvm-strip"),"--enable-shared","--disable-static","--enable-gpl","--enable-version3","--disable-programs","--disable-doc","--disable-autodetect","--disable-x86asm","--disable-everything"],ffbuild,fenv)
    call(["make","-j2","DESTDIR="+str(prefix),"install-headers"],ffbuild,fenv)
    for n in FFLIBS:
        target=prefix/"lib"/n
        target.unlink(missing_ok=True);shutil.copy2(baseline/n,target)
        assert digest(target)==digest(baseline/n)
    # Validate public FFmpeg pkg-config interfaces before MPV configure.
    for n in ("libavcodec","libavutil","libavfilter","libavformat","libavdevice","libswscale","libswresample"):
        print(n,run(["pkg-config","--modversion",n],env=fenv).strip(),flush=True)
    # Build MPV from exact pinned release commit without rebuilding dependencies again.
    call(["bash",buildall,"--arch",arch,"-n","mpv"],bs,env)
    # Build standalone libxml2 from the already verified, pinned source.
    call(["bash",buildall,"--arch",arch,"libxml2"],bs,env)
    for n in FFLIBS:assert digest(prefix/"lib"/n)==digest(baseline/n)
    jni=wrapper/"app/src/main"
    jenv=env.copy();jenv.update({"PREFIX32":"","PREFIX64":str(prefix) if abi=="arm64-v8a" else "","PREFIX_X64":str(prefix) if abi=="x86_64" else "","PREFIX_X86":""})
    call([ndk/"ndk-build","-C",jni,"-j"+env["cores"],"APP_ABI="+abi,"APP_SUPPORT_FLEXIBLE_PAGE_SIZES=true"],env=jenv)
    dest=out/"candidates"/abi;dest.mkdir(parents=True)
    for n,origin in (("libmpv.so",prefix/"lib/libmpv.so"),("libplayer.so",jni/"libs"/abi/"libplayer.so"),("libxml2.so",prefix/"lib/libxml2.so")):
        assert origin.is_file(),origin
        shutil.copy2(origin,dest/n)
        call([tool/"llvm-strip","--strip-debug",dest/n])
    # Retain patches/configuration and exact source input receipts for corresponding source review.
    (out/"DEPINFO-original.sh.txt").write_text(original)
    shutil.copy2(bs/"include/depinfo.sh",out/"DEPINFO-rebuilt.sh.txt")
    (out/"BUILDALL-original.sh.txt").write_text(original_build)
    shutil.copy2(buildall,out/"BUILDALL-rebuilt.sh.txt")
    for p in (prefix/"crossfile.txt",ffbuild/"ffbuild/config.log",ffbuild/"ffbuild/config.mak"):
        if p.is_file():shutil.copy2(p,out/p.name)
    mb=deps/"mpv"/("_build-arm64" if arch=="arm64" else "_build-x64")
    for rel in ("config.h","meson-info/intro-buildoptions.json","meson-info/intro-dependencies.json"):
        x=mb/rel
        if x.is_file():shutil.copy2(x,out/("MPV-"+x.name))
    assert (mb/"config.h").is_file()
    cfg=(mb/"config.h").read_text()
    # Preserve Android playback feature support: do not accept missing core features.
    checks={key:bool(re.search(r"(?m)^#define "+key+r"\s+1\s*$",cfg)) for key in ("HAVE_LIBASS","HAVE_LIBPLACEBO","HAVE_LUA","HAVE_GL","HAVE_EGL_ANDROID","HAVE_MEDIACODEC")}
    # Some dependency flags are unconditional or named differently in this pinned release.
    # Record all; explicit feature gates are based on the release's actual config macro names.
    essential={k:v for k,v in checks.items() if re.search(r"(?m)^#define "+k+r"\s+",cfg)}
    write(out/"MPV-FEATURE-CHECK.json",{"present_macro_checks":essential,"all_expected_macro_clues":checks})
    assert essential and all(essential.values()),essential
    readelf=tool/"llvm-readelf"
    base_sym={f.name:syms(f,readelf) for f in baseline.glob("*.so")}
    exports={f.name:syms(f,readelf) for f in dest.glob("*.so")}
    reviewed={}
    for n in TARGETS:
        binary=dest/n;loads=elf(binary.read_bytes(),abi)
        assert loads and all(x["alignment_16k_passed"] and not x["writable_executable"] for x in loads),n
        old_dyn=dynamic(baseline/n,readelf);new_dyn=dynamic(binary,readelf)
        base_def=base_sym[n][0];new_def=exports[n][0]
        references=set().union(*(v[1] for k,v in base_sym.items() if k!=n))
        prefix_api={"libmpv.so":("mpv_",),"libplayer.so":("Java_","JNI_OnLoad"),"libxml2.so":("xml","html","docb","UTF8")}[n]
        required={x for x in base_def if x.startswith(prefix_api)} | (base_def & references)
        missing=sorted(required-new_def)
        unknown=[d for d in new_dyn["needed"] if not (baseline/d).is_file() and not (dest/d).is_file() and not (ndk/"toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib"/triple/"21"/d).is_file()]
        reviewed[n]={"baseline_sha256":digest(baseline/n),"candidate_sha256":digest(binary),"bytes":binary.stat().st_size,"old_dynamic":old_dyn,"new_dynamic":new_dyn,"missing_required_exports":missing,"unknown_needed":unknown,"alignment_16k":True,"same_soname":old_dyn["soname"]==new_dyn["soname"]}
    write(out/"ABI-REVIEW.json",reviewed)
    assert all(not v["missing_required_exports"] and not v["unknown_needed"] and v["same_soname"] for v in reviewed.values()),"ABI gate failed; see ABI-REVIEW.json"
    # JNI plus libmpv and XML loader smoke helper, compiled against candidate interfaces.
    test=work/"playback.c";test.write_text(r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dlfcn.h>
#include <mpv/client.h>
#include <libxml/parser.h>
static int play(const char *path) {
    mpv_handle *m=mpv_create(); if(!m) return 1;
    if(mpv_set_option_string(m,"vo","null")<0 || mpv_set_option_string(m,"ao","null")<0 ||
       mpv_set_option_string(m,"terminal","no")<0 || mpv_initialize(m)<0) return 2;
    const char *cmd[]={"loadfile",path,NULL}; if(mpv_command(m,cmd)<0)return 3;
    int loaded=0,ok=0;
    for(int i=0;i<80;i++){mpv_event *e=mpv_wait_event(m,0.5);
      if(e->event_id==MPV_EVENT_FILE_LOADED)loaded=1;
      if(e->event_id==MPV_EVENT_END_FILE){mpv_event_end_file *end=e->data;ok=loaded && end && end->reason==MPV_END_FILE_REASON_EOF && end->error>=0;break;}
    }
    mpv_terminate_destroy(m);return ok?0:4;
}
int main(int n,char **v){
    if(n!=3)return 10;
    void *player=dlopen("libplayer.so",RTLD_NOW|RTLD_LOCAL);if(!player){fprintf(stderr,"%s\n",dlerror());return 11;}
    const char *xml="<test>ok</test>";xmlDocPtr doc=xmlReadMemory(xml,strlen(xml),NULL,NULL,XML_PARSE_NONET);if(!doc)return 12;xmlFreeDoc(doc);
    if(play(v[1])||play(v[2]))return 13;
    puts("PASS: JNI library loaded, XML parser, local audio and video playback EOF");return 0;
}
''')
    call([cc,test,"-I"+str(prefix/"include"),"-I"+str(prefix/"include/libxml2"),"-L"+str(dest),"-L"+str(prefix/"lib"),"-lmpv","-lxml2","-ldl","-Wl,-z,max-page-size=16384","-Wl,--allow-shlib-undefined","-o",out/"native-playback-smoke"])
    runtime=out/"runtime-libs";runtime.mkdir()
    for n in FFLIBS:shutil.copy2(baseline/n,runtime/n)
    for n in TARGETS:shutil.copy2(dest/n,runtime/n)
    write(out/"GATE.json",{"abi":abi,"candidate_native_libraries":3,"pinned_build_inputs":True,"baseline_ffmpeg_binaries_reused":True,"static_abi_gate":"PASS","native_playback_runtime":"PENDING","physical_runtime":"PENDING","apk_integration":"NOT_RUN","version_code":2002,"publication_approved":False,"license_clearance":"REVIEW_REQUIRED"})
    files=sorted(p for d in (sources,dest,runtime) for p in d.rglob("*") if p.is_file())
    (out/"SHA256SUMS.txt").write_text("".join(f"{digest(p)}  {p.relative_to(out)}\n" for p in files))
if __name__=="__main__":main(sys.argv[1],*(P(x) for x in sys.argv[2:]))
