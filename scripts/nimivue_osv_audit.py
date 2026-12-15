#!/usr/bin/env python3
"""Report OSV matches for resolved Maven components; not a native-code security clearance."""
import csv
import datetime
import hashlib
import json
import pathlib
import re
import sys
import unittest
import urllib.request
import urllib.error
import time

URL = "https://api.osv.dev/v1/querybatch"


def components(path):
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames != ["component", "artifact", "bytes", "sha256"]:
            raise ValueError("Unexpected external artifact manifest header")
        result = set()
        count = 0
        for row in reader:
            if not re.fullmatch(r"[^:\s]+:[^:\s]+:[^:\s]+", row["component"]):
                raise ValueError("Malformed component coordinate")
            if not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) or int(row["bytes"]) < 1:
                raise ValueError("Malformed artifact evidence")
            result.add(row["component"])
            count += 1
    if not result:
        raise ValueError("Empty dependency manifest")
    return sorted(result), count


def request_batch(queries):
    request = urllib.request.Request(
        URL, data=json.dumps({"queries": queries}).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Nimivue-release-audit"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
            retry_after = error.headers.get("Retry-After", "")
            delay = min(120, max(2 ** (attempt + 2), int(retry_after) if retry_after.isdigit() else 0))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
            delay = 2 ** (attempt + 2)
        time.sleep(delay)
    raise RuntimeError("OSV request retry exhausted")


def audit(coords, request=request_batch, ecosystem="Maven"):
    findings = {coord: set() for coord in coords}
    seen = {coord: set() for coord in coords}
    pending = []
    for coord in coords:
        package, version = coord.rsplit(":", 1)
        pending.append((coord, {"package": {"name": package, "ecosystem": ecosystem}, "version": version}))
    while pending:
        batch, pending = pending[:50], pending[50:]
        response = request([q for _, q in batch])
        results = response.get("results")
        if not isinstance(results, list) or len(results) != len(batch):
            raise ValueError("Incomplete OSV response")
        for (coord, query), result in zip(batch, results):
            if not isinstance(result, dict) or set(result) - {"vulns", "next_page_token"}:
                raise ValueError("Unexpected OSV result")
            for vuln in result.get("vulns", []):
                identifier = vuln["id"]
                if not isinstance(identifier, str) or not identifier:
                    raise ValueError("Invalid advisory identifier")
                findings[coord].add(identifier)
            token = result.get("next_page_token")
            if token:
                if token in seen[coord] or len(seen[coord]) >= 50:
                    raise ValueError("Repeated or excessive pagination")
                seen[coord].add(token)
                pending.append((coord, dict(query, page_token=token)))
    return {coord: sorted(ids) for coord, ids in findings.items()}


class AuditTests(unittest.TestCase):
    def test_pagination_and_deduplication(self):
        replies = iter([
            {"results": [{"vulns": [{"id": "TEST-1"}], "next_page_token": "next"}, {}]},
            {"results": [{"vulns": [{"id": "TEST-1"}, {"id": "TEST-2"}]}]},
        ])
        def fake(queries):
            if len(queries) == 1:
                self.assertEqual(queries[0]["page_token"], "next")
            return next(replies)
        self.assertEqual(audit(["g:a:1", "g:b:2"], fake),
                         {"g:a:1": ["TEST-1", "TEST-2"], "g:b:2": []})

    def test_incomplete_response_fails(self):
        with self.assertRaises(ValueError):
            audit(["g:a:1"], lambda _: {"results": []})


def main():
    if sys.argv[1:] == ["--self-test"]:
        unittest.main(argv=[sys.argv[0]])
        return
    if len(sys.argv) != 3:
        raise SystemExit("Usage: nimivue_osv_audit.py EXTERNAL-ARTIFACTS.tsv OUTPUT.json")
    path, output = map(pathlib.Path, sys.argv[1:])
    coords, count = components(path)
    report = {
        "scope": "Resolved Maven artifact coordinates only; embedded native libraries, shaded code, non-Maven components and unindexed packages require separate review.",
        "queried_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "manifest_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "artifact_entries": count,
        "unique_components": len(coords),
        "status": "incomplete",
    }
    try:
        report["components"] = audit(coords)
        report["components_with_matches"] = sum(bool(ids) for ids in report["components"].values())
        report["status"] = "completed_review_required"
    finally:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("OSV query completed; components with advisory matches:", report["components_with_matches"])
    print("Absence of matches is not security clearance.")


if __name__ == "__main__":
    main()
