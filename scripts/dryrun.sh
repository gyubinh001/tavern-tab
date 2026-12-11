#!/bin/sh
# Local dry run of Tavern Tab against a throwaway gnodev chain.
# Usage: GNOROOT=/path/to/gno-src sh scripts/dryrun.sh [outdir]
set -eu

GNO=${GNO_BIN:-/workspace/tools/gno}
ROOT=${GNOROOT:-/workspace/tmp/gno-src}
PKG="gno.land/r/g163y8f3th5e6mu04wcp8yfp74xpsscjm3k9nx9m/taverntab"
RPC="tcp://127.0.0.1:26657"
OUT=${1:-/tmp/taverntab-render}
PW=${GNOKEY_PASSWORD:?GNOKEY_PASSWORD must be set}

echo "starting gnodev from $(pwd)"
"$GNO/gnodev" local -root "$ROOT" -no-examples . >/tmp/gnodev.log 2>&1 &
DEV_PID=$!
trap 'kill $DEV_PID 2>/dev/null || true; wait $DEV_PID 2>/dev/null || true' EXIT INT TERM

i=0
while [ $i -lt 40 ]; do
	if "$GNO/gnokey" query bank/balances/g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5 -remote "$RPC" >/dev/null 2>&1; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
echo "node ready after ${i}s"

tx() { # key func [args...] -- [send]
	key=$1; shift
	func=$1; shift
	set -- "$key" "$func" "$@"
	echo "--- $func by $key"
	printf '%s\n' "$PW" | "$GNO/gnokey" maketx call -pkgpath "$PKG" -func "$@"
}

echo "--- open tab as tavern"
printf '%s\n' "$PW" | "$GNO/gnokey" maketx call -pkgpath "$PKG" -func OpenTab -args 'Friday night at the Gnome' \
	-gas-fee 40000ugnot -gas-wanted 30000000 -chainid dev -remote "$RPC" -insecure-password-stdin tavern 2>&1 | tail -3
echo "--- alice joins"
printf '%s\n' "$PW" | "$GNO/gnokey" maketx call -pkgpath "$PKG" -func JoinTab -args 1 -args 'Mina' \
	-gas-fee 40000ugnot -gas-wanted 30000000 -chainid dev -remote "$RPC" -insecure-password-stdin alice 2>&1 | tail -3
echo "--- bob joins"
printf '%s\n' "$PW" | "$GNO/gnokey" maketx call -pkgpath "$PKG" -func JoinTab -args 1 -args 'Jun' \
	-gas-fee 40000ugnot -gas-wanted 30000000 -chainid dev -remote "$RPC" -insecure-password-stdin bob 2>&1 | tail -3
echo "--- alice pays a 30 GNOT round"
printf '%s\n' "$PW" | "$GNO/gnokey" maketx call -pkgpath "$PKG" -func AddRound -args 1 -args 30000000 -args 'pitcher and dumplings' \
	-gas-fee 40000ugnot -gas-wanted 30000000 -chainid dev -remote "$RPC" -insecure-password-stdin alice 2>&1 | tail -3
echo "--- tavern pays a 12 GNOT round"
printf '%s\n' "$PW" | "$GNO/gnokey" maketx call -pkgpath "$PKG" -func AddRound -args 1 -args 12000000 -args 'taxi home' \
	-gas-fee 40000ugnot -gas-wanted 30000000 -chainid dev -remote "$RPC" -insecure-password-stdin tavern 2>&1 | tail -3
echo "--- jun settles his 14 GNOT with mina"
printf '%s\n' "$PW" | "$GNO/gnokey" maketx call -pkgpath "$PKG" -func Settle -args 1 -args g1r9m6506ufc8uzqleeqfxl90x2ksrjhxh5fu8zu \
	-send 14000000ugnot -gas-fee 40000ugnot -gas-wanted 30000000 -chainid dev -remote "$RPC" -insecure-password-stdin bob 2>&1 | tail -3

mkdir -p "$OUT"
for page in "" ":tab/1" ":help"; do
	name=$(echo "$page" | tr -c 'a-zA-Z0-9' '_')
	echo "--- GET /r/$PKG$page"
	curl -s "http://127.0.0.1:8888/r/$PKG$page" -o "$OUT/page$name.html"
	echo "saved $OUT/page$name.html ($(wc -c <"$OUT/page$name.html") bytes)"
done

echo "--- render index"
"$GNO/gnokey" query vm/qrender -data "$PKG:" -remote "$RPC" > "$OUT/render-index.txt" 2>&1 || true
echo "--- render tab 1"
"$GNO/gnokey" query vm/qrender -data "$PKG:tab/1" -remote "$RPC" > "$OUT/render-tab1.txt" 2>&1 || true
cat "$OUT/render-tab1.txt"
