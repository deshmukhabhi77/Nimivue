#!/usr/bin/env python3
"""Hash upstream release AARs without retaining or redistributing binaries."""
import hashlib
import json
import pathlib
import sys
import urllib.request

ASSETS = [
    ("MPV 1.17.n", "https://github.com/aniyomiorg/aniyomi-mpv-lib/releases/download/1.17.n/aniyomi-mpv-lib-1.17.n.aar", 14864948, "a08c2d3345fb1f46f7ffe2f68999f244666de4a1ed1f90a0cef6c1c761a6d793"),
    ("FFmpeg-kit 1.18", "https://github.com/jmir1/ffmpeg-kit/releases/download/1.18/aniyomi-ffmpeg-kit-1.18.aar", 47153031, "f3cfbd97f85ba25bcd6c594227d10df612f69ad4499576b65a4aa01190be21d9"),
    ("TorrServer 0.1.1", "https://repo.maven.apache.org/maven2/io/github/secozzi/torrserver/0.1.1/torrserver-0.1.1.aar", 29891924, "b59452445baf3a130444bf74ebd3bf4dc8279bfd772309493b29fe5eda5ca713"),
]


def main():
    output = pathlib.Path(sys.argv[1])
    reports = []
    for name, url, expected_size, expected_hash in ASSETS:
        row = {"component": name, "url": url, "expected_sha256": expected_hash, "expected_bytes": expected_size}
        try:
            digest = hashlib.sha256()
            count = 0
            request = urllib.request.Request(url, headers={"User-Agent": "Nimivue-release-audit"})
            with urllib.request.urlopen(request, timeout=90) as response:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    count += len(block)
                    if count > expected_size:
                        raise ValueError("Asset exceeds reviewed size")
                    digest.update(block)
            row.update(bytes=count, sha256=digest.hexdigest(),
                       matches=count == expected_size and digest.hexdigest() == expected_hash)
        except Exception as error:
            row.update(matches=False, error=type(error).__name__)
        reports.append(row)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"scope": "Binary provenance only; source, patches and license clearance remain separate", "assets": reports}, indent=2) + "\n", encoding="utf-8")
    if not all(row["matches"] for row in reports):
        raise SystemExit("One or more upstream assets could not be verified. Review report.")


if __name__ == "__main__":
    main()
