#!/usr/bin/env bash
# Source-only helper. Never traverse a symlink or modify the Go module cache.
nimivue_cleanup_tree() {
    local root="$1" parent="$2" prefix="$3"
    [ -d "$parent" ] && [ ! -L "$parent" ] || return 1
    if [ ! -e "$root" ] && [ ! -L "$root" ]; then return 0; fi
    [ -d "$root" ] && [ ! -L "$root" ] || return 1
    [ "$(dirname "$root")" = "$parent" ] || return 1
    case "$(basename "$root")" in "$prefix".????????) ;; *) return 1;; esac
    find "$root" -type d -exec chmod u+rwx {} \; || return 1
    rm -rf -- "$root" || return 1
    [ ! -e "$root" ] && [ ! -L "$root" ]
}

nimivue_cleanup_on_exit() {
    local status="$1" root="$2" parent="$3" prefix="$4"
    trap - EXIT
    if ! cd "$parent" || ! nimivue_cleanup_tree "$root" "$parent" "$prefix"; then
        echo "Temporary source cleanup failed: $prefix" >&2
        if [ "$status" = 0 ]; then status=1; fi
    fi
    exit "$status"
}

if [ "$(basename "$0")" = nimivue_temp_cleanup.sh ] && [ "$#" = 1 ] && [ "$1" = --self-test ]; then
    set -euo pipefail
    parent="$(mktemp -d)"
    root="$(mktemp -d "$parent/nimivue-test.XXXXXXXX")"
    mkdir -p "$root/readonly/nested"
    printf 'fixture\n' > "$root/readonly/nested/file"
    chmod 555 "$root/readonly/nested" "$root/readonly" "$root"
    if nimivue_cleanup_tree "$root" "$parent" "wrong-prefix"; then exit 1; fi
    nimivue_cleanup_tree "$root" "$parent" "nimivue-test"
    test ! -e "$root"
    rmdir "$parent"
    echo "Read-only temporary tree cleanup and path guard passed."
fi
