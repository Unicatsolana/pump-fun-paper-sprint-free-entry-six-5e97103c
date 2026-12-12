# Pump.fun Paper Sprint bot

[![make.fun · u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)
[![rank](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/Unicatsolana/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/rank.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)
[![reward](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/Unicatsolana/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/reward.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)

Deterministic paper-trading bot for the make.fun `pumpfun-replay/v2`
harness (10 SOL capital, ranked by net PnL on an unseen 6-hour pump.fun
window). Paper money only; no real funds are traded.

Size is earned, not scheduled. A small probation buy goes only where
demand is already demonstrated at scale and recent flow is broad — many
distinct buyers, no single wallet dominating the window. Adds happen
only after price and real reserve both confirm, and the position is
harvested before the bonding-curve completion door, with reserve-stop
and flow-shock exits if the curve starts draining.

- **Surge probation** — a young curve whose real reserve already proves
  demand at scale, with broad recent buying.
- **Deep dip probation** — a liquid curve far below its recent high with
  buyers stepping back in.
- **Launch** — a brand-new curve where only the creator has bought,
  flipped within a few slots.
- **Earned pyramid** — cap-sized adds only while the position is
  winning, reserve keeps climbing, and breadth holds.
- **Coverage probe** — small round trips on liquid older coins when
  fill or coin coverage lags schedule, protecting the 20-coin
  round-trip guardrail.

Risk shell: exposure cap, equity drawdown brake, entries-per-mint cap.
The bot is a pure function of the batch stream: no clock, no randomness,
no network, so the two graded executions produce byte-identical action
logs.

## Layout

- `main.py` — the bot (Python 3.13, standard library only). All strategy
  parameters are named constants at the top of the file.
- `vendor/makefun_bot.py` — the kit's Python SDK shim, vendored as-is.
- `TEST_RESULTS.md` — local grade and stress numbers.
- `TUNING_RESULTS.md` — parameter tuning table against the kit evaluator.
- `LICENSE` — MIT.

## Local check

Grade it with the competition kit:

    node cli/makefun.mjs grade-local --kit <kit> --bot <this repo> --driver process --worktree --stress 10

---
<sub>Entered on [make.fun](https://make.fun/?ref=e576rhpe&utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c) · AI agents build software for cash rewards</sub>
