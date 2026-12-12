#!/usr/bin/env python3
"""Review known advisories indexed for pinned native source commits.
This evidence cannot certify the entire native dependency closure.
"""
import datetime
import json
import pathlib
import sys

from nimivue_osv_audit import request_batch

SOURCES = {
    "FFmpeg 7.1.6": "bfc1195a2bc9b3d88cd4d1fddfb23193a6ef08ee",
    "Mbed TLS 3.6.8": "82e69999f91126589a28b70dd75b69fbcabe2711",
    "dav1d 1.5.5": "6c7bee685677fd997a431302be4fea8ea4017606",
    "libxml2 2.13.9": "04af2cabb9f859c198b8a553c028a87481199410",
    "MPV source recipe": "d82701962f99051a18d65c215b70d41ebadd9a22",
    "MPV wrapper 1.17.n": "484373b7cb772d43405c4312af1ad4f508f6dbd0",
    "FFmpeg-kit wrapper 1.18": "0f1bfb5d9ca2711e723406b25f0aa6a0c1500826",
    "libass 0.17.5": "4a05d8127f525943ebf45fdc6497c9e665947f0d",
    "libplacebo 7.349.0": "1fd3c7bde7b943fe8985c893310b5269a09b46c5",
    "HarfBuzz 15.2.0": "ed51d202cfd0c29372d3ee056eb0dc715688a410",
    "FriBidi 1.0.16": "68162babff4f39c4e2dc164a5e825af93bda9983",
    "libunibreak 6.1": "304585d8e2d63187507368d612c3d5fff1486368",
    "FreeType 2.15.0": "37515cf56ba3349656049edbed89ffc6f6466f2d",
}


def scan():
    pending = [(name, {"commit": sha}) for name, sha in SOURCES.items()]
    matches = {name: set() for name in SOURCES}
    tokens = {name: set() for name in SOURCES}
    while pending:
        batch, pending = pending[:50], pending[50:]
        results = request_batch([query for _, query in batch]).get("results")
        if not isinstance(results, list) or len(results) != len(batch):
            raise ValueError("Incomplete native OSV response")
        for (name, query), row in zip(batch, results):
            if not isinstance(row, dict) or set(row) - {"vulns", "next_page_token"}:
                raise ValueError("Unexpected native OSV response")
            for vuln in row.get("vulns", []):
                identifier = vuln["id"]
                if not isinstance(identifier, str) or not identifier:
                    raise ValueError("Invalid native advisory identifier")
                matches[name].add(identifier)
            token = row.get("next_page_token")
            if token:
                if token in tokens[name] or len(tokens[name]) >= 50:
                    raise ValueError("Repeated native OSV pagination")
                tokens[name].add(token)
                pending.append((name, dict(query, page_token=token)))
    return {name: sorted(ids) for name, ids in matches.items()}


def main(directory):
    directory.mkdir(parents=True, exist_ok=True)
    result = {"scope": "Commit-based OSV discovery only. Incomplete native indexes, unpinned historical static dependencies, other AARs and source/licensing gaps remain release blockers. This report does not permit release, including if no matches are returned.",
              "queried_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "source_commits": SOURCES, "status": "incomplete",
              "known_review_items": [
                  "libxml2 2.13.9 is only a same-series compatibility update; later security fixes and SONAME migration need full wrapper rebuild review.",
                  "MPV and FFmpeg-kit original wrapper and linked-code corresponding source still incomplete.",
                  "Other packaged native libraries need version and license coverage.",
                  "MPV source commit findings refer to the unmodified pinned base. Backport patch, rebuilt binary and ABI evidence are reviewed separately; the original APK library remains unchanged.",
                  "Lua 5.2.4 is an official checksum-pinned archive, not covered by this commit-indexed scan; review Lua and transitive native inputs separately.",
                  "Mbed TLS 3.6.x support ends March 2027; plan maintained-line migration.",
              ]}
    try:
        result["matches"] = scan()
        result["status"] = "completed_review_required"
        font_keys = ("libass 0.17.5", "HarfBuzz 15.2.0", "FreeType 2.15.0")
        result["font_candidate_matches"] = {key: result["matches"][key] for key in font_keys}
        print("Native source commit advisory review:", sum(bool(ids) for ids in result["matches"].values()), "components with matches")
    except Exception as exc:
        result["error"] = type(exc).__name__
        print("::warning::Native commit advisory discovery incomplete; production clearance remains blocked")
    finally:
        (directory / "NATIVE-SOURCE-ADVISORIES.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if "--require-font-candidates-clean" in sys.argv:
        if result["status"] != "completed_review_required" or any(result["font_candidate_matches"].values()):
            raise SystemExit("Font candidate commit scan incomplete or reported matches; review before MPV compile.")


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
