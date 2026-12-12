#!/usr/bin/env python3
"""Advance security review of the resolved Go graph and actual Android package closure."""
import datetime
import json
import pathlib
import re
import sys
import unittest

from nimivue_native_integration import GO_MINIMUM, GO_TOOLCHAIN, file_hash, report, validate_go_minimum, read_go_module_graph
from nimivue_osv_audit import audit
from nimivue_anet_compat import PACKAGE as ANET_PACKAGE, VERSION as ANET_VERSION, LOCAL as ANET_LOCAL, load_provenance, verify_tree

VERSION = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.+-]+)?")


def json_stream(data):
    decoder = json.JSONDecoder()
    index = 0
    while index < len(data):
        while index < len(data) and data[index].isspace():
            index += 1
        if index == len(data):
            break
        row, index = decoder.raw_decode(data, index)
        if not isinstance(row, dict):
            raise ValueError("Unexpected Go JSON entry")
        yield row


def effective_coordinate(row, approved_local=False):
    """Use actual downloaded replacement, not the nominal requested module."""
    if row.get("Main"):
        return None
    effective = row.get("Replace") or row
    if approved_local and row.get("Path") == ANET_PACKAGE and row.get("Version") == ANET_VERSION and effective.get("Path") == ANET_LOCAL and not effective.get("Version"):
        # Query original upstream coordinate; the separately verified modified tree is not an upstream binary.
        return ANET_PACKAGE + ":" + ANET_VERSION
    path = effective.get("Path", "")
    version = effective.get("Version", "")
    if (not isinstance(path, str) or not path or path.startswith((".", "/"))
            or ":" in path or any(c.isspace() for c in path)
            or not isinstance(version, str) or not VERSION.fullmatch(version)):
        raise ValueError("Unresolved, local or invalid Go module: " + str(row.get("Path")))
    return f"{path}:{version}"


def select_android_packages(rows, graph, approved_local=False, require_bridge=True):
    linked = set()
    imports = set()
    for row in rows:
        name = row.get("ImportPath")
        if not isinstance(name, str) or not name or row.get("Error") or row.get("DepsErrors") or row.get("Incomplete"):
            raise ValueError("Incomplete Android package closure")
        if name in imports:
            raise ValueError("Duplicate Android package: " + name)
        imports.add(name)
        module = row.get("Module")
        if module is None:
            if not row.get("Standard") and name not in ("C", "unsafe", "builtin"):
                raise ValueError("Missing module metadata for " + name)
            continue
        if not isinstance(module, dict) or module.get("Path") not in graph:
            raise ValueError("Android package module absent from selected graph: " + name)
        resolved = effective_coordinate(graph[module["Path"]], approved_local)
        if resolved != effective_coordinate(module, approved_local):
            raise ValueError("Android package module differs from selected graph: " + name)
        if resolved is not None:
            linked.add(resolved)
    if (require_bridge and "server/bridge" not in imports) or not linked:
        raise ValueError("No complete Android TorrServer bridge package graph")
    return linked, len(imports)


def scan(directory, query=audit):
    graph_path = directory / "TORRSERVER-GO-MODULES.json"
    package_path = directory / "TORRSERVER-ANDROID-PACKAGES.json"
    graph = read_go_module_graph(graph_path)
    version = (directory / "TORRSERVER-GO-VERSION.txt").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"go version go" + re.escape(GO_TOOLCHAIN) + r" \S+", version):
        raise ValueError("Unexpected Go compiler")
    selected = {}
    for package in GO_MINIMUM:
        row = graph.get(package, {})
        if row.get("Replace"):
            raise ValueError("Target remediation module unexpectedly replaced: " + package)
        selected[package] = row.get("Version", "")
    validate_go_minimum(selected)
    approved = False
    local_info = None
    if (directory / "ANET-SOURCE-PROVENANCE.json").exists():
        verify_tree(pathlib.Path.cwd(), directory)
        local_info = load_provenance(directory)
        anet = graph.get(ANET_PACKAGE, {})
        if anet.get("Version") != ANET_VERSION or anet.get("Replace", {}).get("Path") != ANET_LOCAL:
            raise ValueError("Expected audited anet source replacement absent")
        approved = True
    all_modules = {effective_coordinate(row, approved) for row in graph.values()}
    all_modules.discard(None)
    android_rows = list(json_stream(package_path.read_text(encoding="utf-8")))
    linked, count = select_android_packages(android_rows, graph, approved)
    host_path = directory / "TORRSERVER-HOST-TEST-PACKAGES.json"
    host_linked = set()
    host_count = 0
    if host_path.exists():
        host_linked, host_count = select_android_packages(
            json_stream(host_path.read_text(encoding="utf-8")), graph, approved, require_bridge=False)
    # Record actual direct consumers and scope-sensitive code for device acceptance review.
    callsites = []
    for row in android_rows:
        if ANET_PACKAGE not in row.get("Imports", []):
            continue
        for name in row.get("GoFiles", []) + row.get("CgoFiles", []):
            path = pathlib.Path(row["Dir"]) / name
            for line, code in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"\banet\.|\bZone:|\.Zone\b|ListenMulticastUDP|JoinGroup|SplitHostPort|DialTimeout", code):
                    callsites.append({"package": row["ImportPath"], "file": name, "line": line, "source": code.strip()})
    report(directory / "ANET-CALLSITE-REVIEW.json", {"scope": "Direct importers only; named IPv6 scopes, UPnP and torrent network behavior still require device tests.", "callsites": callsites})
    stdlib = "stdlib:" + GO_TOOLCHAIN
    targeted = {f"{p}:{v}" for p, v in selected.items()} | {stdlib}
    runtime = linked | {stdlib}
    queried = all_modules | runtime | targeted | host_linked
    result = {
        "scope": "All resolved Go modules plus exact Android bridge package closure; linked or targeted matches fail. Other selected graph matches require review before release; they are not automatically shipped or harmless. Embedded binary rescan remains required.",
        "queried_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "graph_sha256": file_hash(graph_path),
        "android_packages_sha256": file_hash(package_path),
        "resolved_module_count": len(graph),
        "android_package_count": count,
        "targeted_components": sorted(targeted),
        "android_linked_components": sorted(runtime),
        "selected_versions": selected,
        "local_source_replacement": local_info,
        "host_test_package_count": host_count,
        "host_test_components": sorted(host_linked),
        "toolchain": GO_TOOLCHAIN,
        "queried_components": len(queried),
        "status": "incomplete",
    }
    try:
        findings = query(sorted(queried), ecosystem="Go")
        if set(findings) != queried:
            raise ValueError("OSV result omitted resolved components")
        blocking = {p: findings[p] for p in sorted(runtime | targeted | host_linked) if findings[p]}
        graph_only = {p: findings[p] for p in sorted(queried - (runtime | targeted | host_linked)) if findings[p]}
        parents = {}
        graph_edges = directory / "TORRSERVER-GO-MODULE-GRAPH.txt"
        if graph_edges.exists():
            for line in graph_edges.read_text(encoding="utf-8").splitlines():
                pair = line.split()
                if len(pair) == 2:
                    parents.setdefault(pair[1], set()).add(pair[0])
        review = []
        for component, ids in sorted(findings.items()):
            if not ids:
                continue
            name, version = component.rsplit(":", 1)
            review.append({"component": component, "advisories": ids,
                           "android_linked": component in runtime,
                           "host_build_or_test": component in host_linked,
                           "targeted": component in targeted,
                           "direct_graph_parents": sorted(parents.get(name + "@" + version, set())),
                           "disposition": "blocking" if component in blocking else "not_in_observed_package_closures_review_before_release"})
        report(directory / "GO-DEPENDENCY-REVIEW.json", {"scope": "Actual selected graph, Android and host build/test closure. No graph-only advisory is automatically waived or patched.", "findings": review})
        result.update(components=findings, blocking_matches=blocking, other_graph_matches=graph_only,
                      status="blocking_advisories" if blocking else
                      ("linked_clean_graph_review_required" if graph_only else "no_reported_matches"))
        print("Go full graph scan:", len(queried), "components;",
              len(runtime), "Android-linked components;",
              len(blocking), "blocking matches;", len(graph_only), "other graph matches")
        if blocking:
            raise SystemExit("Targeted, Android-linked or host build/test Go components have reported advisories.")
        if graph_only:
            print("Other selected Go modules have advisories; build/test and release risk review required.")
    finally:
        report(directory / "GO-ADVANCED-PREFLIGHT.json", result)


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.main = {"Path": "server", "Main": True}
        self.original = {"Path": "example.org/old", "Version": "v1.0.0",
                         "Replace": {"Path": "example.org/fork", "Version": "v1.2.0"}}
        self.graph = {"server": self.main, "example.org/old": self.original}
        self.rows = [{"ImportPath": "fmt", "Standard": True},
                     {"ImportPath": "server/bridge", "Module": self.main},
                     {"ImportPath": "example.org/old/pkg", "Module": self.original}]

    def test_consecutive_json(self):
        self.assertEqual(list(json_stream('{"a":1}\n {"b":2}\n')), [{"a": 1}, {"b": 2}])

    def test_actual_replacement_and_closure(self):
        self.assertEqual(select_android_packages(self.rows, self.graph), ({"example.org/fork:v1.2.0"}, 3))

    def test_reject_local_replacement(self):
        with self.assertRaises(ValueError):
            effective_coordinate({"Path": "example.org/old", "Version": "v1.0.0",
                                  "Replace": {"Path": "../local"}})

    def test_reject_unmapped_module(self):
        with self.assertRaises(ValueError):
            select_android_packages(self.rows, {"server": self.main})

    def test_reject_incomplete(self):
        with self.assertRaises(ValueError):
            select_android_packages(self.rows + [{"ImportPath": "broken", "Incomplete": True}], self.graph)

    def test_pseudo_version(self):
        self.assertEqual(effective_coordinate({"Path": "example.org/pkg", "Version": "v0.0.0-20261208102030-123456789abc"}),
                         "example.org/pkg:v0.0.0-20261208102030-123456789abc")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv) == 2:
        scan(pathlib.Path(sys.argv[1]))
    else:
        raise SystemExit("Usage: nimivue_go_graph_audit.py EVIDENCE_DIRECTORY")
