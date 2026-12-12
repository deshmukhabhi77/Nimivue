#!/usr/bin/env python3
"""Prepare one audited local anet candidate; never disable Go linker checks."""
import difflib
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import stat
import unittest
import zipfile

PACKAGE = "github.com/wlynxg/anet"
VERSION = "v0.0.5"
LOCAL = "./nimivue-anet"
SUM = "h1:J3VJGi1gvo0JwZ/P1/Yc/8p63SoW98B5dHkYDmpgvvU="
MOD_SUM = "h1:eay5PRQr7fIVAMbTbchTnO9gG65Hg/uYGdc7mguHxoA="
REVISION = "839bc3a920f1b87dd3ce1386e425aa5ef2e69d24"
ANDROID_BLOB = "6b080c5d9f5af82fcf4768d104fcfb5235d1bcf7"
MANIFEST = "ANET-SOURCE-PROVENANCE.json"
ARCHIVE = "ANET-PATCHED-SOURCE.zip"
CACHE_CALLS = "\tif len(ift) != 0 {\n\t\tzoneCache.update(ift, true)\n\t\tzoneCacheX.update(ift, true)\n\t}\n"
CACHE_START = "// An ipv6ZoneCache represents a cache holding partial network"
CACHE_END = "// If the ifindex is zero, interfaceTable returns mappings of all"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def patch_android(source):
    if source.count(CACHE_CALLS) != 2:
        raise ValueError("Expected exactly two private cache update blocks")
    if source.count(CACHE_START) != 1 or source.count(CACHE_END) != 1:
        raise ValueError("Unexpected private cache definitions")
    start = source.index(CACHE_START)
    end = source.index(CACHE_END, start)
    block = source[start:end]
    if block.count("//go:linkname ") != 2 or "net.zoneCache" not in block or "golang.org/x/net/internal/socket.zoneCache" not in block:
        raise ValueError("Unexpected upstream linkname definitions")
    result = source[:start] + source[end:]
    result = result.replace(CACHE_CALLS, "")
    for name in ("sync", "time"):
        needle = '\t"' + name + '"\n'
        if result.count(needle) != 1:
            raise ValueError("Unexpected cache-only import: " + name)
        result = result.replace(needle, "")
    if "zoneCache" in result or "//go:linkname" in result:
        raise ValueError("Private networking references remain")
    for token in ("func Interfaces()", "func InterfaceAddrs()", "func InterfaceByIndex(", "func InterfaceByName(", "func InterfaceAddrsByInterface(", "func SetAndroidVersion(", "func interfaceTable(", "func interfaceAddrTable(", "func NetlinkRIB("):
        if token != "func NetlinkRIB(" and token not in result:
            raise ValueError("Unexpected loss of public interface discovery: " + token)
    return result


def file_manifest(root):
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("Unexpected symbolic link in local module")
        if p.is_file():
            result[p.relative_to(root).as_posix()] = sha(p.read_bytes())
    if not result:
        raise ValueError("Empty module source")
    return result


def source_tree_sha(files):
    return sha(json.dumps(files, sort_keys=True, separators=(",", ":")).encode())


def copy_writable_source(src, dest):
    # copytree preserves the read-only mode of the root as well as children.
    # Only change permissions in the private copy, never the Go module cache.
    file_manifest(src)
    shutil.copytree(src, dest)
    dest.chmod(0o755)
    for p in dest.rglob("*"):
        p.chmod(0o755 if p.is_dir() else 0o644)
    if any(not (p.stat().st_mode & stat.S_IWUSR) for p in [dest, *dest.rglob("*")]):
        raise ValueError("Copied module is not owner-writable")


def prepare(root, evidence, metadata):
    meta = json.loads(metadata.read_text())
    if (meta.get("Path"), meta.get("Version"), meta.get("Sum"), meta.get("GoModSum")) != (PACKAGE, VERSION, SUM, MOD_SUM):
        raise ValueError("Go proxy module identity or checksum differs from verified baseline")
    src = pathlib.Path(meta["Dir"])
    source = src / "interface_android.go"
    raw = source.read_bytes()
    if git_blob(raw) != ANDROID_BLOB:
        raise ValueError("Android source differs from verified GitHub blob")
    dest = root / "nimivue-anet"
    if dest.exists():
        raise ValueError("Local replacement already exists")
    before = file_manifest(src)
    copy_writable_source(src, dest)
    target = dest / "interface_android.go"
    text = raw.decode("utf-8")
    patched = patch_android(text)
    target.write_text(patched, encoding="utf-8")
    after = file_manifest(dest)
    if set(before) != set(after) or [p for p in before if before[p] != after[p]] != ["interface_android.go"]:
        raise ValueError("Unexpected anet source modifications")
    if "LICENSE" not in after or "go.mod" not in after:
        raise ValueError("Missing original module license or go.mod")
    if not (dest / "go.mod").read_text().startswith("module " + PACKAGE):
        raise ValueError("Module identity changed")
    patch = "".join(difflib.unified_diff(text.splitlines(True), patched.splitlines(True),
                                        fromfile="a/interface_android.go", tofile="b/interface_android.go"))
    (evidence / "ANET-ANDROID-COMPATIBILITY.patch").write_text(patch)
    with zipfile.ZipFile(evidence / ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(after):
            archive.write(dest / name, name)
    provenance = {
        "module": PACKAGE, "version": VERSION, "replacement": LOCAL,
        "upstream_revision": REVISION, "upstream_module_sum": SUM, "upstream_go_mod_sum": MOD_SUM,
        "upstream_android_blob": ANDROID_BLOB, "original_tree_sha256": source_tree_sha(before),
        "patched_tree_sha256": source_tree_sha(after), "files": after,
        "archive_sha256": sha((evidence / ARCHIVE).read_bytes()),
        "patch_sha256": sha(patch.encode()),
        "scope": "Android-only source candidate. Original interface discovery remains; private cache writes removed. Named IPv6 scopes require runtime testing and supported numeric-scope conversion at socket boundaries where necessary. Not full networking compatibility or release clearance.",
    }
    (evidence / MANIFEST).write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    print("Verified anet original module, exact source blob and one-file compatibility patch.")


def load_provenance(evidence):
    info = json.loads((evidence / MANIFEST).read_text())
    required = (PACKAGE, VERSION, LOCAL, REVISION, SUM, MOD_SUM, ANDROID_BLOB)
    actual = tuple(info[k] for k in ("module", "version", "replacement", "upstream_revision",
                                     "upstream_module_sum", "upstream_go_mod_sum", "upstream_android_blob"))
    if actual != required:
        raise ValueError("Unapproved local module provenance")
    archive_path = evidence / ARCHIVE
    if sha(archive_path.read_bytes()) != info["archive_sha256"] or sha((evidence / "ANET-ANDROID-COMPATIBILITY.patch").read_bytes()) != info["patch_sha256"]:
        raise ValueError("Local module evidence checksum mismatch")
    with zipfile.ZipFile(archive_path) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Duplicate local source archive entry")
        files = {name: sha(archive.read(name)) for name in archive.namelist()}
    if files != info["files"] or source_tree_sha(files) != info["patched_tree_sha256"]:
        raise ValueError("Local module source tree evidence mismatch")
    return info


def verify_tree(root, evidence):
    info = load_provenance(evidence)
    files = file_manifest(root / "nimivue-anet")
    if files != info["files"] or source_tree_sha(files) != info["patched_tree_sha256"]:
        raise ValueError("Local replacement source changed during build")
    print("Local anet source verified against archived corresponding-source manifest.")


def normalize_embedded(lines, evidence):
    """Audit original coordinate plus explicit patch provenance, not a fake upstream binary."""
    provenance = load_provenance(evidence)
    output = []
    found = 0
    index = 0
    while index < len(lines):
        current = lines[index]
        tokens = current.strip().split("\t")
        if tokens == ["dep", PACKAGE, VERSION]:
            if index + 1 >= len(lines):
                raise ValueError("Missing embedded local replacement")
            replacement = lines[index + 1].strip().split("\t")
            if replacement != ["=>", LOCAL, "(devel)"]:
                raise ValueError("Unexpected embedded anet replacement")
            # Normalized input to existing strict parser solely for OSV lookup.
            # Original metadata and explicit local-source provenance stay in evidence.
            output.append("\tdep\t" + PACKAGE + "\t" + VERSION + "\t" + SUM)
            found += 1
            index += 2
        else:
            output.append(current)
            index += 1
    if found != 1:
        raise ValueError("Expected exactly one documented embedded local anet replacement")
    return output, provenance


class Tests(unittest.TestCase):
    def fixture(self):
        return ('package anet\nimport (\n\t"sync"\n\t"time"\n)\n'
                'func Interfaces() {}\n' + CACHE_CALLS + 'func InterfaceByName() {}\n' + CACHE_CALLS
                + 'func InterfaceAddrs() {}\nfunc InterfaceByIndex() {}\nfunc InterfaceAddrsByInterface() {}\n'
                + 'func SetAndroidVersion() {}\n' + CACHE_START + '\n//go:linkname zoneCache net.zoneCache\n'
                + '//go:linkname zoneCacheX golang.org/x/net/internal/socket.zoneCache\n'
                + CACHE_END + '\nfunc interfaceTable() {}\nfunc interfaceAddrTable() {}\n')

    def test_removes_only_private_blocks(self):
        result = patch_android(self.fixture())
        self.assertNotIn("zoneCache", result)
        self.assertIn("func InterfaceByName()", result)
        self.assertIn("func interfaceAddrTable()", result)

    def test_readonly_module_root_and_nested_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = pathlib.Path(tmp)
            src = parent / "original"
            src.mkdir()
            nested = src / "mobile"
            nested.mkdir()
            (nested / "file.go").write_text("package mobile\n")
            (nested / "file.go").chmod(0o444)
            nested.chmod(0o555)
            src.chmod(0o555)
            dest = parent / "copy"
            try:
                copy_writable_source(src, dest)
                self.assertEqual(file_manifest(src), file_manifest(dest))
                self.assertEqual(stat.S_IMODE(src.stat().st_mode), 0o555)
                self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o755)
                shutil.rmtree(dest)
                self.assertFalse(dest.exists())
            finally:
                src.chmod(0o755)
                nested.chmod(0o755)

    def test_rejects_source_drift(self):
        with self.assertRaises(ValueError):
            patch_android(self.fixture().replace(CACHE_CALLS, "", 1))


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "--self-test":
        unittest.main(argv=[sys.argv[0]])
    elif mode == "prepare":
        prepare(*map(pathlib.Path, args))
    elif mode == "verify":
        verify_tree(*map(pathlib.Path, args))
    else:
        raise SystemExit("Usage: nimivue_anet_compat.py {prepare|verify} ...")
