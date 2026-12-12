# Codex review fix round (2026-12-12)

Reviewer: Codex, read-only, findings 1-5 on the v7 entry (dev
+0.240872209 SOL, 488 fills / 94 coins, max drawdown 0.036290475,
stress-10 median -0.46 SOL, action_log_sha256
abb515dc04ebb66f328016f942aa4b93eca583a2755238b7ba2e561d4e8f980f).
Ship gate for this round: dev net PnL > 0 and stress-10 median
>= -0.50 SOL. No v7 constant changed; no strategy or sizing change.

Runner semantics checked in the vendored SDK before touching code:
`run()` calls `state.apply_batch(msg)` before `on_batch`
(`vendor/makefun_bot.py:447-448`), and `apply_batch` folds fills,
account, marks, then events in that order (`vendor/makefun_bot.py:217-253`).
So `on_batch` sees the fills of earlier orders and positions already
updated from the batch account (`vendor/makefun_bot.py:221-223`).

## Finding 1: metadata deleted at sell submit — ACCEPT

Evidence: `main.py:349` popped `metas[mint]` when the sell order was
appended. Orders the market refuses come back in a later batch's fills
with status "rejected" (`vendor/makefun_bot.py:29-31`), and the reject
list includes `token_complete`, `insufficient_tokens` and `after_end`
(`vendor/makefun_bot.py:65-77`). A rejected sell leaves the position
open with no metadata; the exit loop then recreates it as family
"flow" with entry slot = that batch (`main.py:303-305`), losing the
probe/launch exit rules, entry time and peaks.

Fix: metadata stays until a filled sell for a mint no longer in
`state.positions`; a rejected sell leaves metadata untouched, so the
next batch re-evaluates the same exit reason. Cooldown stamps on the
filled sell instead of at submit (COOLDOWN_SLOTS is 0, so timing is
unchanged in effect).

## Finding 2: entry limit and metadata advance at buy submit — ACCEPT

Evidence: `main.py:444-446` created metadata and incremented
`infos[mint].entries` at submit; `main.py:409-410` incremented pyramid
`adds`/`last_add_slot` at submit. Rejected buys are a normal fill
status (`vendor/makefun_bot.py:29-31`; the v7 dev run itself had
3 rejected orders), so a rejected buy consumed one of the
MAX_ENTRIES_PER_MINT = 2 entries and left metadata for a position that
never existed.

Fix: a per-mint intent record (entry / add / probe, submit slot) is
stored at submit and resolved when the fill arrives. `entries`
increments only on a filled entry buy; pyramid `adds` and
`last_add_slot` commit only on a filled add (last_add_slot keeps the
submit slot). A rejected entry/probe buy drops its metadata when no
position exists. One intent per mint is enough: the pending-mint guard
already blocks a second order on a mint with an order in flight.
Pyramid adds ship disabled (PYR_MAX_ADDS = 0), so that half changes
nothing until the tuner enables it.

## Finding 3: batch-end price recorded for every trade — ACCEPT

Evidence: `apply_batch` applies every event in the batch to
`state.curves` before `on_batch` runs (`vendor/makefun_bot.py:235-253`),
so the curve a mint shows inside `on_batch` holds the reserves of its
last event in the batch. `main.py:270` recorded `price_of(curve)` for
each TradeEvent, giving every trade of a mint in one batch that same
final price and erasing intra-batch highs from the tape. The dip
family reads its 900-slot high from that tape (`main.py:218-228`), so
dip drawdown was understated whenever the high and the fall landed in
one batch. Each TradeEvent carries its own reserves
(`vendor/makefun_bot.py:243-249` writes them onto the curve), so the
event-time price is available.

Fix: tape price comes from the event's own
`virtual_quote_reserves / virtual_token_reserves`. Nothing else in
the tape record changes.

## Finding 4: probe bypasses equity brake and exposure cap — ACCEPT

Evidence: fresh entries require `equity >= BRAKE_EQUITY_MILLI`
(`main.py:415`) and `exposure + amount <= MAX_EXPOSURE_MILLI`
(`main.py:433-434`); pyramid adds check both (`main.py:400-403`). The
probe block (`main.py:453-483`) checked neither, only free cash. The
stake is 0.012 SOL, but the brake exists to stop new risk in a
drawdown and the probe is new risk.

Fix: probe submission requires the same equity brake and exposure cap
as a fresh entry. Probe pacing, target choice and stake are unchanged.

## Finding 5: completed curves skipped with position open — REJECT

Evidence: a completed curve takes no more orders; they would be
rejected `token_complete` (`vendor/makefun_bot.py:120`), and
`max_buy_lamports` returns 0 for it (`vendor/makefun_bot.py:193-195`).
The harness closes those positions itself: client ids starting with
`_` are the harness's closes (`_complete_<n>`, `_flatten_<n>`,
`_writeoff_<n>`), reported as sell fills (`vendor/makefun_bot.py:35-37`).
There is no bot-side exit to attempt on a completed curve; skipping it
in the exit loop (`main.py:301`) and letting the harness close fill
clear the metadata (finding 1 fix) is the supported path. No code
change for this finding.

## Result

Grade-local dev (process driver, Python 3.13) on the fixed code:
net PnL +0.220268328 SOL, 488 fills over 94 coins, 244 round trips,
win rate 0.086065573, max drawdown 0.038108745, 3 rejected, 11
failed, guardrails met, action_log_sha256
a0730484ed8964c6da1b149441b1bc1269ca8e1a7cb46cf328761cbb8dc334dc,
L1 regrade reproduced byte for byte. Stress-10: median -0.40, p10
-0.45, p90 -0.19 SOL; 9 of 10 copies lost money; per-block net PnL
(SOL) blocks-01..10: -0.40, +0.06, -0.45, -0.40, -0.27, -0.26,
-0.40, -0.41, -0.19, -0.40. Gate passed (dev +0.220268328 > 0,
median -0.40 >= -0.50), so the fix ships; no revert. Against v7,
dev gave back 0.0206 SOL and the stress median improved 0.06 SOL.
