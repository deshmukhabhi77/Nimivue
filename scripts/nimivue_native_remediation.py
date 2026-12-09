#!/usr/bin/env python3
"""Find reviewed Go version candidates and probe public TorrServer source metadata.
No code is executed from the source repository; no credentials are used.
"""
import datetime
import json
import pathlib
import re
import sys
import unittest
import urllib.error
import urllib.parse
import urllib.request

from nimivue_osv_audit import audit

BASELINE = {
    "github.com/quic-go/quic-go": "v0.59.0",
    "golang.org/x/crypto": "v0.51.0",
    "golang.org/x/image": "v0.33.0",
    "golang.org/x/net": "v0.55.0",
    "golang.org/x/text": "v0.37.0",
    "stdlib": "1.26.4",
}
PROJECT = "https://gitlab.com/api/v4/projects/" + urllib.parse.quote("Secozzi/torrserver", safe="")
REVISION = "0b03be8e9cbd6330a5f75397d8856efc1bd35376"


def get(url, limit=4 * 1024 * 1024):
    req = urllib.request.Request(url, headers={"User-Agent": "Nimivue-native-source-review"})
    with urllib.request.urlopen(req, timeout=45) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError("Response exceeds review limit")
    return body


def version_tuple(value):
    match = re.fullmatch(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)", value)
    return tuple(map(int, match.groups())) if match else None


def candidates(current, versions, same_minor=False):
    baseline = version_tuple(current)
    values = {}
    for value in versions:
        parsed = version_tuple(value)
        if not parsed or parsed <= baseline or parsed[0] != baseline[0]:
            continue
        if same_minor and parsed[1] != baseline[1]:
            continue
        values[parsed] = value
    ordered = [values[key] for key in sorted(values)]
    return ordered[:80], len(ordered) > 80


def versions_for(package):
    if package == "stdlib":
        releases = json.loads(get("https://go.dev/dl/?mode=json&include=all"))
        return [row["version"].removeprefix("go") for row in releases if row.get("stable")]
    url = "https://proxy.golang.org/" + urllib.parse.quote(package, safe="/") + "/@v/list"
    return get(url).decode("utf-8").splitlines()


def report_versions(directory):
    result = {
        "baseline_ci": 48282818272,
        "baseline_archive_sha256": "24e93e8c5a78ef5a124e54cf55efb519e5f5d9cb13861414a8232fdf6f2e165d",
        "queried_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "scope": "Candidate stable versions newer than the embedded versions, same major (same minor for stdlib). Advisory matches only, not API compatibility or release clearance.",
        "status": "incomplete",
        "packages": {},
    }
    failed = False
    for package, current in BASELINE.items():
        row = {"current": current}
        result["packages"][package] = row
        try:
            available, truncated = candidates(current, versions_for(package), package == "stdlib")
            coords = [f"{package}:{v}" for v in [current] + available]
            findings = audit(coords, ecosystem="Go")
            clean = [v for v in available if not findings[f"{package}:{v}"]]
            row.update(status="queried", tested_versions=available, truncated=truncated,
                       current_matches=findings[f"{package}:{current}"],
                       candidate_matches={v: findings[f"{package}:{v}"] for v in available},
                       first_tested_zero_match_version=clean[0] if clean else None)
            print(package, current, "->", row["first_tested_zero_match_version"], "(candidate only)")
        except Exception as exc:
            row.update(status="incomplete", error=type(exc).__name__)
            failed = True
    result["status"] = "incomplete" if failed else "completed_review_required"
    (directory / "GO-REMEDIATION-CANDIDATES.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if failed:
        raise SystemExit("Go candidate discovery incomplete; inspect evidence.")


def probe(directory):
    report = {"scope": "Unauthenticated public GitLab API metadata only; no claim of recovery of modified Go tree.",
              "project_url": "https://gitlab.com/Secozzi/torrserver/", "embedded_revision": REVISION,
              "embedded_vcs_modified": True}
    for label, url in (("project", PROJECT), ("commit", PROJECT + "/repository/commits/" + REVISION)):
        row = {}
        report[label] = row
        try:
            value = json.loads(get(url))
            row["status"] = "retrieved"
            if label == "project":
                row.update(project_id=value.get("id"), visibility=value.get("visibility"),
                           default_branch=value.get("default_branch"), path=value.get("path_with_namespace"))
            else:
                row.update(id=value.get("id"), exact_revision=value.get("id") == REVISION)
        except urllib.error.HTTPError as exc:
            row.update(status="not_retrieved", http_status=exc.code)
        except Exception as exc:
            row.update(status="not_retrieved", error=type(exc).__name__)
    if report["commit"].get("exact_revision"):
        paths = []
        try:
            for page in range(1, 21):
                url = PROJECT + f"/repository/tree?ref={REVISION}&recursive=true&per_page=100&page={page}"
                rows = json.loads(get(url))
                if not isinstance(rows, list):
                    raise ValueError("Unexpected tree response")
                paths.extend(row["path"] for row in rows if row.get("type") == "blob")
                if len(rows) < 100:
                    break
            report["tree"] = {"status": "retrieved", "listed_files": len(paths), "possibly_truncated": page == 20,
                              "go_files": [p for p in paths if p.endswith(".go")],
                              "build_files": [p for p in paths if p.rsplit("/", 1)[-1] in ("go.mod", "go.sum", "Makefile")]}
        except Exception as exc:
            report["tree"] = {"status": "incomplete", "error": type(exc).__name__}
    (directory / "TORRSERVER-GITLAB-PROBE.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("TorrServer public source probe:", report["project"]["status"], report["commit"]["status"])
    print("A matching clean commit alone cannot recover modifications recorded in the binary.")


class Tests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(candidates("v0.59.0", ["v0.59.0", "v0.60.0", "v0.59.1", "v0.60.1-rc1", "v1.0.0"]), (["v0.59.1", "v0.60.0"], False))
        self.assertEqual(candidates("1.26.4", ["1.26.5", "1.27.0", "1.26.6"], True), (["1.26.5", "1.26.6"], False))


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv) == 3:
        out = pathlib.Path(sys.argv[2])
        out.mkdir(parents=True, exist_ok=True)
        {"versions": report_versions, "source": probe}[sys.argv[1]](out)
    else:
        raise SystemExit("Usage: nimivue_native_remediation.py {versions|source} OUTPUT")
