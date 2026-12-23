#!/usr/bin/env python3
"""Package only public corresponding source for Nimivue 1.0.9; never compile or sign."""
import hashlib, json, pathlib, re, shutil, subprocess, tarfile, zipfile
from pathlib import Path
ROOT=Path.cwd()
RECIPE=ROOT/"recipe"
OUT=ROOT/"public-release-assets"
OUT.mkdir(exist_ok=False)
BASE_URL="https://github.com/deshmukhabhi77/Nimivue/releases/download/nimivue-beta-2008/Nimivue-1.0.7-2008-Corresponding-Source-Candidate.zip"
BASE_SHA="927e6cb4692a0613e3ad7e24b715927e9c93b247366626e3e8a4f40ab34d54de"
BASE_SIZE=309696656
RECIPE_SHA="92a57d29f36b85ee89f8a67ad8dd65192dadda0e"
APP=RECIPE/"source"
TAG="nimivue-beta-2010"
SOURCE_NAME="Nimivue-1.0.9-2010-Corresponding-Source.zip"
BASE_NAME="Nimivue-1.0.7-2008-Corresponding-Source-Candidate.zip"
APK=[{"name":"nimivue-arm64-v8a-beta.apk","size":97268225,"sha256":"e3c1bafd097e7e22a1224120b777474ab79f48da57e390cbc657ef76ef846686"},{"name":"nimivue-x86_64-beta.apk","size":108011964,"sha256":"14243a8bb087130b7e65040c5e0357e40e766660574076759bda0e170cf37d01"}]
def sha(path):
    with Path(path).open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def run(*args,cwd=None):
    subprocess.run(list(map(str,args)),cwd=cwd,check=True)
assert subprocess.check_output(["git","-C",str(RECIPE),"rev-parse","HEAD"],text=True).strip()==RECIPE_SHA
base=OUT/BASE_NAME
run("curl","--fail","--location","--retry","3","--silent","--show-error","-o",base,BASE_URL)
assert base.stat().st_size==BASE_SIZE and sha(base)==BASE_SHA
# Exact pinned public reconstruction procedure (no compilation).
run("python3",RECIPE/"scripts/prepare_source.py")
manifest=json.loads((RECIPE/"overlay/manifest.json").read_text())
for name,row in manifest.items():
    target=APP/name
    assert (not target.exists()) if row["after"] is None else sha(target)==row["after"],name
tracked=subprocess.check_output(["git","-C",str(APP),"ls-files","-z"]).decode().split("\0")
sensitive=re.compile(r"(^|/)(\.git($|/)|\.env($|\.)|local\.properties$|google-services\.json$|acra\.properties$)|\.(jks|keystore|p12|pem|key)$",re.I)
assert all(not sensitive.search(name) for name in tracked if name)
app_tar=OUT/"application-source-2010.tar.gz"
# Includes complete tracked source used by the successful public workflow.
run("git","-C",APP,"archive","--format=tar.gz","--prefix=nimivue-1.0.9/","--output="+str(app_tar),"HEAD")
with tarfile.open(app_tar,"r:gz") as t:
    names=set(t.getnames())
    for name,row in manifest.items():
        member="nimivue-1.0.9/"+name
        if row["after"] is None: assert member not in names
        else: assert hashlib.sha256(t.extractfile(member).read()).hexdigest()==row["after"]
recipe_zip=OUT/"Nimivue-Build-92a57d2.zip"
run("git","-C",RECIPE,"archive","--format=zip","--output="+str(recipe_zip),RECIPE_SHA)
readme=f"""# Nimivue 1.0.9 (2010) — corresponding source and build instructions

Dhiyugata Systems under Swaraj Enterprises; maintained by Abhishek Deshmukh.

The covered combined distribution is GPL v3, with original component licenses and notices retained. All included input source was already public; no private development history or production signing credentials are included.

## Exact source
- application/application-source-2010.tar.gz: complete patched application tree used by the approved public workflow. SHA-256: {sha(app_tar)}
- build/Nimivue-Build-92a57d2.zip: exact public build recipe, including the workflow, security and branding overlay, path hashes, tests and postprocessing scripts, at commit {RECIPE_SHA}. SHA-256: {sha(recipe_zip)}
- baseline/{BASE_NAME}: unmodified previous corresponding-source archive, SHA-256 {BASE_SHA}. Its unchanged native/dependency source materials, original licenses, notices, build/relinking instructions and native mappings still apply; its older application snapshot is historical, not 1.0.9.

The source reconstruction script verifies the baseline and exact pre/post hashes, applies the reviewed security and branding changes, and runs seven static tests. The public build was run at https://github.com/deshmukhabhi77/Nimivue-Build/actions/runs/51261931981.

## Rebuild and relink
1. Unpack the baseline ZIP and read its FINAL-REBUILD.md and component license and native source/relinking instructions. All native dependencies remain unchanged from that cleared release.
2. Unpack the build recipe and use scripts/prepare_source.py (or the supplied exact application tar). The recipe obtains the public baseline, validates SHA-256, applies the overlay and creates the required local synthetic Git commit. Use the workflow SDK/JDK versions (Ubuntu 24.04, JDK 17, wrapper 8.13, SDK 36, build tools 35.0.1, NDK 27.1.12297006).
3. In the reconstructed source: ./gradlew spotlessCheck :app:testReleaseUnitTest :app:assemblePreview -Plab-optimized -Pnimivue-continuity-rc -Pnimivue-version=1.0.9 -Pnimivue-version-code=2010 --console=plain --stacktrace
4. From the recipe folder use scripts/package_unsigned.py with ANDROID_HOME and the built APKs. It verifies, aligns and exports unsigned APKs with 46 native entries matching the pinned public 1.0.6 native payload. For native modifications/relinking, use the baseline native source and rebuild instructions and rebuild changed native inputs instead of copying stale libraries. Sign locally using your own key for installations; the official private key is not distributed. Android normally requires matching signing identity to update an existing installed package; you can use your own signature for your own fresh installation or test profile.
5. GitHub's automatic tag source ZIP is not the corresponding-source package. Use this archive.

No APK compilation or signing was performed by the source packaging job. The exact signed APKs were generated by the verified previous private signing job and approved by the maintainer following phone testing.
"""
src=OUT/SOURCE_NAME
with zipfile.ZipFile(src,"w",compression=zipfile.ZIP_STORED,allowZip64=True) as z:
    z.writestr("FINAL-REBUILD.md",readme)
    z.write(app_tar,"application/application-source-2010.tar.gz")
    z.write(recipe_zip,"build/Nimivue-Build-92a57d2.zip")
    z.write(base,"baseline/"+BASE_NAME)
    for n in ("LICENSE","NOTICE","COPYING"):
        if (APP/n).is_file(): z.write(APP/n,n)
with zipfile.ZipFile(src) as z: assert z.testzip() is None
src_asset={"name":SOURCE_NAME,"url":f"https://github.com/deshmukhabhi77/Nimivue/releases/download/{TAG}/{SOURCE_NAME}","size":src.stat().st_size,"sha256":sha(src),"applicationSourceSha256":sha(app_tar),"recipeArchiveSha256":sha(recipe_zip),"baselineSha256":BASE_SHA}
checks=OUT/"SHA256SUMS.txt"
checks.write_text("".join(a["sha256"]+"  "+a["name"]+"\n" for a in APK+[src_asset]))
result={"product":"Nimivue","version":"1.0.9","versionCode":2010,"tag":TAG,"edition":"Lunar Wolf","publicBuildRecipeCommit":RECIPE_SHA,"buildRun":51261931981,"privateSigningRun":51267958030,"unsignedArtifactSha256":"cfbcfede52c6246a50eaea3106b8552d74706e71f8bc6737ac41dd4589e86901","certificateSha256":"9920ebb17fcad8b086b7f1d482c67d8878de7db69aacc4adfa37f2b76b45b33c","sourceArchive":src_asset,"assets":APK+[{"name":checks.name,"size":checks.stat().st_size,"sha256":sha(checks)}],"sourceLicense":"GPLv3 for covered combined distribution; previously cleared component licenses, native and dependency source materials unchanged and retained.","physicalArm64Runtime":"Maintainer confirmed testing, playback, extensions, logo, data retention and Play Protect on phone; no independent device observation.","physical16KiBRuntime":"Not independently verified; static alignment passed.","nativeEntries":46,"staticTests":7,"gradleBuild":"success","rebuildForPublication":False}
(OUT/"RELEASE-MANIFEST.json").write_text(json.dumps(result,indent=2)+"\n")
(OUT/"README.md").write_text(f"# Nimivue 1.0.9 (2010) — Lunar Wolf Edition\n\nVersion-matched source: [{SOURCE_NAME}]({src_asset['url']}). Start with FINAL-REBUILD.md. Source SHA-256: `{src_asset['sha256']}`. See RELEASE-MANIFEST.json for evidence. Original component licenses and notices retained; covered combined distribution under GPL v3. No private keys or private history. Existing approved APKs reused without rebuilding.\n")
print("PASS: verified public base, exact patched application tree and pinned recipe; full source archive",src_asset)
