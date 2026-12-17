"""Report-only review of exact signed Experiment 17 candidate. Never approve distribution."""
import collections
import json
import pathlib
import re
import sys
import zipfile

import nimivue_16_1_audit as audit

BASE = "047d4dbe82425c9b436eb7a00aab4849be8678c9"
original_parser = audit.go_components

def verified_parser(info):
    lines = []
    for line in info.splitlines():
        fields = line.strip().split("\t")
        if fields[0] == "=>" and len(fields) > 1 and fields[1] == "./nimivue-anet":
            assert re.match(r"\s*dep\tgithub.com/wlynxg/anet\tv0.0.5(?:\t|$)", lines[-1])
            lines.append("\t=>\tgithub.com/wlynxg/anet\tv0.0.5")
        else:
            lines.append(line)
    return original_parser("\n".join(lines))

def main(folder, evidence, out, tools):
    out.mkdir(parents=True, exist_ok=True)
    audit.BASE = BASE
    audit.go_components = verified_parser
    actual = audit.inventory(folder, out, str(tools/"apksigner"), str(tools/"aapt"))
    previous = json.loads((evidence/"PACKAGED-NATIVE-REVIEW.json").read_text())
    native = json.loads((evidence/"ALL-ABI-COMPATIBILITY.json").read_text())
    proof = json.loads((evidence/"DEBUG-STRIP-PROOF.json").read_text())
    prior = {(r["apk"],r["entry"]):r["sha256"] for r in previous["entries"]}
    seen = {(r["apk"],r["entry"]):r["sha256"] for r in actual["libraries"]}
    assert seen == prior
    for row in actual["go_binaries"]:
        abi = row["abi"]
        assert row["sha256"] == native[abi]["candidate_sha256"] == proof[abi]["stripped_sha256"]
        assert row["components"] == native[abi]["components"]
        assert proof[abi]["program_headers_unchanged"]
    plan = json.loads((folder/"OTA-RELEASE-PLAN.json").read_text())
    assert plan["source_commit"] == BASE and plan["version_code"] == 2002 and not plan["publication_approved"]
    assert plan["tag_name"] == "nimivue-beta-2002" and plan["draft"] and plan["prerelease"]
    assert len(plan["assets"]) == 5
    assert {item["name"] for item in plan["assets"]} == {p.name for p in folder.glob("*.apk")}
    assert plan["name"] == "Nimivue 1.0.1"
    recorded = {line.split()[1].removeprefix("./"): line.split()[0] for line in (folder/"SHA256SUMS.txt").read_text().splitlines()}
    assert set(recorded) == {p.name for p in folder.glob("*.apk")}
    assert all(audit.digest(folder/name) == digest for name,digest in recorded.items())
    for item in plan["assets"]:
        path=folder/item["name"]
        assert item["digest"]=="sha256:"+audit.digest(path)
        assert item["size"]==path.stat().st_size and 0<item["size"]<=300*1024*1024
    audit.scan_selected(evidence,out,actual)
    mapping=json.loads((out/"NATIVE-OWNERSHIP.json").read_text())
    byentry={(r["apk"],r["entry"]):r for r in mapping}
    blockers=[]
    owners=collections.defaultdict(set)
    unique={}
    for row in actual["libraries"]:
        key=(row["apk"],row["entry"])
        owner=byentry[key]
        name=row["entry"].split("/")[-1]
        if name=="libtorrserver.so":
            status="exact_rebuilt_source_candidate"
            candidates=["Verified 16.4.1 staged native replacement"]
        else:
            status=owner["status"]
            candidates=sorted({r["component"] for r in owner["matches"] or owner["name_candidates"]})
        if "universal" not in row["apk"]:
            unique[row["entry"]]={"sha256":row["sha256"],"owner_status":status,"owners":candidates,
                                  "alignment_16k_passed":row["alignment_16k_passed"],
                                  "writable_executable":any(s["writable_executable"] for s in row["segments"]),
                                  "license_clues":row.get("embedded_clues",[]),
                                  "license_status":"review_required"}
            owners[status].add(row["entry"])
            if not row["alignment_16k_passed"] or any(s["writable_executable"] for s in row["segments"]):
                blockers.append({"entry":row["entry"],"owners":candidates,"owner_status":status,
                                 "alignment_16k_passed":row["alignment_16k_passed"],
                                 "writable_executable":any(s["writable_executable"] for s in row["segments"])})
    advisories=json.loads((out/"RESOLVED-ADVISORIES.json").read_text())
    summary={k:{"selected_count":advisories[k]["selected_count"],
                "matched_components":sum(bool(v) for v in advisories[k]["matches"].values())}
             for k in ("preview","release","go")}
    audit.write(out/"RELEASE-GATE-REPORT.json",{
        "candidate_source":BASE,"apk_count":len(actual["apks"]),"native_inventory_records":len(actual["libraries"]),
        "unique_abi_library_records":len(unique),"native_ownership_counts":{k:len(v) for k,v in owners.items()},
        "native_review":unique,"native_alignment_or_wx_findings":blockers,"coordinate_advisory_summary":summary,
        "production_release_approved":False,"status":"review_required",
        "open_gates":["Unresolved embedded native source version/license compliance and applicable corresponding source requirements",
                      "Remaining exact-candidate ELF alignment findings; isolated Experiment 16.6 trial does not establish integration","Physical-device playback and performance tests",
                      "Production publication remains disabled; controlled emulator results require physical-device confirmation"],
        "scope":"Report of actual signed APKs; no claim of exhaustive native advisory coverage or legal clearance"})
    print("Review completed; unique alignment/WX findings:",len(blockers),"; release approval remains false.")

if __name__=="__main__":
    main(*(pathlib.Path(x) for x in sys.argv[1:]))
