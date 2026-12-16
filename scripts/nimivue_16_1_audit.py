#!/usr/bin/env python3
"""Report-only audit of exact signed APKs. Never execute or replace APK code."""
import argparse
import csv
import datetime
import hashlib
import json
import pathlib
import re
import struct
import subprocess
import tempfile
import unittest
import zipfile

from nimivue_osv_audit import audit, request_batch

ABIS = {"arm64-v8a": (2, 183), "armeabi-v7a": (1, 40), "x86": (1, 3), "x86_64": (2, 62)}
CERT = "9920ebb17fcad8b086b7f1d482c67d8878de7db69aacc4adfa37f2b76b45b33c"
PKG = "com.dhiyugata.nimivue.beta"
BASE = "789129a78705f34d1e351c684b3ff6c460470d30"
PAGE = 16384


def write(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def elf(data, abi):
    cls, machine = ABIS[abi]
    if data[:7] != b"\x7fELF" + bytes((cls, 1, 1)):
        raise ValueError("Unexpected ELF class or byte order")
    hdr = struct.Struct("<HHIQQQIHHHHHH" if cls == 2 else "<HHIIIIIHHHHHH")
    ph = struct.Struct("<IIQQQQQQ" if cls == 2 else "<IIIIIIII")
    typ, actual, ver, _, off, _, _, ehsize, entsize, count, _, _, _ = hdr.unpack_from(data, 16)
    if (typ != 3 or actual != machine or ver != 1 or ehsize != hdr.size + 16 or
            entsize != ph.size or count in (0, 65535) or off < ehsize or off + count * entsize > len(data)):
        raise ValueError("Invalid ELF header or program-header table")
    loads = []
    for i in range(count):
        row = ph.unpack_from(data, off + i * entsize)
        if cls == 2:
            kind, flags, pos, va, _, size, mem, align = row
        else:
            kind, pos, va, _, size, mem, flags, align = row
        if kind == 1:
            valid = (align >= PAGE and align & (align - 1) == 0 and
                     pos % align == va % align and size <= mem and pos + size <= len(data))
            loads.append({"offset": pos, "vaddr": va, "size": size, "flags": flags, "align": align,
                          "alignment_16k_passed": valid, "writable_executable": bool(flags & 1 and flags & 2)})
    if not loads:
        raise ValueError("No PT_LOAD segments")
    return loads


def go_components(info):
    lines = info.splitlines()
    m = re.search(r"\bgo(\d+\.\d+\.\d+)\b", lines[0]) if lines else None
    if not m:
        raise ValueError("Missing Go toolchain version")
    coords = {"stdlib:" + m.group(1)}
    declared = {}
    last = None
    for line in lines[1:]:
        fields = line.strip().split("\t")
        if fields[0] == "dep":
            if len(fields) < 3 or not fields[2].startswith("v"):
                raise ValueError("Invalid Go dependency")
            last = fields[1]
            if last in declared:
                raise ValueError("Duplicate Go dependency")
            declared[last] = fields[1] + ":" + fields[2]
        elif fields[0] == "=>":
            if last is None or len(fields) < 3 or not fields[2].startswith("v"):
                raise ValueError("Unresolved Go replacement")
            declared[last] = fields[1] + ":" + fields[2]
            last = None
        elif fields[0] not in ("",):
            last = None
    if not declared:
        raise ValueError("Go linked module metadata absent")
    coords.update(declared.values())
    return sorted(coords), declared


def inventory(folder, out, apksigner, aapt):
    result = {"baseline": BASE, "certificate_expected": CERT, "apks": [], "libraries": [],
              "go_binaries": [], "scope": "Actual signed Nimivue 1.0.1 build 2002, static inventory and ELF checks; not a runtime or license clearance"}
    expected = {"nimivue-" + abi + "-beta.apk" for abi in (*ABIS, "universal")}
    if {p.name for p in folder.glob("*.apk")} != expected:
        raise ValueError("Missing or unexpected APK variant")
    native_expected = {}
    with (folder / "NATIVE-LIBRARIES.tsv").open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            k = row["apk"], row["native_entry"]
            if k in native_expected:
                raise ValueError("Duplicate inventory record")
            native_expected[k] = (int(row["uncompressed_bytes"]), row["sha256"])
    observed = {}
    for apk in sorted(folder.glob("*.apk")):
        signed = subprocess.check_output([apksigner, "verify", "--print-certs", str(apk)], text=True, timeout=120)
        signers = re.findall(r"(?m)^Signer #\d+ certificate SHA-256 digest: ([0-9a-f]+)$", signed)
        if signers != [CERT]:
            raise ValueError("Unexpected APK signer")
        badging = subprocess.check_output([aapt, "dump", "badging", str(apk)], text=True, timeout=60)
        if (f"package: name='{PKG}' versionCode='2002'" not in badging or
                "versionName='1.0.1'" not in badging or
                not re.search(r"(?m)^application-label:'Nimivue'$", badging) or
                re.search(r"(?m)^application-debuggable", badging)):
            raise ValueError("Unexpected APK identity")
        (out / (apk.stem + "-manifest.txt")).write_text(badging)
        result["apks"].append({"name": apk.name, "sha256": digest(apk), "signers": signers})
        with zipfile.ZipFile(apk) as z:
            entries = [x for x in z.infolist() if x.filename.startswith("lib/") and x.filename.endswith(".so")]
            actual_abis = {x.filename.split("/")[1] for x in entries}
            wanted = set(ABIS) if "universal" in apk.name else {apk.name.removeprefix("nimivue-").removesuffix("-beta.apk")}
            if actual_abis != wanted or len({x.filename for x in entries}) != len(entries):
                raise ValueError("Unexpected native entries or ABI set")
            for entry in entries:
                name = entry.filename
                abi = name.split("/")[1]
                b = z.read(entry)
                sha = hashlib.sha256(b).hexdigest()
                key = apk.name, name
                observed[key] = len(b), sha
                loads = elf(b, abi)
                row = {"apk": apk.name, "entry": name, "abi": abi, "sha256": sha, "size": len(b),
                       "segments": loads, "alignment_16k_passed": all(x["alignment_16k_passed"] for x in loads)}
                if name.endswith(("libavutil.so", "libavcodec.so", "libffmpegkit.so", "libmpv.so", "libxml2.so")):
                    clues = [x[:4096].decode("ascii") for x in re.findall(rb"[ -~]{12,}", b)
                             if any(p in x for p in (b"license: GPL version", b"license: LGPL version",
                                                     b"--enable-gpl", b"--enable-version3", b"--enable-nonfree",
                                                     b"FFmpeg version n", b"libxml2 version"))]
                    row["embedded_clues"] = sorted(set(clues))[:30]
                result["libraries"].append(row)
                if name.endswith("/libtorrserver.so") and "universal" not in apk.name:
                    with tempfile.TemporaryDirectory() as tmp:
                        path = pathlib.Path(tmp) / "libtorrserver.so"
                        path.write_bytes(b)
                        info = subprocess.check_output(["go", "version", "-m", str(path)], text=True, timeout=60)
                    info = info.replace(str(path), "libtorrserver.so")
                    coords, declarations = go_components(info)
                    result["go_binaries"].append({"abi": abi, "sha256": sha, "components": coords,
                                                   "effective_modules": declarations, "build_info": info})
    if observed != native_expected:
        raise ValueError("Native inventory does not match recorded build")
    for (apk, name), content in observed.items():
        if "universal" not in apk and observed.get(("nimivue-universal-beta.apk", name)) != content:
            raise ValueError("Universal and individual ABI payload differ")
    if {x["abi"] for x in result["go_binaries"]} != set(ABIS):
        raise ValueError("Missing TorrServer build metadata")
    write(out / "ACTUAL-APK-NATIVE-AUDIT.json", result)
    print("Verified APKs:", len(result["apks"]), "native records:", len(result["libraries"]))
    return result


def ownership(actual, manifest):
    with manifest.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if not rows:
        raise ValueError("No native dependency payload records")
    byname = {}
    for r in rows:
        name = r["native_entry"].split("/", 1)[1]
        byname.setdefault(name, []).append(r)
    mappings = []
    for row in actual["libraries"]:
        candidates = byname.get(row["entry"].removeprefix("lib/"), [])
        exact = [r for r in candidates if r["sha256"] == row["sha256"] and int(r["bytes"]) == row["size"]]
        mappings.append({"entry": row["entry"], "apk": row["apk"], "sha256": row["sha256"],
                         "status": "exact_hash" if exact else ("name_only_review" if candidates else "unmapped"),
                         "matches": exact, "name_candidates": candidates})
    return mappings


def scan_selected(folder, out, actual):
    output = {"status": "incomplete", "scope": "OSV package/version discovery, not reachability or full coverage",
              "queried_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    try:
        for variant in ("preview", "release"):
            d = folder / variant
            coords = sorted(set((d / "SELECTED-MODULES.txt").read_text().splitlines()))
            if not coords or any(not re.fullmatch(r"[^:\s]+:[^:\s]+:[^:\s]+", c) for c in coords):
                raise ValueError("Invalid resolved Maven component list")
            output[variant] = {"selected_count": len(coords), "matches": audit(coords)}
        coords = sorted({c for row in actual["go_binaries"] for c in row["components"]})
        output["go"] = {"selected_count": len(coords), "matches": audit(coords, ecosystem="Go")}
        output["status"] = "completed_review_required"
    finally:
        write(out / "RESOLVED-ADVISORIES.json", output)
    mappings = ownership(actual, folder / "preview/AAR-NATIVE-LIBRARIES.tsv")
    write(out / "NATIVE-OWNERSHIP.json", mappings)
    print("Maven and embedded Go advisory lookup completed; production review required.")


def review_historical(folder, out):
    # Prior source findings apply ONLY to the isolated candidate, not shipped APK.
    source = json.loads((folder / "SOURCE-SECURITY-REVIEW.json").read_text())
    comparison = json.loads((folder / "IMAGE-TRIAL-COMPARISON.json").read_text())
    if (folder / "BUILD-COMMIT.txt").read_text().strip() != "bfbd868e66f47916760497e870476ff374f8baf1":
        raise ValueError("Unexpected historical candidate source")
    # Fresh scan of the exact pinned candidate commits; retain historical findings.
    names = {r["name"]: r["commit"] for r in source["sources"]}
    pending = [(name, {"commit": sha}) for name, sha in names.items()]
    findings = {name: set() for name in names}
    seen = {name: set() for name in names}
    report = {"scope": "Isolated historical image candidate only; not integrated", "status": "incomplete",
              "historical_source_review": source, "historical_abi_comparison": comparison}
    try:
        while pending:
            batch, pending = pending[:50], pending[50:]
            data = request_batch([query for _, query in batch]).get("results")
            if not isinstance(data, list) or len(data) != len(batch):
                raise ValueError("Incomplete candidate advisory lookup")
            for (name, query), row in zip(batch, data):
                if not isinstance(row, dict) or set(row) - {"vulns", "next_page_token"}:
                    raise ValueError("Unexpected candidate advisory response")
                for item in row.get("vulns", []):
                    if not isinstance(item.get("id"), str) or not item["id"]:
                        raise ValueError("Missing candidate advisory ID")
                    findings[name].add(item["id"])
                token = row.get("next_page_token")
                if token:
                    if token in seen[name] or len(seen[name]) >= 50:
                        raise ValueError("Invalid candidate advisory pagination")
                    seen[name].add(token)
                    pending.append((name, dict(query, page_token=token)))
        report["fresh_matches"] = {k: sorted(v) for k, v in findings.items()}
        report["status"] = "completed_review_required"
    finally:
        write(out / "ISOLATED-IMAGE-REMEDIATION-REVIEW.json", report)


class Tests(unittest.TestCase):
    def test_go_replacement(self):
        info = "library: go1.26.4\n\tdep\told/pkg\tv1.2.3\n\t=>\tnew/pkg\tv2.0.0\th1:hash\n\tdep\tother/pkg\tv1.0.0\th1:hash\n"
        coords, declared = go_components(info)
        self.assertEqual(coords, ["new/pkg:v2.0.0", "other/pkg:v1.0.0", "stdlib:1.26.4"])
        self.assertEqual(declared["old/pkg"], "new/pkg:v2.0.0")

    def test_local_go_replacement_fails(self):
        with self.assertRaises(ValueError):
            go_components("library: go1.26.4\n\tdep\told/pkg\tv1.2.3\n\t=>\t../local\n")

    def test_elf_64_alignment(self):
        ident = b"\x7fELF\x02\x01\x01" + b"\0" * 9
        hdr = struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0)
        for align in (4096, 16384):
            ph = struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, 120, 120, align)
            self.assertEqual(elf(ident + hdr + ph, "arm64-v8a")[0]["alignment_16k_passed"], align == 16384)

    def test_elf_32_alignment(self):
        ident = b"\x7fELF\x01\x01\x01" + b"\0" * 9
        hdr = struct.pack("<HHIIIIIHHHHHH", 3, 40, 1, 0, 52, 0, 0, 52, 32, 1, 0, 0, 0)
        ph = struct.pack("<IIIIIIII", 1, 0, 0, 0, 84, 84, 5, 16384)
        self.assertTrue(elf(ident + hdr + ph, "armeabi-v7a")[0]["alignment_16k_passed"])

    def test_invalid_elf_rejected(self):
        with self.assertRaises(ValueError):
            elf(b"not ELF", "arm64-v8a")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("inventory")
    for name in ("folder", "out"):
        a.add_argument(name, type=pathlib.Path)
    a.add_argument("apksigner")
    a.add_argument("aapt")
    a = sub.add_parser("scan")
    a.add_argument("folder", type=pathlib.Path)
    a.add_argument("out", type=pathlib.Path)
    a = sub.add_parser("historical")
    a.add_argument("folder", type=pathlib.Path)
    a.add_argument("out", type=pathlib.Path)
    sub.add_parser("self-test")
    args = p.parse_args()
    if args.command == "self-test":
        unittest.main(argv=[__file__])
    elif args.command == "inventory":
        args.out.mkdir(parents=True, exist_ok=True)
        inventory(args.folder, args.out, args.apksigner, args.aapt)
    elif args.command == "scan":
        actual = json.loads((args.out / "ACTUAL-APK-NATIVE-AUDIT.json").read_text())
        scan_selected(args.folder, args.out, actual)
    elif args.command == "historical":
        review_historical(args.folder, args.out)


if __name__ == "__main__":
    main()
