#!/usr/bin/env python3
"""Record SHA-256 of each native shared library in every built APK; no license claims."""
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

def main():
    directory = Path(sys.argv[1])
    apks = sorted(directory.glob("*.apk"))
    if not apks:
        raise SystemExit("No APKs found for audit")
    print("apk\tnative_entry\tuncompressed_bytes\tsha256")
    for apk in apks:
        with ZipFile(apk) as archive:
            for entry in sorted(archive.infolist(), key=lambda item: item.filename):
                if not entry.filename.startswith("lib/") or not entry.filename.endswith(".so"):
                    continue
                digest = hashlib.sha256()
                with archive.open(entry) as library:
                    for chunk in iter(lambda: library.read(1024 * 1024), b""):
                        digest.update(chunk)
                print(f"{apk.name}\t{entry.filename}\t{entry.file_size}\t{digest.hexdigest()}")

if __name__ == "__main__":
    main()
