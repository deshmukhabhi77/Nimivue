#!/usr/bin/env python3
"""Collect embedded license/configuration and Go module clues without executing native code."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ASCII = re.compile(rb"[ -~]{12,}")
NAMES = {"libavcodec.so", "libavutil.so", "libffmpegkit.so", "libmpv.so", "libtorrserver.so"}


def clues(path):
    evidence = []
    with ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if not name.startswith("lib/") or name.rsplit("/", 1)[-1] not in NAMES:
                continue
            data = archive.read(name)
            matches = set()
            for match in ASCII.finditer(data):
                value = match.group()
                if (b"license: GPL version" in value or b"license: LGPL version" in value
                        or b"--enable-gpl" in value or b"--enable-version3" in value
                        or b"--enable-nonfree" in value or b"FFmpeg version n" in value):
                    matches.add(value[:4096].decode("ascii"))
            item = {
                "apk": path.name,
                "entry": name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "embedded_clues": sorted(matches)[:30],
            }
            if name.endswith("/libtorrserver.so") and shutil.which("go"):
                with tempfile.TemporaryDirectory() as directory:
                    native = Path(directory) / "libtorrserver.so"
                    native.write_bytes(data)
                    result = subprocess.run(
                        ["go", "version", "-m", str(native)],
                        capture_output=True, text=True, timeout=30, check=False,
                    )
                    item["go_build_info"] = result.stdout.replace(str(native), "libtorrserver.so").splitlines()
                    item["go_build_info_status"] = result.returncode
            evidence.append(item)
    return evidence


def main():
    apks = sorted(Path(sys.argv[1]).glob("*.apk"))
    if not apks:
        raise SystemExit("No APKs")
    report = [item for apk in apks if "universal" not in apk.name for item in clues(apk)]
    if not report:
        raise SystemExit("No expected native-library clues found")
    print(json.dumps({
        "notice": "Embedded clues are not a complete license or corresponding-source determination.",
        "libraries": report,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
