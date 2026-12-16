"""Replace only authenticated TorrServer payloads before signing, and audit the result."""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import tempfile
import zipfile

from nimivue_16_1_audit import ABIS, elf

def sha(data):
    return hashlib.sha256(data).hexdigest()

def members(z):
    names = z.namelist()
    if len(names) != len(set(names)):
        raise ValueError("Duplicate APK entry")
    return set(names)

def is_signature(name):
    return bool(re.fullmatch(r"META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))", name, re.I))

def check_report(native):
    report = json.loads((native / "ALL-ABI-COMPATIBILITY.json").read_text())
    scan = json.loads((native / "ALL-ABI-GO-OSV.json").read_text())
    assert set(report) == set(ABIS) and all(r["passed"] for r in report.values())
    assert scan["component_count"] == 57 and not scan["matches"]
    for abi, info in report.items():
        candidate = (native / abi / "libtorrserver.so").read_bytes()
        assert sha(candidate) == info["candidate_sha256"]
        assert all(s["alignment_16k_passed"] and not s["writable_executable"] for s in elf(candidate, abi))
    return report

def file_hashes(path):
    with zipfile.ZipFile(path) as z:
        return {n: sha(z.read(n)) for n in members(z) if not is_signature(n)}

def integrate(native, apkdir, evidence, zipalign):
    report = check_report(native)
    expected = {}
    for variant in ("universal", *ABIS):
        apk = apkdir / f"app-{variant}-preview.apk"
        original = file_hashes(apk)
        wanted = set(ABIS) if variant == "universal" else {variant}
        replacements = {f"lib/{abi}/libtorrserver.so": abi for abi in wanted}
        assert {n for n in original if n.endswith("/libtorrserver.so")} == set(replacements)
        for name, abi in replacements.items():
            assert original[name] == report[abi]["original_sha256"], (apk, name)
        with tempfile.TemporaryDirectory(dir=apkdir) as tmp:
            raw = pathlib.Path(tmp) / "raw.apk"
            aligned = pathlib.Path(tmp) / "aligned.apk"
            with zipfile.ZipFile(apk) as source, zipfile.ZipFile(raw, "w", allowZip64=False) as dest:
                assert len(source.infolist()) == len(source.namelist())
                for entry in source.infolist():
                    if is_signature(entry.filename):
                        continue
                    abi = replacements.get(entry.filename)
                    data = (native / abi / "libtorrserver.so").read_bytes() if abi else source.read(entry)
                    dest.writestr(entry, data)
            subprocess.run([str(zipalign), "-P", "16", "-f", "4", str(raw), str(aligned)], check=True)
            subprocess.run([str(zipalign), "-c", "-P", "16", "4", str(aligned)], check=True)
            target = dict(original)
            for name, abi in replacements.items():
                target[name] = report[abi]["candidate_sha256"]
            assert file_hashes(aligned) == target, "Unexpected APK entry changes"
            aligned.replace(apk)
        expected[variant] = target
    (evidence / "INTEGRATED-APK-ENTRIES.json").write_text(json.dumps(expected, sort_keys=True, indent=2) + "\n")
    print("PASS: all five APKs contain the reviewed replacements; every other unsigned payload entry preserved")

def signed(native, apkdir, evidence, zipalign):
    report = check_report(native)
    expected = json.loads((evidence / "INTEGRATED-APK-ENTRIES.json").read_text())
    inventory = []
    for variant, entries in expected.items():
        apk = apkdir / f"nimivue-{variant}-beta.apk"
        assert file_hashes(apk) == entries, (variant, "signed contents differ")
        subprocess.run([str(zipalign), "-c", "-P", "16", "4", str(apk)], check=True)
        with zipfile.ZipFile(apk) as z:
            for name in sorted(members(z)):
                if not re.fullmatch(r"lib/[^/]+/[^/]+\.so", name):
                    continue
                abi = name.split("/")[1]
                data = z.read(name)
                loads = elf(data, abi)
                inventory.append({"apk": apk.name, "entry": name, "sha256": sha(data),
                                  "alignment_16k_passed": all(s["alignment_16k_passed"] for s in loads),
                                  "writable_executable": any(s["writable_executable"] for s in loads)})
                if name.endswith("/libtorrserver.so"):
                    assert sha(data) == report[abi]["candidate_sha256"]
    unresolved = [x for x in inventory if not x["alignment_16k_passed"] or x["writable_executable"]]
    (evidence / "PACKAGED-NATIVE-REVIEW.json").write_text(json.dumps({
        "entries": inventory, "remaining_elf_findings": unresolved,
        "scope": "Static packaging review; other native versions, security and license clearance remain separate.",
        "production_release_approved": False,
    }, indent=2) + "\n")
    print("PASS: signed APK contents exact; remaining native ELF findings recorded:", len(unresolved))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["integrate", "signed"])
    for arg in ("native", "apkdir", "evidence", "zipalign"):
        parser.add_argument(arg, type=pathlib.Path)
    a = parser.parse_args()
    (integrate if a.mode == "integrate" else signed)(a.native, a.apkdir, a.evidence, a.zipalign)
