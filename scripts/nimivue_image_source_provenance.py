#!/usr/bin/env python3
"""Check upstream commit ancestry separately from the unchanged raw OSV gate."""
import json
from pathlib import Path
import sys
import tempfile

from nimivue_16k_candidates import SOURCES, dump, hash_file, run

# See docs/NIMIVUE_IMAGE_BUILD_REVIEW.md for the OSS-Fuzz verification
# comments. A build endpoint is not necessarily the patch that fixed it.
CHECKS = {
    "libheif": [
        ("OSV-2020-2308", "verified build", "8bec5d258e1e6a1a9a6b04fd15716925cceadd17"),
        ("OSV-2023-1129", "verified build", "7b6c39c2427f711f15c3d332e6ed6245d180fc43"),
    ],
    "libde265": [
        ("OSV-2020-2308", "decoder in verified build", "0b1752abff97cb542941d317a0d18aa50cb199b1"),
    ],
    "libjxl": [
        ("OSV-2022-608", "verified build", "26816e85f7751512484316bd4177ef6e92fc2963"),
        ("OSV-2022-608", "alpha row lifetime fix", "66afb51bb4f132f205ba16d236993ebf8fdba89f"),
        ("OSV-2022-725", "callback rendering fix and verified build", "0103e5a901b776c46b55081fd6b647fbdd618472"),
    ],
}


def main(work, evidence):
    source = evidence / "SOURCE-SECURITY-REVIEW.json"
    scan = json.loads(source.read_text())
    results = []
    for name, checks in CHECKS.items():
        url, revision = SOURCES[name]
        rows = [row for row in scan["sources"] if row["name"] == name]
        head = run("git", "rev-parse", "HEAD", cwd=work / "src" / name, capture=True).strip()
        if len(rows) != 1 or rows[0]["url"] != url or rows[0]["commit"] != revision or head != revision:
            raise ValueError("Source mismatch between build, scan and pin for " + name)
        # Fetch only commit history in isolation. Do not deepen or change the build checkout.
        with tempfile.TemporaryDirectory() as repo:
            run("git", "init", "--bare", "--quiet", repo)
            run("git", "fetch", "--quiet", "--no-tags", "--filter=tree:0", "--depth=4500",
                url, revision, cwd=repo)
            for advisory, role, base in checks:
                run("git", "merge-base", "--is-ancestor", base, revision, cwd=repo)
                results.append(dict(name=name, commit=revision, advisory=advisory, role=role,
                                    ancestor=base, ancestry_verified=True))
    dump(evidence / "SOURCE-ANCESTRY.json", {
        "scan_sha256": hash_file(source), "checks": results, "release_approved": False,
        "raw_findings": {r["name"]: r["advisories"] for r in scan["sources"] if r["advisories"]},
        "scope": "Historical ancestry only. No advisory disposition or waiver.",
    })
    print("Verified", len(results), "ancestry checks. Raw source gate unchanged.")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
