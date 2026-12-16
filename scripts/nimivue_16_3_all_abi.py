"""Compare the isolated candidate with the authenticated signed baseline."""
import csv
import hashlib
import json
import os
import pathlib
import re
import subprocess
import tempfile
import zipfile

from nimivue_16_1_audit import ABIS, elf, go_components
from nimivue_osv_audit import audit

root = pathlib.Path(os.environ["RUNNER_TEMP"])
out = pathlib.Path("evidence")
tool = pathlib.Path(os.environ["ANDROID_HOME"]) / "ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin"
public = {"freeStr", "tsAddTrackers", "tsInitLogCallback", "tsStart", "tsStop", "tsWait"}
architectures = dict(zip(ABIS, ["arm64", "arm", "386", "amd64"]))
def sha(data):
    return hashlib.sha256(data).hexdigest()
def symbols(path, mode):
    output = subprocess.check_output([str(tool / "llvm-nm"), "--dynamic", mode, "--format=posix", str(path)], text=True)
    return {line.split()[0].split("@")[0] for line in output.splitlines() if line.strip()}
def dynamic(path):
    output = subprocess.check_output([str(tool / "llvm-readelf"), "-d", str(path)], text=True)
    return {tag: sorted(re.findall(r"\(" + tag + r"\).*?\[([^\]]+)\]", output)) for tag in ("NEEDED", "SONAME")}
def save(name, data):
    (out / name).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")

with (root / "baseline/NATIVE-LIBRARIES.tsv").open() as f:
    inventory = {(r["apk"], r["native_entry"]): r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
report = {}
coords = set()
for abi, arch in architectures.items():
    candidate = root / "stage" / abi / "libtorrserver.so"
    info = (out / (abi + "-embedded-go.txt")).read_text()
    for field in ["GOOS=android", "GOARCH=" + arch, "CGO_ENABLED=1", "-buildmode=c-shared", "-tags=nosqlite,nomsgpack", "-trimpath=true"]:
        assert "\tbuild\t" + field in info, (abi, field)
    assert "go1.26.12" in info.splitlines()[0]
    # The sole local replacement is the previously reviewed patched anet.
    lines = info.splitlines()
    normalized = []
    for line in lines:
        fields = line.strip().split("\t")
        if fields[0] == "=>" and len(fields) >= 2 and fields[1] == "./nimivue-anet":
            assert re.match(r"\s*dep\tgithub.com/wlynxg/anet\tv0.0.5(?:\t|$)", normalized[-1])
            normalized.append("\t=>\tgithub.com/wlynxg/anet\tv0.0.5")
        else:
            normalized.append(line)
    components, modules = go_components("\n".join(normalized))
    coords.update(components)
    apk = root / "baseline" / ("nimivue-" + abi + "-beta.apk")
    entry = "lib/" + abi + "/libtorrserver.so"
    with zipfile.ZipFile(apk) as z, tempfile.TemporaryDirectory() as tmp:
        old = pathlib.Path(tmp) / "original.so"
        original = z.read(entry)
        assert sha(original) == inventory[(apk.name, entry)]
        old.write_bytes(original)
        old_exports = symbols(old, "--defined-only")
        new_exports = symbols(candidate, "--defined-only")
        linked = set()
        library = set()
        for name in z.namelist():
            if name.startswith("lib/" + abi + "/") and name.endswith(".so") and name != entry:
                data = z.read(name)
                assert sha(data) == inventory[(apk.name, name)]
                consumer = pathlib.Path(tmp) / "consumer.so"
                consumer.write_bytes(data)
                used = symbols(consumer, "--undefined-only") & old_exports
                linked.update(used)
                if name.endswith("/liblibrary.so"):
                    library = used
        before, after = dynamic(old), dynamic(candidate)
    loads = elf(candidate.read_bytes(), abi)
    missing = (public | linked) - new_exports
    new_needed = set(after["NEEDED"]) - set(before["NEEDED"])
    passed = (public <= old_exports and public <= library and not missing and
              before["SONAME"] == after["SONAME"] and not new_needed and
              all(s["alignment_16k_passed"] and not s["writable_executable"] for s in loads))
    report[abi] = {"passed": passed, "original_sha256": sha(original), "candidate_sha256": sha(candidate.read_bytes()),
                   "consumer_bridge_exports": sorted(library & public), "linked_exports": sorted(linked),
                   "missing_exports": sorted(missing), "new_needed": sorted(new_needed),
                   "original_dynamic": before, "candidate_dynamic": after, "load_segments": loads,
                   "components": components, "effective_modules": modules}
    save("ALL-ABI-COMPATIBILITY.json", report)
findings = audit(sorted(coords), ecosystem="Go")
matches = {k: v for k, v in findings.items() if v}
save("ALL-ABI-GO-OSV.json", {"component_count": len(coords), "matches": matches, "scope": "embedded Go module coordinates only"})
assert all(r["passed"] for r in report.values()), "Native compatibility gate failed"
assert not matches, "Advisory matches require review"
print("PASS: four native ABI compatibility checks and embedded Go module scan")
