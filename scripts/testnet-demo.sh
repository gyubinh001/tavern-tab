#!/bin/sh
# Replays the Tavern Tab demo on the Gno.land testnet (onyx-1).
# Every tx line below is a real transaction signed by a real key:
# three wallets, real GNOT, real settlement through the realm banker.
#
#   usage: GNOKEY_PASSWORD=... sh scripts/testnet-demo.sh
#
# Tab #1 is opened first and left running; tab #2 is opened, settled and closed.
set -eu

GNO=${GNO_BIN:-/workspace/tools/gno}
RPC=${RPC:-https://rpc.onyx.testnets.gno.land:443}
CHAIN=${CHAIN:-onyx-1}
PKG=gno.land/r/g163y8f3th5e6mu04wcp8yfp74xpsscjm3k9nx9m/taverntab/v3
MINA=g1r9m6506ufc8uzqleeqfxl90x2ksrjhxh5fu8zu
PW=${GNOKEY_PASSWORD:?GNOKEY_PASSWORD must be set}

tx() { # key func [gnokey flags...]
	key=$1
	func=$2
	shift 2
	echo "### $key $func $*"
	printf '%s\n' "$PW" | "$GNO/gnokey" maketx call -pkgpath "$PKG" -func "$func" "$@" \
		-gas-fee 500000ugnot -gas-wanted 200000000 -chainid "$CHAIN" -remote "$RPC" \
		-insecure-password-stdin "$key" 2>&1 |
		grep -E "^(OK|GAS USED|STORAGE DELTA|TOTAL TX COST|\(|Data:|--=)" || true
	echo
}

echo "== Tab 1: a working tab that stays open"
tx alice OpenTab -args 'Hackathon war room'
tx bob JoinTab -args 1 -args 'Jun'
tx tavern JoinTab -args 1 -args 'Gyubin'
tx alice AddRound -args 1 -args 24000000 -args 'coffee and snacks'
tx bob AddRound -args 1 -args 6000000 -args 'late taxi'
tx tavern Settle -args 1 -args "$MINA" -send 10000000ugnot

echo "== Tab 2: a night that ends square"
tx tavern OpenTab -args 'Friday night at the Gnome'
tx alice JoinTab -args 2 -args 'Mina'
tx bob JoinTab -args 2 -args 'Jun'
tx alice AddRound -args 2 -args 30000000 -args 'pitcher and dumplings'
tx tavern AddRound -args 2 -args 12000000 -args 'taxi home'
tx bob AddRound -args 2 -args 9000000 -args 'the last round'
tx bob Settle -args 2 -args "$MINA" -send 8000000ugnot
tx tavern Settle -args 2 -args "$MINA" -send 5000000ugnot
tx tavern CloseTab -args 2
