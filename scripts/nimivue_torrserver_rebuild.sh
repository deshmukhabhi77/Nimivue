#!/usr/bin/env bash
# Clean recovered source, documented Go dependency updates, ARM64 c-shared build.
set -euo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export GIT_TERMINAL_PROMPT=0 GOTOOLCHAIN=go1.26.12 GOPROXY=https://proxy.golang.org GOSUMDB=sum.golang.org
export GOPRIVATE= GONOSUMDB= GONOPROXY=
root="$(mktemp -d "$RUNNER_TEMP/nimivue-torrserver.XXXXXXXX")"
out="$(realpath -m "$1")"
stage="$(realpath -m "$2")"
mkdir -p "$out" "$stage"
source "$script_dir/nimivue_temp_cleanup.sh"
trap 'nimivue_cleanup_on_exit "$?" "$root" "$RUNNER_TEMP" nimivue-torrserver' EXIT
revision=0b03be8e9cbd6330a5f75397d8856efc1bd35376
git -C "$root" init -q
git -C "$root" remote add origin https://gitlab.com/Secozzi/torrserver.git
git -C "$root" -c protocol.file.allow=never fetch --depth=1 origin "$revision"
git -C "$root" checkout --detach -q FETCH_HEAD
test "$(git -C "$root" rev-parse HEAD)" = "$revision"
test -z "$(git -C "$root" status --porcelain)"
printf '%s  https://gitlab.com/Secozzi/torrserver.git\n' "$revision" > "$out/TORRSERVER-SOURCE.txt"
cd "$root/server"
test -f bridge/torrserver_bridge.go
test -f go.mod
test -f go.sum
go version | tee "$out/TORRSERVER-GO-VERSION.txt"
grep -q 'go1.26.12 ' "$out/TORRSERVER-GO-VERSION.txt"
# Fix the single upstream diagnostic with the AST helper, not by weakening vet.
GOWORK=off GO111MODULE=off go run "$script_dir/nimivue_fix_torrserver_format.go" --self-test | tee "$out/TORRSERVER-FORMAT-PATCH-TEST.log"
GOWORK=off GO111MODULE=off go run "$script_dir/nimivue_fix_torrserver_format.go" -- "$root/server/web/api/utils/link.go" 72 | tee "$out/TORRSERVER-FORMAT-PATCH.log"
git -C "$root" diff --check
git -C "$root" diff -- server/web/api/utils/link.go > "$out/TORRSERVER-SOURCE-COMPATIBILITY.patch"
test -s "$out/TORRSERVER-SOURCE-COMPATIBILITY.patch"
go get github.com/quic-go/quic-go@v0.59.1 golang.org/x/crypto@v0.61.0 golang.org/x/image@v0.45.0 golang.org/x/net@v0.65.0 golang.org/x/text@v0.45.0 golang.org/x/sys@v0.51.0 2>&1 | tee "$out/TORRSERVER-GO-GET.log"
# Preserve the original checked module and use only an explicit, audited source replacement.
go mod download -json github.com/wlynxg/anet@v0.0.5 > "$out/ANET-ORIGINAL-MODULE.json"
go mod verify | tee "$out/TORRSERVER-GO-VERIFY.txt"
python3 "$script_dir/nimivue_anet_compat.py" prepare "$root/server" "$out" "$out/ANET-ORIGINAL-MODULE.json"
go mod edit -replace=github.com/wlynxg/anet=./nimivue-anet
go mod verify | tee "$out/TORRSERVER-GO-VERIFY-LOCAL.txt"
go list -m all > "$out/TORRSERVER-GO-MODULES.txt"
go list -m -json all > "$out/TORRSERVER-GO-MODULES.json"
go mod graph > "$out/TORRSERVER-GO-MODULE-GRAPH.txt"
git -C "$root" diff -- server/go.mod server/go.sum > "$out/TORRSERVER-DEPENDENCIES.patch"
test -s "$out/TORRSERVER-DEPENDENCIES.patch"
# Catch incompatible or still-vulnerable selected modules before native compilation.
test -n "$ANDROID_HOME"
android_cc="$ANDROID_HOME/ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android21-clang"
test -x "$android_cc"
GOOS=android GOARCH=arm64 GOARM64=v8.0 CGO_ENABLED=1 CC="$android_cc" go list -mod=readonly -deps -json -tags=nosqlite,nomsgpack ./bridge > "$out/TORRSERVER-ANDROID-PACKAGES.json"
GOOS=linux GOARCH=amd64 CGO_ENABLED=1 go list -mod=readonly -deps -test -json -tags=nosqlite,nomsgpack ./... > "$out/TORRSERVER-HOST-TEST-PACKAGES.json"
python3 "$script_dir/nimivue_go_graph_audit.py" "$out"
test "$(go list -mod=readonly -f '{{.Name}}' ./bridge)" = main
git -C "$root" diff --name-only > "$out/TORRSERVER-CHANGED-FILES.txt"
if grep -Ev '^(server/go\.mod|server/go\.sum|server/web/api/utils/link\.go)$' "$out/TORRSERVER-CHANGED-FILES.txt"; then
    echo "Unexpected upstream source modifications" >&2
    exit 1
fi
git -C "$root" ls-files --others --exclude-standard > "$out/TORRSERVER-NEW-SOURCE-FILES.txt"
if grep -Ev '^server/nimivue-anet/' "$out/TORRSERVER-NEW-SOURCE-FILES.txt"; then
    echo "Unexpected new source files" >&2
    exit 1
fi
python3 "$script_dir/nimivue_anet_compat.py" verify "$root/server" "$out"
GOOS=linux GOARCH=amd64 CGO_ENABLED=1 go vet -mod=readonly -tags=nosqlite,nomsgpack ./... 2>&1 | tee "$out/TORRSERVER-VET.log"
GOOS=linux GOARCH=amd64 CGO_ENABLED=1 go test -mod=readonly -tags=nosqlite,nomsgpack -timeout=2m ./... 2>&1 | tee "$out/TORRSERVER-TEST.log"
test -n "$ANDROID_HOME"
export CC="$android_cc"
export GOOS=android GOARCH=arm64 GOARM64=v8.0 CGO_ENABLED=1
go build -mod=readonly -buildmode=c-shared -tags=nosqlite,nomsgpack -trimpath -ldflags="-extldflags=-Wl,-z,max-page-size=16384,-z,common-page-size=16384" -o "$stage/libtorrserver.so" ./bridge 2>&1 | tee "$out/TORRSERVER-BUILD.log"
test -s "$stage/libtorrserver.so"
test -s "$stage/libtorrserver.h"
cp "$stage/libtorrserver.h" "$out/TORRSERVER-BRIDGE-HEADER.txt"
go version -m "$stage/libtorrserver.so" | sed "1s|$stage/||" > "$out/TORRSERVER-EMBEDDED-GO.txt"
sha256sum "$stage/libtorrserver.so" | sed "s|$stage/||" > "$out/TORRSERVER-LIBRARY-SHA256.txt"
python3 "$script_dir/nimivue_anet_compat.py" verify "$root/server" "$out"
python3 "$script_dir/nimivue_native_integration.py" verify-embedded-go "$out" "$stage/libtorrserver.so"
git -C "$root" diff -- server/go.mod server/go.sum > "$out/TORRSERVER-DEPENDENCIES.patch"
printf 'New source-built ARM64 candidate; historical modified tree not recovered.\n' > "$out/TORRSERVER-RESULT.txt"
