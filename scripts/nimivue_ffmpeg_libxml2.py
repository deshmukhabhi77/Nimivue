#!/usr/bin/env python3
"""Patch the pinned Android wrapper's complete libxml2 build recipe.

The upstream autogen.sh runs configure unless NOCONFIGURE is set. Keeping
configure options only on the later invocation therefore never reached the
first configure in a clean checkout (Build 4 failed probing libiconv).
"""
import argparse
import hashlib
import pathlib


# aniyomiorg/aniyomi-mpv-lib da7c885c18ae117ca27239c562ea7572fce3d4f5,
# buildscripts/scripts/libxml2.sh, Git blob ad2a4e177616c6cc687da237f7a1ca90c54d3064.
UPSTREAM_RECIPE_SHA256 = "74485b0a9fa0e7d129a65883c5156d3f9cde96484c3d638159dde7656f9b257b"


def patch_recipe(path, version):
    if version not in ("2.13.9", "2.15.4"):
        raise ValueError("Unreviewed libxml2 source version: " + version)
    original = path.read_bytes()
    if hashlib.sha256(original).hexdigest() != UPSTREAM_RECIPE_SHA256:
        raise ValueError("Unexpected pinned libxml2 build recipe")
    # Keep the existing no-iconv/no-Python configuration and XPointer queries.
    # XPointer locations were already disabled by default in the old release
    # and were removed upstream in 2.15; do not pass a removed option there.
    xptr_flag = "--with-xptr" if version == "2.15.4" else "--with-xptr --without-xptr-locs"
    path.write_text('''#!/bin/bash -e

. ../../include/path.sh

case "${1:-}" in
    build) ;;
    clean)
        if [ -f Makefile ]; then make clean; fi
        exit 0
        ;;
    *) exit 255 ;;
esac

# A clean source checkout has no Makefile. Bootstrap without configuring,
# then perform exactly one configure with the complete Android option set.
if [ -f Makefile ]; then make distclean; fi
if [ ! -f configure ]; then NOCONFIGURE=1 ./autogen.sh; fi

./configure \\
    --host="$ndk_triple" \\
    --without-python \\
    --without-iconv \\
    ''' + xptr_flag + '''
make -j"$cores"
make DESTDIR="$prefix_dir" install
''', encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=pathlib.Path)
    parser.add_argument("version")
    args = parser.parse_args()
    patch_recipe(args.recipe, args.version)


if __name__ == "__main__":
    main()
