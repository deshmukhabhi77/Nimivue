#!/usr/bin/env python3
"""Native provenance and Go advisory evidence. Never load native code."""
import csv
import datetime
import hashlib
import json
import pathlib
import re
import sys
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO

from nimivue_osv_audit import audit

ABIS = {"arm64-v8a", "armeabi-v7a", "x86", "x86_64"}
HEX = re.compile(r"[0-9a-f]{64}")
VERSION = re.compile(r"v[0-9][^\s:]*")
MAVEN = "https://repo.maven.apache.org/maven2/io/github/secozzi/torrserver/0.1.1/torrserver-0.1.1"


def read_tsv(path, fields):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if reader.fieldnames != fields:
            raise ValueError(f"Unexpected header: {path.name}")
        rows = list(reader)
    if not rows or any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError(f"Empty or malformed manifest: {path.name}")
    return rows


def write_report(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def origin_report(directory):
    inventory = directory / "NATIVE-LIBRARIES.tsv"
    aar = directory / "AAR-NATIVE-LIBRARIES.tsv"
    external = read_tsv(directory / "EXTERNAL-ARTIFACTS.tsv", ["component", "artifact", "bytes", "sha256"])
    apk_rows = read_tsv(inventory, ["apk", "native_entry", "uncompressed_bytes", "sha256"])
    aar_rows = read_tsv(aar, ["component", "artifact", "artifact_sha256", "native_entry", "bytes", "sha256"])
    resolved = {(row["component"], row["artifact"], row["sha256"]) for row in external}
    index = {}
    for row in aar_rows:
        if (row["component"], row["artifact"], row["artifact_sha256"]) not in resolved:
            raise ValueError("AAR origin is not tied to the resolved artifact manifest")
        path = row["native_entry"].split("/")
        if len(path) != 3 or path[0] not in {"jni", "lib"} or not path[2].endswith(".so"):
            raise ValueError("Unexpected AAR native entry")
        if not HEX.fullmatch(row["sha256"]) or int(row["bytes"]) <= 0:
            raise ValueError("Invalid AAR library hash or size")
        index.setdefault(tuple(path[1:]), []).append(row)
    results = []
    for row in apk_rows:
        path = row["native_entry"].split("/")
        if len(path) != 3 or path[0] != "lib" or path[1] not in ABIS or not path[2].endswith(".so"):
            raise ValueError("Unexpected APK native entry")
        if not HEX.fullmatch(row["sha256"]) or int(row["uncompressed_bytes"]) <= 0:
            raise ValueError("Invalid APK native hash or size")
        candidates = index.get(tuple(path[1:]), [])
        matches = [c for c in candidates if c["sha256"] == row["sha256"] and c["bytes"] == row["uncompressed_bytes"]]
        status = "exact" if matches else ("name_only" if candidates else "not_mapped")
        results.append(dict(row, status=status, exact_origins=matches, candidate_origins=candidates))
    counts = {status: sum(r["status"] == status for r in results) for status in ("exact", "name_only", "not_mapped")}
    write_report(directory / "NATIVE-ORIGINS.json", {
        "scope": "Hash mapping to resolved AAR/JAR payloads; unmatched entries may be transformed or project-built. Exact matches prove binary provenance, not source or license clearance.",
        "native_manifest_sha256": sha(inventory),
        "aar_manifest_sha256": sha(aar),
        "external_manifest_sha256": sha(directory / "EXTERNAL-ARTIFACTS.tsv"),
        "counts": counts,
        "libraries": results,
    })
    print("Native binary origin counts:", counts)


def parse_go(lines):
    first = re.fullmatch(r"libtorrserver\.so:\s+go([0-9]+(?:\.[0-9]+){2})", lines[0].strip()) if lines else None
    if not first:
        raise ValueError("Missing Go toolchain version")
    deps = []
    replacements = []
    pending = None
    build = {}
    for line in lines[1:]:
        tokens = line.strip().split("\t")
        if tokens[0] == "dep":
            if pending is not None:
                raise ValueError("Missing replacement module")
            if len(tokens) not in (3, 4) or not VERSION.fullmatch(tokens[2]):
                raise ValueError("Malformed Go module dependency")
            original = {"path": tokens[1], "version": tokens[2]}
            if len(tokens) == 4 and tokens[3].startswith("h1:"):
                deps.append(dict(original, checksum=tokens[3]))
            elif len(tokens) == 3 or not tokens[3]:
                pending = original
            else:
                raise ValueError("Missing Go module checksum")
        elif tokens[0] == "=>":
            if pending is None or len(tokens) != 4 or not VERSION.fullmatch(tokens[2]) or not tokens[3].startswith("h1:"):
                raise ValueError("Unsupported or unresolved Go module replacement")
            replacement = {"path": tokens[1], "version": tokens[2], "checksum": tokens[3]}
            deps.append(replacement)
            replacements.append({"requested": pending, "embedded": replacement})
            pending = None
        elif tokens[0] == "build" and len(tokens) >= 2 and "=" in tokens[1]:
            key, value = tokens[1].split("=", 1)
            build[key] = value
    if pending is not None or not deps:
        raise ValueError("Incomplete Go module inventory")
    return {"toolchain": first.group(1), "dependencies": deps, "replacements": replacements, "build": build}


def go_report(directory):
    clue_path = directory / "NATIVE-LICENSE-CLUES.json"
    native_path = directory / "NATIVE-LIBRARIES.tsv"
    native_rows = read_tsv(native_path, ["apk", "native_entry", "uncompressed_bytes", "sha256"])
    native_keys = {(r["apk"], r["native_entry"], r["sha256"]) for r in native_rows}
    report = {"scope": "Go module/version and standard-library OSV matches; not call-level analysis, native C/C++ coverage, or release clearance.",
              "queried_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "native_manifest_sha256": sha(native_path), "clues_sha256": sha(clue_path), "status": "incomplete"}
    try:
        builds = {}
        coords = set()
        for item in json.loads(clue_path.read_text(encoding="utf-8"))["libraries"]:
            entry = item["entry"]
            if not entry.endswith("/libtorrserver.so"):
                continue
            abi = entry.split("/")[1]
            if abi not in ABIS or abi in builds or item.get("go_build_info_status") != 0:
                raise ValueError("Missing or duplicate Go ABI metadata")
            if (item["apk"], entry, item["sha256"]) not in native_keys:
                raise ValueError("Go build info hash does not match APK inventory")
            parsed = parse_go(item["go_build_info"])
            builds[abi] = dict(parsed, library_sha256=item["sha256"])
            coords.update(f'{m["path"]}:{m["version"]}' for m in parsed["dependencies"])
            coords.add(f'stdlib:{parsed["toolchain"]}')
        if set(builds) != ABIS:
            raise ValueError("Expected Go build information for all four ABI splits")
        report.update(builds=builds, unique_components=len(coords))
        report["components"] = audit(sorted(coords), ecosystem="Go")
        report["components_with_matches"] = sum(bool(ids) for ids in report["components"].values())
        report["status"] = "completed_review_required"
    finally:
        write_report(directory / "GO-OSV-REPORT.json", report)
    print("Embedded Go components scanned:", report["unique_components"])
    print("Go components with advisory matches:", report["components_with_matches"])


def retrieve(url, limit):
    request = urllib.request.Request(url, headers={"User-Agent": "Nimivue-release-audit"})
    with urllib.request.urlopen(request, timeout=45) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Metadata asset exceeds review size limit")
    return data


def source_metadata(directory):
    report = {"scope": "Discovery of Maven source metadata only; matching modified native tree and complete corresponding source must still be independently established."}
    for suffix in (".pom", "-sources.jar"):
        item = {"url": MAVEN + suffix}
        try:
            data = retrieve(item["url"], 16 * 1024 * 1024)
            item.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), status="retrieved")
            if suffix == ".pom":
                root = ET.fromstring(data)
                def val(name):
                    return root.findtext("{*}" + name)
                item["coordinates"] = [val("groupId"), val("artifactId"), val("version")]
                if item["coordinates"] != ["io.github.secozzi", "torrserver", "0.1.1"]:
                    raise ValueError("Unexpected POM coordinates")
                item["scm"] = {e.tag.rsplit("}", 1)[-1]: e.text for e in root.findall("{*}scm/*")}
                item["licenses"] = [{e.tag.rsplit("}", 1)[-1]: e.text for e in license_node} for license_node in root.findall("{*}licenses/{*}license")]
                item["project_url"] = val("url")
            else:
                with zipfile.ZipFile(BytesIO(data)) as archive:
                    files = [f.filename for f in archive.infolist() if not f.is_dir()]
                    item["file_count"] = len(files)
                    item["go_source_count"] = sum(name.endswith(".go") for name in files)
                    item["go_build_file_count"] = sum(name.rsplit("/", 1)[-1] in ("go.mod", "go.sum") for name in files)
                    item["files"] = files[:1000]
                    item["list_truncated"] = len(files) > 1000
        except urllib.error.HTTPError as error:
            item.update(status="not_retrieved", http_status=error.code)
        except Exception as error:
            item.update(status="not_retrieved", error=type(error).__name__)
        report[suffix] = item
    write_report(directory / "TORRSERVER-SOURCE-METADATA.json", report)
    print("TorrServer source metadata discovery complete; review still required.")


class GoParserTests(unittest.TestCase):
    def test_replaced_module_uses_actual_version(self):
        lines = ["libtorrserver.so: go1.26.4", "\tdep\toriginal\tv1.0.0", "\t=>\tfork\tv1.2.0\th1:abc",
                 "\tdep\tordinary\tv2.0.0\th1:xyz", "\tbuild\tvcs.modified=true"]
        parsed = parse_go(lines)
        self.assertEqual([(x["path"], x["version"]) for x in parsed["dependencies"]], [("fork", "v1.2.0"), ("ordinary", "v2.0.0")])
        self.assertEqual(parsed["replacements"][0]["requested"]["path"], "original")
        self.assertEqual(parsed["build"]["vcs.modified"], "true")

    def test_unresolved_replacement_rejected(self):
        with self.assertRaises(ValueError):
            parse_go(["libtorrserver.so: go1.26.4", "\tdep\toriginal\tv1.0.0"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv) == 3:
        {"origins": origin_report, "go": go_report, "sources": source_metadata}[sys.argv[1]](pathlib.Path(sys.argv[2]))
    else:
        raise SystemExit("Usage: nimivue_native_review.py {origins|go|sources} DIRECTORY")
