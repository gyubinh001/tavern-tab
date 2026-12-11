<p align="center">
  <img src="docs/logo.png" alt="Tavern Tab" width="140">
</p>

# Tavern Tab

**Shared tabs for the crew, settled in GNOT.** A [Gno.land](https://gno.land) realm where friends
log what they paid for a shared bill, and the chain answers the only question that matters:
*who pays whom, and how much.*

- **Live on the Onyx testnet** — https://onyx.testnets.gno.land/r/g163y8f3th5e6mu04wcp8yfp74xpsscjm3k9nx9m/taverntab/v3
- **Demo video (1 min 44 s)** — https://youtu.be/qRlM-n9xIcA
- **Built for** the [Gnome Tavern Hackathon](https://dorahacks.io/hackathon/gnome-tavern/detail) on DoraHacks

![The tavern floor](docs/screenshots/01-index.png)

---

## Why

Splitting a bill with friends runs on a spreadsheet, a group chat and somebody's memory. Every
round ends with an IOU nobody tracks, and at the end of the night one person is doing arithmetic
on a napkin while everybody else says "I'll get you next time".

Tavern Tab puts the shared tab on-chain:

1. **Open a tab** — the caller becomes the host and the first member.
2. **Join** — everyone who is paying adds themselves. Up to 12 people; names are optional.
3. **Add a round** — whoever paid logs the amount and a note. The realm splits it evenly, to the ugnot.
4. **Settle** — the realm lists who pays whom, and each payer sends GNOT straight to the member they owe.
5. **Close** — when every balance is zero, the host closes the tab and it stays as a receipt.

No custodian, no IOU token, no admin key. The realm holds state, does the arithmetic and forwards
coins; the money only moves when a member signs a payment.

## What a tab looks like

![One open tab](docs/screenshots/02-tab-open.png)

Each tab page shows, for every member: what they paid, their share of the rounds, the net
settlements already made and their current position — plus the plain answer to "who pays whom"
with a **Pay** button that opens the function with the receiver already filled in.

| Screenshot | What it shows |
|---|---|
| [`03-settle-action.png`](docs/screenshots/03-settle-action.png) | The `Settle` action page: doc comment, prefilled arguments, `gnokey` command, Execute |
| [`04-source.png`](docs/screenshots/04-source.png) | `$source` view: documented and tested packages, imports, metadata |
| [`05-help.png`](docs/screenshots/05-help.png) | In-realm help with copy-paste commands |
| [`06-tab-closed.png`](docs/screenshots/06-tab-closed.png) | A closed tab: all square, kept as a receipt |

## Design

### Two on-chain components

```
gno.land/p/<addr>/tabkit   pure package — no state, no realm imports
gno.land/r/<addr>/taverntab/v3   realm — state, rendering, coin movement
```

**`tabkit`** is the arithmetic, isolated and testable:

- `Split(amount, n)` — splits to the ugnot, first `amount % n` parts carry one extra, so the parts
  always sum back to the exact amount.
- `NetBalances(members, rounds)` — nets each round's frozen shares against what each member paid.
- `ApplyPayments(nets, payments)` — folds settlements that already happened into the positions.
- `Settle(nets)` — greedy largest-debtor/largest-creditor matching, at most `n-1` transfers,
  deterministic tie-breaking.
- `FormatGNOT`, `Commas`, `ShortAddr` — the presentation helpers the realm uses.

**The realm** keeps state in an AVL tree (`id → *Tab`), exposes six crossing functions
(`OpenTab`, `JoinTab`, `SetName`, `AddRound`, `Settle`, `CloseTab`), emits an event per action and
renders everything as Markdown for gnoweb.

### Decisions worth calling out

**Shares are frozen when a round is added.** Re-splitting history when someone joins or leaves
would silently change what people already owe; instead a round carries its own `[]Share`, and a
late joiner simply does not inherit earlier bills.

**Money is push-only.** Gno has no `transferFrom`, so a realm cannot pull coins from a member's
account. `Settle` therefore takes the payment attached to the call (`-send`) and forwards it with
`banker.SendCoins(realmAddr, creditor, coins)`. The guard is the pair Gno's own guidance asks for:

```gno
if !cur.Previous().IsUserCall() {           // only a direct EOA call (maketx call)
    panic("settle with a direct user call (gnokey maketx call)")
}
...
sent := unsafe.OriginSend().AmountOf("ugnot")   // what actually landed here
if sent <= 0 { panic("attach the payment to the call with -send") }
if sent > owed { panic("...") }                 // never overpay, partial payments allowed
```

`IsUserCall` (not `IsUser`) rejects wrapper realms and `maketx run` scripts that could attach coins
elsewhere and then call in, which is exactly when `OriginSend` would be lying about receipt.

**The debt check comes from the ledger, not the caller.** `owedTo` recomputes the settlement
suggestions from state, so the amount the realm accepts is always what the tab says is owed — the
caller cannot choose how much to "pay off".

**Storage is bounded.** 12 members, 200 rounds, 60-character titles, 24-character names, 80-character
notes; every crossing function validates before writing, and the rendered page caps long histories
to the most recent 20 rounds and 10 payments.

**No owner, no pause, no upgrade path.** The host can only close a tab that is already square. A
realm cannot be redeployed at the same path in Gno, which is why the live deployment is `v3`:
`v1` was the first deploy, `v2` fixed the internal link base, `v3` fixes the package path printed
in the settle example. The README of the submitted build points at `v3`.

### State and events

```gno
type Tab struct {
    ID       uint64
    Title    string
    Host     address
    Opened   time.Time
    Closed   bool
    Members  []Member    // addr, display name, joined-at
    Rounds   []Round     // payer, amount, note, shares (frozen)
    Payments []Payment   // from, to, amount (already moved coins)
}
```

Events: `TabOpened`, `MemberJoined`, `RoundAdded`, `Settled`, `TabClosed` — each carries the tab id
and the addresses involved, so an indexer can rebuild a tab's history without replaying state.

## Tests

```
$ gno test ./...
ok      gno.land/p/g163.../tabkit        (10 tests)
ok      gno.land/r/g163.../taverntab/v3   (8 tests)
```

`tabkit` covers exact splits, remainder placement, frozen shares, netting, the two- and three-way
settle, balanced tabs, and GNOT formatting. The realm tests drive real crossing functions through
`testing.NewUserRealm` and cover:

| Test | What it pins down |
|---|---|
| `TestOpenTab` | id allocation, index and tab rendering |
| `TestJoinAndSplit` | an even split across two members and the settlement table |
| `TestLateJoinerDoesNotInheritOldRounds` | frozen shares when a third member joins mid-tab |
| `TestSettleMovesCoinsAndClearsDebt` | coins forwarded, payment recorded, tab goes square |
| `TestSettleRejectsOverpayment` | paying more than the ledger says is refused |
| `TestCloseNeedsEvenBalances` | a tab with open balances cannot be closed |
| `TestCloseOnlyWhenSquare` | the happy path: settle then close |
| `TestOnlyHostCanClose` | a guest cannot close the host's tab |

## Run it yourself

Requirements: the Gno toolchain (`gno`, `gnokey`, `gnodev`) — `curl -fsSL https://raw.githubusercontent.com/gnolang/gno/master/misc/install.sh | sh`.

```sh
git clone https://github.com/gyubinh001/tavern-tab
cd tavern-tab

gno test ./...          # 18 tests, no network needed
gno fmt ./... && gno lint ./...
```

Local chain with hot reload, then open http://localhost:8888:

```sh
gnodev .
```

Deploy to the testnet (needs a `g1…` address funded from https://faucet.gno.land):

```sh
gnokey maketx addpkg -pkgpath gno.land/p/<you>/tabkit   -pkgdir ./pkg/tabkit \
  -gas-fee 2000000ugnot -gas-wanted 800000000 -chainid onyx-1 \
  -remote https://rpc.onyx.testnets.gno.land:443 <key>

gnokey maketx addpkg -pkgpath gno.land/r/<you>/taverntab/v3 -pkgdir ./realm \
  -gas-fee 3000000ugnot -gas-wanted 1200000000 -chainid onyx-1 \
  -remote https://rpc.onyx.testnets.gno.land:443 <key>
```

The realm hardcodes its own path and link base (Gno packages cannot read their own path cheaply),
so change `RealmPath` and `LinkBase` in `realm/taverntab.gno` and `module` in `realm/gnomod.toml`
before deploying under your own namespace.

## Repository layout

```
pkg/tabkit/            pure Gno package + tests
realm/                 the realm (state, render, tests) + gnomod.toml
scripts/dryrun.sh      full flow against a throwaway gnodev chain
scripts/testnet-demo.sh  the transactions that produced the live demo data
docs/screenshots/      live-realm screenshots used in this README
docs/build_video.py    builds the demo video from those screenshots (edge-tts + ffmpeg)
docs/tavern-tab-demo.mp4  the demo video
.github/workflows/     gno test on every push
```

## Roadmap

- **Multi-token tabs** — settle in any coin the banker knows, not just `ugnot`.
- **Tab templates** — recurring crews (flatmates, band, trip) with a saved member set.
- **A settle-all helper** — one call that walks every suggested transfer from a payer's wallet
  (needs one `-send` per transfer today).
- **Indexer-friendly pagination** — query the realm's events instead of scanning state.

## License

MIT — see [LICENSE](LICENSE).

Built by **Gyubin Hwang** ([@gyubinh001](https://github.com/gyubinh001)) for the Gnome Tavern
Hackathon, December 2026.
