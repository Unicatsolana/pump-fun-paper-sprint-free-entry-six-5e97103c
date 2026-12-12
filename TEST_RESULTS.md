# Test results

## Strategy summary

Deterministic Python 3.13 bot (`main.py`, kit SDK vendored at
`vendor/makefun_bot.py` byte-for-byte). Parameters are named constants,
one per line, regex-replaceable by `tuner.py`.

Probation stakes go only where demand is already demonstrated at
scale, with a breadth guard on recent flow (distinct buyers, no
single wallet over 55% of window buy volume):

- **Surge probation**: real reserve 42-46 SOL within 550 slots of
  creation, at least 8 distinct buyers and positive net flow over the
  last 90 slots, latest trade a buy. Fixed 0.20 SOL stake, below the
  1%-of-reserve order cap.
- **Deep dip probation**: real reserve >= 34 SOL, price 32-47% below
  its 900-slot high, at least 3 buys among the last 6 trades with the
  last a buy and non-negative net flow. Fixed 0.20 SOL stake.
- **Launch**: age <= 3 slots, only the creator has bought, creator buy
  <= 2.5 SOL, real reserve 0.3-30 SOL. Stake min(0.05 SOL, cap); exit
  at +15% / -12% / 12 slots / creator sell.
- **Exits**: harvest at the completion door (real reserve >= 72 SOL,
  below graduation ~85), take-profit +95%, stop-loss -24%, trailing
  stop arming at +50% and trailing 35% off peak value, reserve-stop
  (reserve down 18% from its peak while underwater), flow-shock exit
  (net flow below -1.0 SOL over 45 slots while underwater), or a
  4000-slot time limit.
- **Coverage probe**: when fills lag a pace of 1 per 800 slots or
  distinct coins lag 1 per 4200 slots, round-trip 0.012 SOL on a
  liquid older coin (real reserve >= 3 SOL, age > 800 slots).
- Risk shell: at most 5 open positions (harness cap), at most 3
  entries per mint, total exposure cap 3.0 SOL of cost, new entries
  halt below 9.1 SOL equity, buy slippage tolerance 2000 bps, sell
  10000 bps.

Two mechanisms from the design brief are implemented but disabled by
constant because they lost on the dev window in every tested
configuration (full table in TUNING_RESULTS.md): broad-flow probation
entries (best strict variant -0.823 SOL vs +0.248 core-only) and
earned-pyramid adds (four configurations from -0.529 to -1.110 SOL;
averaging up after confirmation bought local tops in replay). Size is
therefore taken once, at probation.

## Grade-local (dev window, process driver, Python 3.13)

- status: finished
- net PnL: +0.211461467 SOL, return +0.0211
- 90% interval: -0.799 .. +1.260 SOL
- fills: 488 over 94 distinct coins, 244 round trips, win rate 0.098
- max drawdown: 0.0489
- guardrails: met (94 coins with a round trip >= 0.01 SOL, drawdown
  0.0489 <= 0.50)
- fees: 0.363 SOL curve + 0.052 SOL tx; at 2x fees net PnL -0.202 SOL
- 3 rejected, 11 failed txs
- top 3 coins made 38% of gains; without them net PnL is -0.38 SOL
- eligibility: ranked yes; prize no only for no_transcripts /
  cost_unpriced, which the worker's bundle step supplies

Determinism: two independent grade-local runs produced the identical
action_log_sha256
`15247c34178c92cb83a283397a6729c03262d67656f59e984805f9845c33fe56`,
and the grader's L1 regrade reproduced the run byte for byte.

The dev window is 24h, so 488 fills / 94 coins is a pace of ~122
fills and ~23 coins per 6h if the pace transfers to the unseen final
window. That transfer is not guaranteed; the probe pace is slot-based,
so a quiet final window still gets probe fills but fewer surge
runners.

## Stress (grade-local --stress 10)

10 block surrogates of the dev window: median -0.75 SOL, p10 -1.12,
p90 -0.24; 10 of 10 lost money; dev score above 10 of 10. Both grader
warnings fire. Honest read: this is a variance ticket with a positive
dev score, not a favourite — rebuilt windows lose a median 0.75 SOL,
and the dev score leans on this window's own coins. Stake was cut
from 0.30 (dev +0.338, stress median -1.06) to the shipped 0.20 to
bound that rebuilt-window loss; it does not remove it. Against the
build targets: dev net PnL > 0 yes, guardrails yes, fills 488 >= 150
yes, drawdown 0.0489 <= 0.35 yes, stress median not deeply negative
no (-0.75 SOL, all copies lost).

## Skill citations

- `skills/builder.md` v1.0, procedure 5 (trading/simulator:
  named-constant params, exact house evaluator, anti-overfit gates, a
  spike is not a winner): constants are one-per-line
  regex-replaceable, every variant was graded with kit grade-local
  itself, and stake was chosen on stress median rather than the dev
  peak (cap-sized stakes scored higher on dev and were rejected).
- `skills/builder.md` v1.0, procedure 4 (deterministic by
  construction, two runs byte-identical): no clock/random/network;
  two grade-local runs plus the L1 regrade produced identical action
  logs.
- `skills/builder.md` v1.0, known failure mode "overfit tuning"
  (plateau + stress gates or it does not ship): the pyramid and
  broad-flow mechanisms were dropped after losing across four and
  three configurations respectively, instead of being tuned to a
  dev-window spike.

## Template deviations

Starter kit `templates/trading-simulator/` v1.0: scaffold structure
(named constants, tuner, TEST_RESULTS shape) followed. Deviations:
(1) protocol adapter is the kit's vendored Python shim, not the
template's generic line protocol (harnesses differ, per template
checklist 1); (2) no house-mirror class — the shim's BotState already
mirrors account, positions, curves and pending orders in house
integers, and every order is gated on its caps/free-cash helpers;
(3) tuner ranks by penalised dev net PnL from grade-local rather than
split-window mean, because this kit's exact evaluator is grade-local
and its stress copies are the robustness check; (4) no oracle-ceiling
step — the replay universe is sampled chain data, not a fixed practice
series an oracle schedule could bound.

## Files

| file | bytes | in snapshot |
|---|---|---|
| `main.py` | 20295 | yes |
| `vendor/makefun_bot.py` | 21245 | yes (vendored kit SDK, byte-for-byte) |
| `README.md` | 3251 | yes (3 make.fun badges, referral ref=e576rhpe) |
| `LICENSE` | 1073 | yes (MIT) |
| `.makefun/owner.json` | 59 | yes |
| `TEST_RESULTS.md` | this file | yes |
| `TUNING_RESULTS.md` | 5068 | yes |
| `CODEX_LOG.md` | 5632 | yes |
| `tuner.py` | 6088 | no (local tuning only) |

No absolute paths, placeholders, or secrets in shipped files
(grep-verified). Usage rows still need attaching by the top-level
worker at bundle time.

## Fix round: stress gate (2026-12-12)

Worker gate: dev net PnL > 0 and stress-10 median >= -0.50 SOL.
Original shipped constants measured dev +0.211461467 SOL, 488 fills,
max drawdown 0.048898107, stress-10 median -0.75 SOL: gate failed on
stress. Seven constant-only variants were graded on dev; stress-10
then ran on v7 first and passed, so v3/v1 stress was not run.

| variant | change vs original | dev net SOL | fills | DD | stress-10 median |
|---|---|---|---|---|---|
| v1 | BRAKE_EQUITY_MILLI 9600 | +0.211461467 | 488 | 0.048898107 | not run |
| v2 | stake 150, brake 9500 | +0.129702120 | 488 | 0.037423086 | not run |
| v3 | stake 130 | +0.182058822 | 488 | 0.032269722 | not run |
| v4 | stake 150, tighter exits | -0.155560951 | 488 | 0.038578955 | not run |
| v5 | stake 150, SURGE_MIN_BUYERS 12, MAX_ENTRIES_PER_MINT 2, MAX_OPEN_SELF 3 | +0.240872209 | 488 | 0.036290475 | not run |
| v6 | stake 120, brake 9600 | +0.159119402 | 488 | 0.030169698 | not run |
| v7 (shipped) | v5 + BRAKE_EQUITY_MILLI 9600 | +0.240872209 | 488 | 0.036290475 | -0.46 SOL |

v7 stress-10 exact output: median -0.46, p10 -0.49, p90 -0.17 SOL;
10 of 10 copies lost money; dev score above 10 of 10. Per-block net
PnL (SOL): blocks-01 -0.47, blocks-02 -0.09, blocks-03 -0.49,
blocks-04 -0.46, blocks-05 -0.17, blocks-06 -0.27, blocks-07 -0.45,
blocks-08 -0.46, blocks-09 -0.19, blocks-10 -0.48. Gate: dev
+0.240872209 > 0 and median -0.46 >= -0.50, passed. Shipped constants:
SURGE_MIN_BUYERS = 12, SURGE_STAKE_MILLI = 150, DIP_STAKE_MILLI = 150,
MAX_ENTRIES_PER_MINT = 2, MAX_OPEN_SELF = 3, BRAKE_EQUITY_MILLI = 9600.
No logic changed. All 10 rebuilt copies still lost money; the gate
pass bounds the median rebuilt-window loss, it does not remove it.

## Fix round: Codex review (2026-12-12)

Codex review findings 1-4 accepted and fixed, finding 5 rejected with
SDK evidence; per-finding accept/reject and line citations in
CODEX_LOG.md. Fixes: position metadata clears on the filled sell, not
at submit; entry/pyramid counters commit on filled buys via a
per-mint intent record, rejected entry/probe buys drop orphan
metadata; tape price comes from each TradeEvent's own reserves
instead of the batch-end curve; the coverage probe now passes the
same equity brake and exposure cap as a fresh entry. Completed curves
stay skipped: the harness closes them itself (`_complete_` sell
fills) and orders on them reject `token_complete`. No v7 constant,
strategy rule or stake changed.

| entry | dev net SOL | fills / coins | DD | stress-10 median | action_log_sha256 |
|---|---|---|---|---|---|
| v7 (before fix) | +0.240872209 | 488 / 94 | 0.036290475 | -0.46 SOL | abb515dc04ebb66f328016f942aa4b93eca583a2755238b7ba2e561d4e8f980f |
| Codex fix (shipped) | +0.220268328 | 488 / 94 | 0.038108745 | -0.40 SOL | a0730484ed8964c6da1b149441b1bc1269ca8e1a7cb46cf328761cbb8dc334dc |

Fixed-code grade-local (dev, process driver, Python 3.13): status
finished, net PnL +0.220268328 SOL, return 0.022026832, 90% interval
-0.510977320 .. 0.994965643 SOL, 488 fills over 94 coins, 244 round
trips, win rate 0.086065573, max drawdown 0.038108745, 3 rejected,
11 failed, guardrails met, L1 regrade reproduced byte for byte.
Stress-10 exact output: median -0.40, p10 -0.45, p90 -0.19 SOL;
9 of 10 copies lost money; dev score above 10 of 10. Per-block net
PnL (SOL): blocks-01 -0.40, blocks-02 +0.06, blocks-03 -0.45,
blocks-04 -0.40, blocks-05 -0.27, blocks-06 -0.26, blocks-07 -0.40,
blocks-08 -0.41, blocks-09 -0.19, blocks-10 -0.40. Gate: dev
+0.220268328 > 0 and median -0.40 >= -0.50, passed, so the fix ships.
Dev gave back 0.0206 SOL against v7 and the stress median improved
0.06 SOL; 9 of 10 rebuilt copies still lost money.
