"""Private provenance review: authenticate source archives and inventory notices, never certify legal compliance."""
import csv
import hashlib
import json
import pathlib
import re
import sys
import tarfile

FAMILIES={
    "torrserver": ["libtorrserver.so"],
    "ffmpeg-kit": ["libavcodec.so","libavdevice.so","libavfilter.so","libavformat.so","libavutil.so","libffmpegkit.so","libffmpegkit_abidetect.so","libpostproc.so","libswresample.so","libswscale.so"],
    "libarchive":["libarchive-jni.so"],"sqlite":["libsqlite3x.so"],
    "image":["libimagedecoder.so"],"quickjs":["libquickjs.so"],
}
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def write(p,value):
    p.write_text(json.dumps(value,sort_keys=True,indent=2)+"\n")
def read_tsv(path):
    with path.open() as f:return list(csv.DictReader(f,delimiter="\t"))
def normal(s):
    return "lib/"+"/".join(s.split("/")[1:])
def main(source,baseline,orig,validated,out):
    out.mkdir(parents=True,exist_ok=True)
    unique={}
    for r in json.loads((baseline/"RETAINED-ELF-INVENTORY.json").read_text()):
        n=r["entry"]
        assert n.startswith(("lib/arm64-v8a/","lib/x86_64/")) and r["alignment_16k_passed"] and not r["writable_executable"]
        if n in unique:assert unique[n]==r["sha256"]
        unique[n]=r["sha256"]
    assert len(unique)==46
    old={r["native_entry"]:r["sha256"] for r in read_tsv(orig/"NATIVE-LIBRARIES.tsv") if r["apk"]=="nimivue-universal-beta.apk"}
    aar=read_tsv(validated/"preview/AAR-NATIVE-LIBRARIES.tsv")
    archived={}
    for family in FAMILIES:
        root=source/family
        manifest=root/("TORRSERVER-SOURCE-ARCHIVE-SHA256.txt" if family=="torrserver" else "SOURCE-ARCHIVE-SHA256SUMS.txt")
        assert manifest.is_file()
        archives=[]
        for line in manifest.read_text().splitlines():
            if not line.strip():continue
            checksum,name=line.split(maxsplit=1)
            name=name.lstrip("*")
            p=(root/name).resolve()
            assert p.is_relative_to(root.resolve()) and p.is_file() and digest(p)==checksum
            if not tarfile.is_tarfile(p):continue
            notices=[]
            with tarfile.open(p,"r:*") as t:
                for m in t:
                    if m.isfile() and re.match(r"(?i)^(licen[cs]e|copying|notice|copyright|authors)([._-]|$)",pathlib.PurePosixPath(m.name).name):
                        if m.size>10*1024*1024:
                            notices.append({"path":m.name,"bytes":m.size,"status":"large_notice_requires_review"})
                        else:
                            f=t.extractfile(m);assert f is not None
                            with f: h=hashlib.file_digest(f,"sha256").hexdigest()
                            notices.append({"path":m.name,"bytes":m.size,"sha256":h})
            archives.append({"filename":p.name,"sha256":checksum,"notice_files":notices})
        assert archives and any(a["notice_files"] for a in archives),family
        limitation=root/"PROVENANCE-LIMITATIONS.txt"
        archived[family]={"archives":archives,"scope":"authenticated archive and notice inventory only; not a legal conclusion",
                          "limitations":limitation.read_text() if limitation.exists() else "Review exact source-to-binary and license obligations."}
    write(out/"SOURCE-ARCHIVE-NOTICE-INVENTORY.json",archived)
    rows=[]
    for n,candidate in sorted(unique.items()):
        original=old[n]
        candidates=sorted({r["component"] for r in aar if normal(r["native_entry"])==n})
        exact=sorted({r["component"] for r in aar if normal(r["native_entry"])==n and r["sha256"]==original})
        name=n.rsplit("/",1)[1]
        family=next((f for f,libs in FAMILIES.items() if name in libs),None)
        rows.append({"entry":n,"sha256":candidate,"original_sha256":original,"changed":candidate!=original,
                     "aar_coordinate_candidates":candidates,"exact_original_aar_matches":exact,"available_source_evidence_family":family,
                     "license_clearance":"unresolved","required_review":"Confirm exact corresponding source, build/relinking material as applicable and notices; assess compatibility and distribution rights."})
    write(out/"NATIVE-LICENSE-MATRIX.json",rows)
    write(out/"LICENSE-GATE.json",{"native_abi_library_count":len(rows),"source_archive_families_authenticated":len(archived),
         "has_source_evidence_family":sum(x["available_source_evidence_family"] is not None for x in rows),
         "exact_original_aar_match_count":sum(bool(x["exact_original_aar_matches"]) for x in rows),
         "license_clearance":"REVIEW_REQUIRED","publication_approved":False,
         "open_gates":["Exact source-to-binary linkage for every distributed native component, including unchanged AAR libraries",
                       "Complete corresponding source and build/relinking materials and applicable license compatibility review",
                       "Third-party credits, notices, distribution rights, privacy/tracker terms, and physical-device review"],
         "scope":"Evidence inventory. Presence of archive or license text is not license clearance."})
    print("PASS: authenticated six prior source archive families and indexed notice files; 46 native ABI/library rows recorded. License clearance still requires review.")
if __name__=="__main__":
    if len(sys.argv)!=6:raise SystemExit("usage: SOURCE_ROOT BASELINE_EVIDENCE ORIGINAL_SECURITY VALIDATED_GRAPH OUTPUT")
    main(*(pathlib.Path(p) for p in sys.argv[1:]))
