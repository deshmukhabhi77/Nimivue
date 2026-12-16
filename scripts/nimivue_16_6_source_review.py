"""Read-only dependency/source metadata discovery; no downloaded code is executed."""
import json
import pathlib
import sys
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from nimivue_osv_audit import audit

coords=["me.zhanghai.android.libarchive:library:1.1.4",
        "com.github.jmir1:ffmpeg-kit:1.18",
        "com.github.tachiyomiorg:image-decoder:41c059e540",
        "app.cash.quickjs:quickjs-android:0.9.2",
        "com.github.requery:sqlite-android:3.45.0",
        "io.github.secozzi:torrserver:0.1.1"]

def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Nimivue-source-review"})
    with urllib.request.urlopen(req,timeout=25) as response:
        b=response.read(1024*1024+1)
        if len(b)>1024*1024:raise ValueError("Metadata response too large")
        return b

def main(out):
    report={}
    matches=audit(coords)
    for coord in coords:
        group,name,version=coord.split(":")
        url="https://jitpack.io/" if group.startswith("com.github.") else "https://repo.maven.apache.org/maven2/"
        url+=group.replace(".","/")+f"/{name}/{version}/{name}-{version}.pom"
        row={"pom_url":url,"osv_coordinate_matches":matches[coord],"source_provenance":"unverified",
             "license_status":"review_required"}
        try:
            root=ET.fromstring(get(url))
            def val(path):
                node=root.find(path)
                return node.text.strip() if node is not None and node.text else None
            row["project_url"]=val("{*}url")
            row["scm_url"]=val("{*}scm/{*}url")
            row["scm_tag"]=val("{*}scm/{*}tag")
            row["declared_licenses"]=[{"name":x.findtext("{*}name"),"url":x.findtext("{*}url")}
                                     for x in root.findall("{*}licenses/{*}license")]
            row["metadata_status"]="pom_retrieved"
        except (urllib.error.URLError,ValueError,ET.ParseError,TimeoutError) as exc:
            row["metadata_status"]="unavailable"
            row["error_type"]=type(exc).__name__
        report[coord]=row
    (out/"DEPENDENCY-SOURCE-METADATA.json").write_text(json.dumps(report,indent=2)+"\n")
    print("Retained dependency coordinate advisory results and POM source/license declarations; exact native source review remains required.")

if __name__=="__main__":
    main(pathlib.Path(sys.argv[1]))
