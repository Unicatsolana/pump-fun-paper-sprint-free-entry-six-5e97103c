# Tuning results

Evaluator: kit grade-local (dev window, process driver, Python 3.13).
`tuner.py` grids the named constants in `main.py` against that exact
evaluator; the variants below were graded the same way during the
build. Dev score is fitted to this window and is not evidence of
final-window edge; the grid stayed coarse and the shipped constants
were chosen for stress behaviour, not the dev peak.

## Mechanism attribution (dev window)

| variant | net SOL | fills | mints | DD | win |
|---|---|---|---|---|---|
| first build: flow probation + pyramid + tight exits | -1.691 | 881 | 94 | 0.190 | 0.028 |
| flow probation disabled | -1.566 | 880 | 94 | 0.169 | 0.030 |
| pyramid disabled | -1.291 | 1074 | 281 | 0.152 | 0.181 |
| surge/dip/launch core only (stake 0.15) | +0.248 | 488 | 94 | 0.045 | 0.098 |
| core + strict flow probation (0.03 stake) | -0.823 | 544 | 132 | 0.083 | 0.136 |
| core + pyramid, strict confirmation | -1.110 | 489 | 94 | 0.146 | 0.021 |
| core + pyramid, small adds | -0.892 | 484 | 93 | 0.091 | 0.038 |
| probation 0.06 -> pyramid to 0.15 | -0.529 | 487 | 94 | 0.067 | 0.073 |
| probation 0.10 -> pyramid to 0.30 | -1.082 | 488 | 94 | 0.109 | 0.055 |

Broad-flow probation and earned-pyramid adds lost in every tested
configuration, so both ship disabled by constant
(`FLOW_MIN_NET_MILLI = 999999`, `PYR_MAX_ADDS = 0`); the code paths
remain for the tuner grid.

## Core parameter variants (dev window)

| variant | net SOL | fills | mints | DD | win |
|---|---|---|---|---|---|
| stake 0.15 surge/dip | +0.248 | 488 | 94 | 0.045 | 0.098 |
| stake 0.25 | +0.473 | 488 | 94 | 0.071 | 0.098 |
| stake 0.35 | +0.777 | 488 | 94 | 0.096 | 0.098 |
| stake 0.45 (cap-bound) | +0.926 | 488 | 94 | 0.113 | 0.098 |
| surge band 38-52 SOL, age 700 | +0.087 | 488 | 94 | 0.063 | 0.107 |
| door harvest at 72 SOL reserve | +0.154 | 488 | 94 | 0.045 | 0.098 |
| door harvest at 80 SOL reserve | +0.248 | 488 | 94 | 0.045 | 0.098 |
| reserve-stop 18% (stake 0.25) | +0.375 | 488 | 94 | 0.060 | 0.102 |
| flow-shock exit 0.5 SOL (stake 0.25) | +0.403 | 488 | 94 | 0.075 | 0.094 |
| looser exits (TP 120%, trail arm 40%) | -0.944 | 483 | 93 | 0.108 | 0.070 |
| stake 0.15 + door 72 + reserve-stop | +0.096 | 488 | 94 | 0.038 | 0.102 |
| stake 0.20 + door 72 + reserve-stop | +0.164 | 488 | 94 | 0.049 | 0.102 |
| stake 0.15, max 3 entries/mint, no door/stop | +0.283 | 488 | 94 | 0.044 | 0.094 |

Stake scales dev PnL and stress loss together: stake 0.30 with door
harvest and reserve-stop measured dev +0.338 SOL but stress-10 median
-1.06 SOL (10/10 copies lost). The shipped stake 0.20 with max 3
entries per mint, door harvest at 72 SOL and reserve-stop 18% is the
compromise between dev score and rebuilt-window loss; its exact
dev/stress numbers are in TEST_RESULTS.md.

## Fix round: stress gate (2026-12-12)

Original constants: dev +0.211461467 SOL, stress-10 median -0.75 SOL,
worker gate (dev > 0, stress median >= -0.50) failed. Constant-only
variants graded on dev (488 fills each):

| variant | change vs original | dev net SOL | DD | stress-10 median |
|---|---|---|---|---|
| v1 | BRAKE_EQUITY_MILLI 9600 | +0.211461467 | 0.048898107 | not run |
| v2 | stake 150, brake 9500 | +0.129702120 | 0.037423086 | not run |
| v3 | stake 130 | +0.182058822 | 0.032269722 | not run |
| v4 | stake 150, tighter exits | -0.155560951 | 0.038578955 | not run |
| v5 | stake 150, SURGE_MIN_BUYERS 12, MAX_ENTRIES_PER_MINT 2, MAX_OPEN_SELF 3 | +0.240872209 | 0.036290475 | not run |
| v6 | stake 120, brake 9600 | +0.159119402 | 0.030169698 | not run |
| v7 (shipped) | v5 + BRAKE_EQUITY_MILLI 9600 | +0.240872209 | 0.036290475 | -0.46 SOL |

v7 stress-10: median -0.46, p10 -0.49, p90 -0.17 SOL; 10 of 10
copies lost money; dev score above 10 of 10. Per-block net PnL
(SOL): -0.47, -0.09, -0.49, -0.46, -0.17, -0.27, -0.45, -0.46,
-0.19, -0.48 (blocks-01..10). v7 passed the gate first, so v3/v1
stress was not run. Shipped: SURGE_MIN_BUYERS = 12,
SURGE_STAKE_MILLI = 150, DIP_STAKE_MILLI = 150,
MAX_ENTRIES_PER_MINT = 2, MAX_OPEN_SELF = 3,
BRAKE_EQUITY_MILLI = 9600.

## Fix round: Codex review (2026-12-12)

No constant changed in this round; the four accepted Codex fixes are
execution-state corrections (metadata/counters commit on fills,
event-time tape price, probe under the equity brake and exposure
cap), finding 5 rejected on SDK evidence. Detail in CODEX_LOG.md.

| entry | dev net SOL | fills / coins | DD | stress-10 median |
|---|---|---|---|---|
| v7 (before fix) | +0.240872209 | 488 / 94 | 0.036290475 | -0.46 SOL |
| Codex fix (shipped) | +0.220268328 | 488 / 94 | 0.038108745 | -0.40 SOL |

Stress-10 per-block net PnL (SOL), blocks-01..10: -0.40, +0.06,
-0.45, -0.40, -0.27, -0.26, -0.40, -0.41, -0.19, -0.40; p10 -0.45,
p90 -0.19; 9 of 10 copies lost money. Gate (dev > 0, stress median
>= -0.50) passed at +0.220268328 / -0.40, so the fix ships with the
v7 constants untouched: SURGE_MIN_BUYERS = 12, SURGE_STAKE_MILLI = 150,
DIP_STAKE_MILLI = 150, MAX_ENTRIES_PER_MINT = 2, MAX_OPEN_SELF = 3,
BRAKE_EQUITY_MILLI = 9600.
