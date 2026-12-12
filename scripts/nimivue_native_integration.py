#!/usr/bin/env python3
"""Local-only AAR integration; fail on static ABI or dependency drift."""
import csv
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import os
import xml.etree.ElementTree as ET
import zipfile

from nimivue_native_review import parse_go
from nimivue_osv_audit import audit
from nimivue_anet_compat import normalize_embedded
from nimivue_resilient_download import ensure_verified_file

FFMPEG = ("libavcodec.so", "libavdevice.so", "libavfilter.so", "libavformat.so",
          "libavutil.so", "libswresample.so", "libswscale.so")
PACKAGES = [
    ("com.github.aniyomiorg:aniyomi-mpv-lib:1.18.n",
     "https://github.com/aniyomiorg/aniyomi-mpv-lib/releases/download/1.17.n/aniyomi-mpv-lib-1.17.n.aar",
     "https://www.jitpack.io", "a08c2d3345fb1f46f7ffe2f68999f244666de4a1ed1f90a0cef6c1c761a6d793",
     14864948, ("libxml2.so", "libpostproc.so", "libmpv.so")),
    ("com.github.jmir1:ffmpeg-kit:1.18",
     "https://github.com/jmir1/ffmpeg-kit/releases/download/1.18/aniyomi-ffmpeg-kit-1.18.aar",
     "https://www.jitpack.io", "f3cfbd97f85ba25bcd6c594227d10df612f69ad4499576b65a4aa01190be21d9",
     47153031, FFMPEG),
    ("io.github.secozzi:torrserver:0.1.1",
     "https://repo.maven.apache.org/maven2/io/github/secozzi/torrserver/0.1.1/torrserver-0.1.1.aar",
     "https://repo.maven.apache.org/maven2", "b59452445baf3a130444bf74ebd3bf4dc8279bfd772309493b29fe5eda5ca713",
     29891924, ("libtorrserver.so",)),
]
TARGETS = {lib for package in PACKAGES for lib in package[5]}
ENTRY = "jni/arm64-v8a/"
UNRELATED_EXTERNAL = "a3a3d22a90db16ea339fcb0056e09d15fc8fa1d1c92d965131c6d1da69145731"
UNRELATED_NATIVE = "38e3fceebd10042064693ab376d3f7e8f60ec8cfcc88e0e1298a46d854aa6370"
GO_MINIMUM = {"github.com/quic-go/quic-go": (0, 59, 1), "golang.org/x/crypto": (0, 61, 0),
              "golang.org/x/image": (0, 45, 0), "golang.org/x/net": (0, 65, 0),
              "golang.org/x/text": (0, 45, 0), "golang.org/x/sys": (0, 51, 0)}
GO_TOOLCHAIN = "1.26.12"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


POM_HASHES = {
    "com.github.aniyomiorg:aniyomi-mpv-lib:1.18.n": "4e48c26706f729a8424680bc5d08a699341102f2420d4f6d5abe8737d8eb1a77",
    "com.github.jmir1:ffmpeg-kit:1.18": "c008f133a1b9998e597f4875854d0a5ba0a2145b53bc674d5dbd83920bcc2d90",
    "io.github.secozzi:torrserver:0.1.1": "904c702b13989ea8deee27a369e44dbf580c81ab9ef5d927c9c50768ca8cfeac",
}


def gradle_candidates(group, name, version, filename):
    cache = pathlib.Path(os.environ.get("GRADLE_USER_HOME", str(pathlib.Path.home() / ".gradle")))
    directory = cache / "caches/modules-2/files-2.1" / group / name / version
    return sorted(directory.glob("*/" + filename))


def report(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def command(*args):
    return subprocess.run([str(a) for a in args], check=True, text=True, capture_output=True, timeout=90).stdout


def symbols(tool, file, defined):
    kind = "--defined-only" if defined else "--undefined-only"
    result = command(tool / "llvm-nm", "--dynamic", kind, "--format=posix", file)
    return {line.split()[0].replace("@@", "@") for line in result.splitlines() if len(line.split()) >= 2}


def dynamic(tool, file):
    data = command(tool / "llvm-readelf", "-d", file)
    return {"soname": re.findall(r"\(SONAME\).*\[(.*?)\]", data),
            "needed": sorted(re.findall(r"\(NEEDED\).*\[(.*?)\]", data))}


def check_abi(tool, stage, old, evidence):
    exports = {name: symbols(tool, path, True) for name, path in old.items()}
    imports = {name: symbols(tool, path, False) for name, path in old.items()}
    results = []
    for name in sorted(TARGETS):
        previous, candidate = old[name], stage / name
        before, after = dynamic(tool, previous), dynamic(tool, candidate)
        header = command(tool / "llvm-readelf", "-h", candidate)
        new_exports = symbols(tool, candidate, True)
        needed = set().union(*(v for key, v in imports.items() if key != name)) & exports[name]
        if name == "libtorrserver.so":
            public = {s for s in exports[name] if re.fullmatch(r"[A-Z][A-Za-z0-9_]*", s.split("@")[0])}
        elif name == "libmpv.so":
            public = {s for s in exports[name] if s.split("@")[0].startswith("mpv_")}
            if not public:
                raise ValueError("No original MPV public API exports")
        else:
            public = {s for s in exports[name] if s.split("@")[0].startswith(("av", "swr_", "sws_", "pp_", "xml"))}
        missing = sorted((needed | public) - new_exports)
        new_needed = sorted(set(after["needed"]) - set(before["needed"]))
        row = {"name": name, "before": before, "after": after, "linked_imports_checked": len(needed),
               "public_exports_checked": len(public), "missing_exports": missing,
               "new_needed": new_needed, "arm64": "AArch64" in header,
               "old_sha256": file_hash(previous), "candidate_sha256": file_hash(candidate)}
        row["passed"] = row["arm64"] and before["soname"] == after["soname"] and not missing and not new_needed
        results.append(row)
    report(evidence / "NATIVE-ABI-COMPATIBILITY.json", {"scope": "Static ELF/API guard only; runtime playback requires device testing", "libraries": results})
    if not all(row["passed"] for row in results):
        raise SystemExit("Native ABI comparison failed; inspect report before substitution.")


def collect_inputs(mirror, work, evidence):
    work.mkdir(parents=True, exist_ok=True)
    evidence.mkdir(parents=True, exist_ok=True)
    originals = {}
    original_files = {}
    metadata = []
    for coordinate, url, remote, expected, size, replacements in PACKAGES:
        group, name, version = coordinate.split(":")
        relative = pathlib.Path(*group.split("."), name, version)
        destination = mirror / relative
        destination.mkdir(parents=True, exist_ok=True)
        source = work / (name + "-original.aar")
        aar_name = f"{name}-{version}.aar"
        fallback = remote + "/" + relative.as_posix() + "/" + aar_name
        ensure_verified_file(source, expected, size, [url, fallback], exact_size=size,
                             candidates=gradle_candidates(group, name, version, aar_name))
        if source.stat().st_size != size or file_hash(source) != expected:
            raise ValueError("Original AAR differs from reviewed binary: " + coordinate)
        pom_name = f"{name}-{version}.pom"
        pom = destination / pom_name
        ensure_verified_file(pom, POM_HASHES[coordinate], 1024 * 1024,
                             [remote + "/" + relative.as_posix() + "/" + pom_name],
                             candidates=gradle_candidates(group, name, version, pom_name))
        root = ET.parse(pom).getroot()
        actual = [root.findtext("{*}" + tag) for tag in ("groupId", "artifactId", "version")]
        if actual != [group, name, version]:
            raise ValueError("POM identity mismatch: " + coordinate)
        originals[coordinate] = source
        with zipfile.ZipFile(source) as archive:
            if len(archive.namelist()) != len(set(archive.namelist())):
                raise ValueError("Duplicate entries in original AAR: " + coordinate)
            if not {ENTRY + lib for lib in replacements} <= set(archive.namelist()):
                raise ValueError("Wrong AAR ownership or missing replacement targets: " + coordinate)
            for info in archive.infolist():
                if info.filename.startswith(ENTRY) and info.filename.endswith(".so"):
                    lib = pathlib.PurePosixPath(info.filename).name
                    if lib in original_files:
                        raise ValueError("Ambiguous original ARM64 library: " + lib)
                    path = work / "original" / lib
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(archive.read(info))
                    original_files[lib] = path
        metadata.append({"component": coordinate, "original_sha256": expected, "pom_sha256": file_hash(pom)})
    if not TARGETS <= original_files.keys():
        raise ValueError("Missing original native libraries")
    report(evidence / "ORIGINAL-AAR-INPUTS.json", {"packages": metadata, "arm64_libraries": sorted(original_files), "replacement_ownership": {coord: list(libs) for coord, _, _, _, _, libs in PACKAGES}})
    return originals, original_files, metadata


def prepare(stage, mirror, work, evidence, tool):
    originals, original_files, metadata = collect_inputs(mirror, work, evidence)
    check_abi(tool, stage, original_files, evidence)
    for index, (coordinate, _, _, _, _, replacements) in enumerate(PACKAGES):
        group, name, version = coordinate.split(":")
        dest = mirror / pathlib.Path(*group.split("."), name, version, f"{name}-{version}.aar")
        target_entries = {ENTRY + lib for lib in replacements}
        found = set()
        with zipfile.ZipFile(originals[coordinate]) as source, zipfile.ZipFile(dest, "w") as result:
            if len(source.namelist()) != len(set(source.namelist())):
                raise ValueError("Duplicate source AAR entries")
            for item in source.infolist():
                content = source.read(item)
                if item.filename in target_entries:
                    content = (stage / pathlib.PurePosixPath(item.filename).name).read_bytes()
                    found.add(item.filename)
                result.writestr(item, content)
        if found != target_entries:
            raise ValueError("Missing expected AAR entry")
        with zipfile.ZipFile(originals[coordinate]) as old, zipfile.ZipFile(dest) as new:
            if old.namelist() != new.namelist() or any(old.read(n) != new.read(n) for n in old.namelist() if n not in target_entries):
                raise ValueError("Unexpected wrapper or non-target byte change")
        metadata[index].update(candidate_sha256=file_hash(dest), replaced_entries=sorted(found))
    report(evidence / "LOCAL-AAR-MIRROR.json", metadata)


def validate_go_minimum(modules):
    for package, minimum in GO_MINIMUM.items():
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", modules.get(package, ""))
        if not match or tuple(map(int, match.groups())) < minimum:
            raise ValueError("Patched version not selected: " + package)


def read_go_module_graph(path):
    """go list -m -json all emits consecutive JSON objects, not one JSON array."""
    data = path.read_text(encoding="utf-8")
    decoder = json.JSONDecoder()
    index = 0
    graph = {}
    while index < len(data):
        while index < len(data) and data[index].isspace():
            index += 1
        if index == len(data):
            break
        row, index = decoder.raw_decode(data, index)
        if not isinstance(row, dict) or not row.get("Path") or row.get("Error"):
            raise ValueError("Incomplete Go module graph")
        name = row["Path"]
        if name in graph:
            raise ValueError("Duplicate Go module path: " + name)
        graph[name] = row
    if not graph:
        raise ValueError("Empty Go module graph")
    return graph


def verify_go_graph(evidence):
    """Check the actual jointly selected target modules before building native code."""
    graph_path = evidence / "TORRSERVER-GO-MODULES.json"
    graph = read_go_module_graph(graph_path)
    toolchain = (evidence / "TORRSERVER-GO-VERSION.txt").read_text(encoding="utf-8").strip()
    version = re.fullmatch(r"go version go(" + re.escape(GO_TOOLCHAIN) + r") \S+", toolchain)
    if not version:
        raise ValueError("Unexpected Go toolchain")
    selected = {}
    for package in GO_MINIMUM:
        module = graph.get(package, {})
        if module.get("Replace"):
            raise ValueError("Unexpected replacement of patched module: " + package)
        selected[package] = module.get("Version", "")
    result = {
        "scope": "Six targeted components in the resolved Go source graph; the complete embedded Go graph must be rescanned after the native build.",
        "graph_sha256": file_hash(graph_path),
        "resolved_module_count": len(graph),
        "selected_versions": selected,
        "toolchain": version.group(1),
        "status": "incomplete",
    }
    try:
        validate_go_minimum(selected)
        coords = [f"{name}:{value}" for name, value in sorted(selected.items())]
        coords.append("stdlib:" + version.group(1))
        findings = audit(coords, ecosystem="Go")
        result["components"] = findings
        matches = {name: ids for name, ids in findings.items() if ids}
        result["matches"] = matches
        result["status"] = "advisories_found" if matches else "target_versions_verified"
        if matches:
            raise SystemExit("Selected Go remediation versions still have reported advisories.")
        print("Go dependency graph: six selected target versions verified; no OSV matches.")
    finally:
        report(evidence / "GO-RESOLUTION-PREFLIGHT.json", result)


def verify(apk, stage, evidence, manifest):
    mirrors = json.loads((evidence / "LOCAL-AAR-MIRROR.json").read_text())
    with manifest.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    expected = {r["component"]: r["candidate_sha256"] for r in mirrors}
    actual = {r["component"]: r["sha256"] for r in rows if r["component"] in expected}
    if actual != expected:
        raise ValueError("Gradle resolved original or unexpected native AAR")
    rest = ["\t".join(row[k] for k in ("component", "artifact", "bytes", "sha256")) for row in rows if row["component"] not in expected]
    if len(rest) != 234 or digest(("\n".join(sorted(rest)) + "\n").encode()) != UNRELATED_EXTERNAL:
        raise ValueError("Unrelated resolved dependencies changed; review POM metadata differences")
    found = {}
    unchanged = []
    with zipfile.ZipFile(apk) as archive:
        for item in archive.infolist():
            if not item.filename.startswith("lib/") or not item.filename.endswith(".so"):
                continue
            parts = item.filename.split("/")
            if len(parts) != 3 or parts[1] != "arm64-v8a" or parts[2] in found:
                raise ValueError("Unexpected APK ABI or duplicate library")
            name = parts[2]
            data = archive.read(item)
            found[name] = digest(data)
            if name in TARGETS:
                if found[name] != file_hash(stage / name):
                    raise ValueError("APK did not package the source-built library: " + name)
            else:
                unchanged.append(f"{item.filename}\t{item.file_size}\t{found[name]}")
        if len(found) != 23 or not TARGETS <= found.keys():
            raise ValueError("APK native library inventory differs")
        original_mpv = "lib/arm64-v8a/libmpv.so\t5535872\tf65ee5f5dbe1213d1cbf0e1c2d8778bd2e1aecb6172de2c8b89bbe5f18bb3291"
        if len(unchanged) != 12 or digest(("\n".join(sorted(unchanged + [original_mpv])) + "\n").encode()) != UNRELATED_NATIVE:
            raise ValueError("Unrelated native bytes changed or old MPV APK baseline differs; review, do not waive")
    report(evidence / "INTEGRATED-APK-NATIVE-HASHES.json", {
        "apk_sha256": file_hash(apk), "replaced_libraries": sorted(TARGETS),
        "unchanged_libraries": sorted(set(found) - TARGETS), "libraries": found})
    verify_embedded_go(evidence, stage / "libtorrserver.so", "INTEGRATED-GO-OSV.json")
    print("ARM64 APK contains verified replacement libraries; unrelated dependencies and libraries unchanged.")


def verify_embedded_go(evidence, library, report_name="BUILT-GO-OSV.json"):
    raw = (evidence / "TORRSERVER-EMBEDDED-GO.txt").read_text().splitlines()
    local_info = None
    if (evidence / "ANET-SOURCE-PROVENANCE.json").exists():
        raw, local_info = normalize_embedded(raw, evidence)
    parsed = parse_go(raw)
    if local_info:
        anet = [d for d in parsed["dependencies"] if d["path"] == local_info["module"]]
        if len(anet) != 1:
            raise ValueError("Unmapped local anet metadata")
        anet[0]["upstream_checksum"] = anet[0].pop("checksum")
        anet[0]["local_source_sha256"] = local_info["patched_tree_sha256"]
        parsed["local_source_replacement"] = local_info
    if parsed["toolchain"] != GO_TOOLCHAIN:
        raise ValueError("Unexpected embedded Go toolchain")
    required = {"GOOS": "android", "GOARCH": "arm64", "GOARM64": "v8.0",
                "CGO_ENABLED": "1", "-buildmode": "c-shared", "-tags": "nosqlite,nomsgpack", "-trimpath": "true"}
    if any(parsed["build"].get(k) != v for k, v in required.items()):
        raise ValueError("Native build configuration differs from required Android bridge flags")
    modules = {d["path"]: d["version"] for d in parsed["dependencies"]}
    validate_go_minimum(modules)
    coords = sorted({f"{p}:{v}" for p, v in modules.items()} | {"stdlib:" + parsed["toolchain"]})
    findings = audit(coords, ecosystem="Go")
    matches = {k: v for k, v in findings.items() if v}
    report(evidence / report_name, {"scope": "Embedded module/version matches, not call-level or full native security clearance",
        "library_sha256": file_hash(library), "build": parsed, "components": findings, "matches": matches})
    if matches:
        raise SystemExit("Source-built Go library still has reported advisories.")
    print("Embedded Go component scan passed:", len(coords), "components")


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "inputs":
        collect_inputs(*map(pathlib.Path, args))
    elif mode == "verify-embedded-go":
        verify_embedded_go(*map(pathlib.Path, args))
    elif mode == "prepare":
        prepare(*map(pathlib.Path, args))
    elif mode == "verify":
        verify(*map(pathlib.Path, args))
    elif mode == "verify-go-graph":
        verify_go_graph(*map(pathlib.Path, args))
    else:
        raise SystemExit("Unknown integration command")
