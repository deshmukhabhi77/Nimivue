#!/usr/bin/env python3
"""Package only public corresponding source for Nimivue 1.0.11; never compile or sign."""
import hashlib, json, pathlib, re, shutil, subprocess, tarfile, zipfile
from pathlib import Path
ROOT=Path.cwd()
RECIPE=ROOT/"recipe"
OUT=ROOT/"public-release-assets"
OUT.mkdir(exist_ok=False)
BASE_URL="https://github.com/deshmukhabhi77/Nimivue/releases/download/nimivue-beta-2008/Nimivue-1.0.7-2008-Corresponding-Source-Candidate.zip"
BASE_SHA="927e6cb4692a0613e3ad7e24b715927e9c93b247366626e3e8a4f40ab34d54de"
BASE_SIZE=309696656
RECIPE_SHA="5a97bdae950a28d0e7b3db025fd057e6a8b0a06a"
APP=RECIPE/"source"
TAG="nimivue-beta-2012"
SOURCE_NAME="Nimivue-1.0.11-2012-Corresponding-Source.zip"
BASE_NAME="Nimivue-1.0.7-2008-Corresponding-Source-Candidate.zip"
APK=[{"name":"nimivue-arm64-v8a-beta.apk","size":97268225,"sha256":"3f7ba09ad3b81e26d192d0bc15333dbc74b2d442c5739ff75d1839601d730465"},{"name":"nimivue-x86_64-beta.apk","size":108011964,"sha256":"71fb53b749e25c30de82c93f8ba4daf576956a1d755fe87fed32fffcb68ec312"}]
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
# The verified second overlay supersedes the final hashes of paths touched in stage one.
manifest.update(json.loads((RECIPE/"overlay/stability-2012-manifest.json").read_text()))
for name,row in manifest.items():
    target=APP/name
    assert (not target.exists()) if row["after"] is None else sha(target)==row["after"],name
tracked=subprocess.check_output(["git","-C",str(APP),"ls-files","-z"]).decode().split("\0")
sensitive=re.compile(r"(^|/)(\.git($|/)|\.env($|\.)|local\.properties$|google-services\.json$|acra\.properties$)|\.(jks|keystore|p12|pem|key)$",re.I)
assert all(not sensitive.search(name) for name in tracked if name)
app_tar=OUT/"application-source-2012.tar.gz"
# Includes complete tracked source used by the successful public workflow.
run("git","-C",APP,"archive","--format=tar.gz","--prefix=nimivue-1.0.11/","--output="+str(app_tar),"HEAD")
with tarfile.open(app_tar,"r:gz") as t:
    names=set(t.getnames())
    for name,row in manifest.items():
        member="nimivue-1.0.11/"+name
        if row["after"] is None: assert member not in names
        else: assert hashlib.sha256(t.extractfile(member).read()).hexdigest()==row["after"]
recipe_zip=OUT/"Nimivue-Build-5a97bda.zip"
run("git","-C",RECIPE,"archive","--format=zip","--output="+str(recipe_zip),RECIPE_SHA)
readme=f"""# Nimivue 1.0.11 (2012) — corresponding source and build instructions

Dhiyugata Systems under Swaraj Enterprises. Maintained by Abhishek Deshmukh.

The covered combined distribution is GPL v3, with original component licenses and notices retained. All included input source was already public. No private development history or production signing credentials are included.

## Exact source
- application/application-source-2012.tar.gz: complete patched application tree used by the approved public workflow. SHA-256: {sha(app_tar)}
- build/Nimivue-Build-5a97bda.zip: exact public build recipe, including the workflow, security and branding overlay plus the separate Nimi Engine rollback and player stability overlay, path hashes, tests and postprocessing scripts, at commit {RECIPE_SHA}. SHA-256: {sha(recipe_zip)}
- baseline/{BASE_NAME}: unmodified previous corresponding-source archive, SHA-256 {BASE_SHA}. Its unchanged native/dependency source materials, original licenses, notices, build/relinking instructions and native mappings still apply. Use the included 1.0.11 application tree.

The source reconstruction script verifies the baseline and exact pre/post hashes, applies the reviewed security and branding overlay and the 2012 Nimi Engine rollback/player stability changes, and runs seven static tests. The public build was run at https://github.com/deshmukhabhi77/Nimivue-Build/actions/runs/51736537028.

## Rebuild and relink
1. Unpack the baseline ZIP and read its FINAL-REBUILD.md and component license and native source/relinking instructions. All native dependencies remain unchanged from that cleared release.
2. Unpack the build recipe and use scripts/prepare_source.py (or the supplied exact application tar). The recipe obtains the public baseline, validates SHA-256, applies the overlay and creates the required local synthetic Git commit. Use the workflow SDK/JDK versions (Ubuntu 24.04, JDK 17, wrapper 8.13, SDK 36, build tools 35.0.1, NDK 27.1.12297006).
3. In the reconstructed source: ./gradlew spotlessCheck :app:testReleaseUnitTest :app:assemblePreview -Plab-optimized -Pnimivue-continuity-rc -Pnimivue-version=1.0.11 -Pnimivue-version-code=2012 --console=plain --stacktrace
4. From the recipe folder use scripts/package_unsigned.py with ANDROID_HOME and the built APKs. It verifies, aligns and exports unsigned APKs with 46 native entries matching the pinned public 1.0.6 native payload. For native modifications/relinking, use the baseline native source and rebuild instructions and rebuild changed native inputs instead of copying stale libraries. Sign locally using your own key for installations. The official private key is not distributed. Android normally requires matching signing identity to update an existing installed package. You can use your own signature for your own fresh installation or test profile.
5. GitHub's automatic tag source ZIP is not the corresponding-source package. Use this archive.

No APK compilation or signing was performed by the source packaging job. The exact signed APKs were generated by the private signing job and approved for beta publication by the maintainer before physical-device testing. Reboot correction, Play Protect acceptance and in-place OTA installation remain unverified.
"""
src=OUT/SOURCE_NAME
with zipfile.ZipFile(src,"w",compression=zipfile.ZIP_STORED,allowZip64=True) as z:
    z.writestr("FINAL-REBUILD.md",readme)
    z.write(app_tar,"application/application-source-2012.tar.gz")
    z.write(recipe_zip,"build/Nimivue-Build-5a97bda.zip")
    z.write(base,"baseline/"+BASE_NAME)
    for n in ("LICENSE","NOTICE","COPYING"):
        if (APP/n).is_file(): z.write(APP/n,n)
with zipfile.ZipFile(src) as z: assert z.testzip() is None
src_asset={"name":SOURCE_NAME,"url":f"https://github.com/deshmukhabhi77/Nimivue/releases/download/{TAG}/{SOURCE_NAME}","size":src.stat().st_size,"sha256":sha(src),"applicationSourceSha256":sha(app_tar),"recipeArchiveSha256":sha(recipe_zip),"baselineSha256":BASE_SHA}
checks=OUT/"SHA256SUMS.txt"
checks.write_text("".join(a["sha256"]+"  "+a["name"]+"\n" for a in APK+[src_asset]))
result={"product":"Nimivue","version":"1.0.11","versionCode":2012,"tag":TAG,"edition":"Player Stability","publicBuildRecipeCommit":RECIPE_SHA,"buildRun":51736537028,"privateSigningRun":51738485365,"unsignedArtifactSha256":"c83517a409edef94ce9521432aa98d57f3eac2ad9840e60266123dd93d6b4b4a","certificateSha256":"9920ebb17fcad8b086b7f1d482c67d8878de7db69aacc4adfa37f2b76b45b33c","sourceArchive":src_asset,"assets":APK+[{"name":checks.name,"size":checks.stat().st_size,"sha256":sha(checks)}],"sourceLicense":"GPLv3 for covered combined distribution; previously cleared component licenses, native and dependency source materials unchanged and retained.","physicalArm64Runtime":"Pending: maintainer authorized beta OTA before physical testing. The reboot correction, Play Protect, and in-place data preservation are unverified.","physical16KiBRuntime":"Not independently verified; static alignment passed.","nativeEntries":46,"staticTests":7,"playerStabilityTestsPassed":9,"gradleBuild":"success","rebuildForPublication":False}
(OUT/"RELEASE-MANIFEST.json").write_text(json.dumps(result,indent=2)+"\n")
(OUT/"README.md").write_text(f"# Nimivue 1.0.11 (2012) — Player Stability\n\nVersion-matched source: [{SOURCE_NAME}]({src_asset['url']}). Start with FINAL-REBUILD.md. Source SHA-256: `{src_asset['sha256']}`. See RELEASE-MANIFEST.json for evidence. Original component licenses and notices retained. Covered combined distribution under GPL v3. No private keys or private history. Existing approved APKs reused without rebuilding.\n")
print("PASS: verified public base, exact patched application tree and pinned recipe; full source archive",src_asset)
