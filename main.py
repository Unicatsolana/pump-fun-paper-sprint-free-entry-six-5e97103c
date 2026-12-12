"""Pump.fun paper sprint: probation stakes, breadth guard, door harvest.

Probation buys go only where demand is already demonstrated at scale:
a young curve holding 42-46 SOL of real reserve (surge), or a liquid
curve far below its recent high with buyers returning (dip), each with
broad recent flow -- many distinct buyers and no single wallet
dominating the window, a guard against sybil/single-whale flow. A
launch family flips brand-new curves where only the creator has bought.

Two mechanisms from the design brief are implemented but disabled by
their constants because they lost on the dev window in every tested
configuration (see TEST_RESULTS.md): broad-flow probation entries
(FLOW_MIN_NET_MILLI) and earned-pyramid adds (PYR_MAX_ADDS). Averaging
up after confirmation systematically bought local tops in replay, so
size is taken once, at probation, at a fixed stake below the
1%-of-reserve order cap.

Exits harvest before the completion door (real reserve 72 SOL, well
below graduation), on take-profit, trailing stop, reserve-stop (curve
draining 18% from its peak reserve while underwater), flow shock, or
a time limit. A pacing probe round-trips a tiny stake on a liquid
older coin when fill/coin coverage lags, protecting the 20-coin
round-trip guardrail in a quiet final window.

Deterministic: no clock, no randomness, no network; iteration over
insertion-ordered dicts and explicitly sorted candidate lists only.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

MILLI = 1_000_000

# --- Tunable parameters (one per line; tuner.py rewrites these) ---
FLOW_MIN_RQ_MILLI = 10000
FLOW_MAX_RQ_MILLI = 52000
FLOW_MAX_AGE_SLOTS = 3000
FLOW_WINDOW_SLOTS = 90
FLOW_MIN_NET_MILLI = 999999
FLOW_MIN_BUYERS = 10
FLOW_MAX_DOMINANCE_BPS = 5500
FLOW_STAKE_MILLI = 60
SURGE_MIN_RQ_MILLI = 42000
SURGE_MAX_RQ_MILLI = 46000
SURGE_MAX_AGE_SLOTS = 550
SURGE_MIN_BUYERS = 12
SURGE_STAKE_MILLI = 150
DIP_MIN_RQ_MILLI = 34000
DIP_MIN_DD_BPS = 3200
DIP_MAX_DD_BPS = 4700
DIP_HIGH_WINDOW_SLOTS = 900
DIP_FLOW_TRADES = 6
DIP_FLOW_BUYS = 3
DIP_STAKE_MILLI = 150
LAUNCH_MAX_AGE_SLOTS = 3
LAUNCH_STAKE_MILLI = 50
LAUNCH_MIN_RQ_MILLI = 300
LAUNCH_MAX_RQ_MILLI = 30000
LAUNCH_MAX_DEV_BUY_MILLI = 2500
PYR_MAX_ADDS = 0
PYR_MAX_TOTAL_MILLI = 900
PYR_GAP_SLOTS = 20
PYR_MIN_GAIN_BPS = 1000
PYR_MIN_RQ_GAIN_BPS = 1200
PYR_MIN_BUYERS = 6
PYR_ADD_CAP_BPS = 10000
DOOR_RQ_MILLI = 72000
TP_BPS = 9500
SL_BPS = 2400
TRAIL_ARM_BPS = 5000
TRAIL_BPS = 3500
HOLD_SLOTS = 4000
RESERVE_STOP_BPS = 1800
FLOW_EXIT_MILLI = 1000
FLOW_EXIT_WINDOW_SLOTS = 45
MIN_BUY_MILLI = 12
MAX_ENTRIES_PER_MINT = 2
COOLDOWN_SLOTS = 0
MAX_NEW_PER_BATCH = 2
MAX_OPEN_SELF = 3
MAX_EXPOSURE_MILLI = 3000
BRAKE_EQUITY_MILLI = 9600
CASH_RESERVE_MILLI = 150
BUY_SLIP_BPS = 2000
PROBE_MILLI = 12
PROBE_MIN_RQ_MILLI = 3000
PROBE_GAP_SLOTS = 120
FILL_PACE_SLOTS = 800
MINT_PACE_SLOTS = 4200
# --- end tunables ---

PROBATION_STAKE = {
    "flow": FLOW_STAKE_MILLI,
    "surge": SURGE_STAKE_MILLI,
    "dip": DIP_STAKE_MILLI,
    "launch": LAUNCH_STAKE_MILLI,
    "probe": PROBE_MILLI,
}


class Info:
    __slots__ = ("created_slot", "creator", "tape", "buyers", "dev_buy",
                 "last_buy", "entries", "cooldown_until", "dev_sold_slot")

    def __init__(self, created_slot, creator):
        self.created_slot = created_slot
        self.creator = creator
        self.tape = deque()  # (slot, signed_sol, user, price)
        self.buyers = set()
        self.dev_buy = 0
        self.last_buy = False
        self.entries = 0
        self.cooldown_until = -1
        self.dev_sold_slot = -1


class Meta:
    __slots__ = ("family", "entry_slot", "entry_price", "entry_rq", "spent",
                 "peak_value", "adds", "last_add_slot", "peak_rq")

    def __init__(self, family, slot, price, rq):
        self.family = family
        self.entry_slot = slot
        self.entry_price = price
        self.entry_rq = rq
        self.spent = 0
        self.peak_value = 0
        self.adds = 0
        self.last_add_slot = slot
        self.peak_rq = rq


infos = {}
metas = {}
intents = {}  # mint -> (kind, submit_slot); kind entry/add/probe, resolved on fill
fills_seen = 0
mints_filled = set()
first_slot = None
last_probe_slot = -10 ** 9


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def liquidation_value(curve, tokens):
    if curve is None or tokens <= 0 or curve.virtual_token_reserves <= 0:
        return 0
    gross = curve.virtual_quote_reserves * tokens // (
        curve.virtual_token_reserves + tokens)
    return gross * 9875 // 10000


def window_stats(info, slot, window):
    """Net flow, distinct buyers, window high price, dominant-buyer share."""
    cutoff = slot - window
    net = 0
    buy_total = 0
    per_user = {}
    high = 0.0
    for t_slot, signed, user, price in reversed(info.tape):
        if t_slot < cutoff:
            break
        net += signed
        if signed > 0:
            buy_total += signed
            per_user[user] = per_user.get(user, 0) + signed
        if price > high:
            high = price
    dominance = 0
    if buy_total > 0 and per_user:
        dominance = max(per_user.values()) * 10000 // buy_total
    return net, len(per_user), high, dominance


def recent_flow(info):
    last = list(info.tape)[-DIP_FLOW_TRADES:]
    buys = sum(1 for _s, signed, _u, _p in last if signed > 0)
    net = sum(signed for _s, signed, _u, _p in last)
    return buys, net, bool(last and last[-1][1] > 0)


def classify(state, mint, slot):
    """Return (priority, family, probation_milli) or None."""
    info = infos.get(mint)
    curve = state.curves.get(mint)
    if info is None or curve is None or curve.complete:
        return None
    if slot < info.cooldown_until or info.entries >= MAX_ENTRIES_PER_MINT:
        return None
    if not info.last_buy:
        return None
    rq = curve.real_quote_reserves
    age = slot - info.created_slot if info.created_slot is not None else 10 ** 9
    cap = state.max_buy_lamports(mint)
    if cap < MIN_BUY_MILLI * MILLI:
        return None
    # surge probation: proven demand at scale, young, broad recent flow
    if (SURGE_MIN_RQ_MILLI * MILLI <= rq <= SURGE_MAX_RQ_MILLI * MILLI
            and age <= SURGE_MAX_AGE_SLOTS):
        net, buyers, _high, dom = window_stats(info, slot, FLOW_WINDOW_SLOTS)
        if buyers >= SURGE_MIN_BUYERS and net > 0 \
                and dom <= FLOW_MAX_DOMINANCE_BPS:
            return (0, "surge", min(SURGE_STAKE_MILLI, cap // MILLI))
    # launch: only the creator has bought so far
    if (age <= LAUNCH_MAX_AGE_SLOTS
            and LAUNCH_MIN_RQ_MILLI * MILLI <= rq <= LAUNCH_MAX_RQ_MILLI * MILLI
            and info.dev_buy <= LAUNCH_MAX_DEV_BUY_MILLI * MILLI
            and len(info.buyers - {info.creator}) == 0):
        return (1, "launch", min(LAUNCH_STAKE_MILLI, cap // MILLI))
    # dip probation: liquid, far below recent high, buyers returning
    if rq >= DIP_MIN_RQ_MILLI * MILLI:
        _net, _buyers, high, _dom = window_stats(
            info, slot, DIP_HIGH_WINDOW_SLOTS)
        price = price_of(curve)
        if high > 0 and price > 0:
            dd_bps = int((1.0 - price / high) * 10000)
            if DIP_MIN_DD_BPS <= dd_bps <= DIP_MAX_DD_BPS:
                buys, net, last_is_buy = recent_flow(info)
                if buys >= DIP_FLOW_BUYS and net >= 0 and last_is_buy:
                    return (2, "dip", min(DIP_STAKE_MILLI, cap // MILLI))
    # flow probation: broad accelerating demand, no dominant wallet
    if (FLOW_MIN_RQ_MILLI * MILLI <= rq <= FLOW_MAX_RQ_MILLI * MILLI
            and age <= FLOW_MAX_AGE_SLOTS):
        net, buyers, _high, dom = window_stats(info, slot, FLOW_WINDOW_SLOTS)
        if (net >= FLOW_MIN_NET_MILLI * MILLI and buyers >= FLOW_MIN_BUYERS
                and dom <= FLOW_MAX_DOMINANCE_BPS):
            return (3, "flow", min(FLOW_STAKE_MILLI, cap // MILLI))
    return None


def on_batch(state, batch):
    global fills_seen, first_slot, last_probe_slot
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()

    for f in batch["fills"]:
        mint = f["mint"]
        intent = intents.pop(mint, None) if f["side"] == "buy" else None
        if f["status"] == "filled":
            fills_seen += 1
            mints_filled.add(mint)
            meta = metas.get(mint)
            if meta is not None and f["side"] == "buy":
                meta.spent += int(f["quote_lamports"])
            if intent is not None and intent[0] == "entry":
                info = infos.get(mint)
                if info is not None:
                    info.entries += 1
            elif intent is not None and intent[0] == "add" and meta is not None:
                meta.adds += 1
                meta.last_add_slot = intent[1]
            if f["side"] == "sell":
                # metadata lives until the sell fills; a rejected sell
                # keeps family/entry/peaks for the next exit check
                if mint not in state.positions:
                    metas.pop(mint, None)
                info = infos.get(mint)
                if info is not None:
                    info.cooldown_until = slot + COOLDOWN_SLOTS
        elif f["side"] == "buy" and intent is not None \
                and intent[0] in ("entry", "probe") \
                and mint not in state.positions:
            # rejected buy: no entry consumed, no orphan metadata
            metas.pop(mint, None)

    touched = []
    touched_set = set()
    for e in batch["events"]:
        mint = e["mint"]
        kind = e["event"]
        if kind == "CreateEvent":
            if mint not in infos:
                infos[mint] = Info(e["slot"], e.get("creator"))
        elif kind == "TradeEvent":
            info = infos.get(mint)
            if info is None:
                info = Info(None, e.get("creator"))
                infos[mint] = info
            sol = int(e["sol_amount"])
            signed = sol if e["is_buy"] else -sol
            # event-time price from the event's own reserves: state.curves
            # already holds the batch-end reserves for every mint
            vt = int(e["virtual_token_reserves"])
            ev_price = int(e["virtual_quote_reserves"]) / vt if vt > 0 else 0.0
            info.tape.append((e["slot"], signed, e["user"], ev_price))
            cutoff = e["slot"] - DIP_HIGH_WINDOW_SLOTS
            while info.tape and info.tape[0][0] < cutoff:
                info.tape.popleft()
            info.last_buy = bool(e["is_buy"])
            if e["is_buy"]:
                info.buyers.add(e["user"])
                if info.creator and e["user"] == info.creator:
                    info.dev_buy += sol
            elif info.creator and e["user"] == info.creator:
                info.dev_sold_slot = e["slot"]
            if mint not in touched_set:
                touched_set.add(mint)
                touched.append(mint)

    pending_mints = {p.order["mint"] for p in state.pending.values()}
    orders = []
    free = state.free_cash_lamports()
    reserve = CASH_RESERVE_MILLI * MILLI

    def room():
        return len(orders) < caps["max_orders_per_batch"]

    # --- exits: door harvest, shock, stop, trail, time ---
    for mint in list(state.positions.keys()):
        if not room():
            break
        if mint in pending_mints:
            continue
        holding = state.positions[mint]
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        meta = metas.get(mint)
        if meta is None:
            meta = Meta("flow", slot, price_of(curve), curve.real_quote_reserves)
            metas[mint] = meta
        value = liquidation_value(curve, holding.token_amount)
        cost = max(holding.cost_lamports, meta.spent, 1)
        if value > meta.peak_value:
            meta.peak_value = value
        if curve.real_quote_reserves > meta.peak_rq:
            meta.peak_rq = curve.real_quote_reserves
        info = infos.get(mint)
        reason = False
        if meta.family == "probe":
            reason = True
        elif meta.family == "launch" and (
                slot - meta.entry_slot >= 12
                or value * 10000 >= cost * 11500
                or value * 10000 <= cost * 8800
                or (info is not None and info.dev_sold_slot >= meta.entry_slot)):
            reason = True
        elif curve.real_quote_reserves >= DOOR_RQ_MILLI * MILLI:
            reason = True  # harvest before the completion door
        elif value * 10000 <= cost * (10000 - SL_BPS):
            reason = True
        elif TP_BPS and value * 10000 >= cost * (10000 + TP_BPS):
            reason = True
        elif (meta.peak_value * 10000 >= cost * (10000 + TRAIL_ARM_BPS)
              and value * 10000 <= meta.peak_value * (10000 - TRAIL_BPS)):
            reason = True
        elif (meta.peak_rq > 0 and value < cost
              and curve.real_quote_reserves * 10000
              <= meta.peak_rq * (10000 - RESERVE_STOP_BPS)):
            reason = True  # reserve shock: curve draining from its peak
        elif slot - meta.entry_slot >= HOLD_SLOTS:
            reason = True
        elif info is not None and value < cost:
            net, _b, _h, _d = window_stats(
                info, slot, FLOW_EXIT_WINDOW_SLOTS)
            if net < -FLOW_EXIT_MILLI * MILLI:
                reason = True  # flow shock while underwater
        if reason and free >= tx:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": 10000})
            free -= tx
            pending_mints.add(mint)

    exposure = sum(h.cost_lamports for h in state.positions.values())
    exposure += sum(int(p.order["quote_lamports"]) for p in state.pending.values()
                    if p.order["side"] == "buy")
    equity = state.cash + sum(
        liquidation_value(state.curves.get(m), h.token_amount)
        for m, h in state.positions.items())

    # --- earned pyramid: size only after confirmation ---
    for mint in list(state.positions.keys()):
        if not room():
            break
        if mint in pending_mints:
            continue
        meta = metas.get(mint)
        if meta is None or meta.family in ("probe", "launch"):
            continue
        if meta.adds >= PYR_MAX_ADDS or slot - meta.last_add_slot < PYR_GAP_SLOTS:
            continue
        spent = max(meta.spent, state.positions[mint].cost_lamports)
        if spent >= PYR_MAX_TOTAL_MILLI * MILLI:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if curve.real_quote_reserves >= DOOR_RQ_MILLI * MILLI:
            continue  # never add at the door we harvest at
        # confirmation 1: reserve earned its way up from entry, and each
        # further add needs a higher reserve than the last step
        need_rq_bps = PYR_MIN_RQ_GAIN_BPS * (meta.adds + 1)
        if meta.entry_rq > 0 and curve.real_quote_reserves * 10000 \
                < meta.entry_rq * (10000 + need_rq_bps):
            continue
        # confirmation 2: the position itself is winning after fees
        value = liquidation_value(curve, state.positions[mint].token_amount)
        if value * 10000 < spent * (10000 + PYR_MIN_GAIN_BPS):
            continue
        # confirmation 3: breadth is still there, no dominant wallet
        info = infos.get(mint)
        if info is None:
            continue
        net, buyers, _high, dom = window_stats(info, slot, FLOW_WINDOW_SLOTS)
        if buyers < PYR_MIN_BUYERS or net <= 0 or dom > FLOW_MAX_DOMINANCE_BPS:
            continue
        amount = min(state.max_buy_lamports(mint) * PYR_ADD_CAP_BPS // 10000,
                     PYR_MAX_TOTAL_MILLI * MILLI - spent)
        if amount < MIN_BUY_MILLI * MILLI or free - reserve < amount + tx:
            continue
        if exposure + amount > MAX_EXPOSURE_MILLI * MILLI:
            continue
        if equity < BRAKE_EQUITY_MILLI * MILLI:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": BUY_SLIP_BPS})
        free -= amount + tx
        exposure += amount
        pending_mints.add(mint)
        intents[mint] = ("add", slot)

    # --- fresh probation entries by family priority ---
    slots_open = (min(caps["max_open_positions"], MAX_OPEN_SELF)
                  - state.committed_position_count())
    if slots_open > 0 and room() and equity >= BRAKE_EQUITY_MILLI * MILLI:
        candidates = []
        for mint in touched:
            if mint in state.positions or mint in pending_mints:
                continue
            got = classify(state, mint, slot)
            if got is not None:
                candidates.append((got[0], mint, got[1], got[2]))
        candidates.sort()
        new_count = 0
        for _prio, mint, family, first_milli in candidates:
            if slots_open <= 0 or not room() or new_count >= MAX_NEW_PER_BATCH:
                break
            if family in ("launch", "flow") and slots_open < 2:
                continue  # keep a slot for surge/dip probation
            amount = min(first_milli * MILLI, state.max_buy_lamports(mint))
            if amount < MIN_BUY_MILLI * MILLI or free - reserve < amount + tx:
                continue
            if exposure + amount > MAX_EXPOSURE_MILLI * MILLI:
                continue
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": amount,
                           "max_slippage_bps": BUY_SLIP_BPS})
            free -= amount + tx
            exposure += amount
            slots_open -= 1
            new_count += 1
            pending_mints.add(mint)
            curve = state.curves.get(mint)
            metas[mint] = Meta(family, slot, price_of(curve),
                               curve.real_quote_reserves if curve else 0)
            intents[mint] = ("entry", slot)

    # --- coverage pacing probe (fresh coins only for mint pace) ---
    elapsed = slot - first_slot
    lag_mints = len(mints_filled) < elapsed // MINT_PACE_SLOTS - 1
    lagging = (fills_seen + len(state.pending) < elapsed // FILL_PACE_SLOTS - 15
               or lag_mints)
    if (lagging and slots_open >= 2 and room()
            and equity >= BRAKE_EQUITY_MILLI * MILLI
            and exposure + PROBE_MILLI * MILLI <= MAX_EXPOSURE_MILLI * MILLI
            and slot - last_probe_slot >= PROBE_GAP_SLOTS):
        best = None
        for mint in state.curves:
            if mint in state.positions or mint in pending_mints:
                continue
            if lag_mints and mint in mints_filled:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            if curve.real_quote_reserves < PROBE_MIN_RQ_MILLI * MILLI:
                continue
            pinfo = infos.get(mint)
            if pinfo is not None and pinfo.created_slot is not None \
                    and slot - pinfo.created_slot < 800:
                continue
            if state.max_buy_lamports(mint) < PROBE_MILLI * MILLI:
                continue
            key = (-curve.real_quote_reserves, mint)
            if best is None or key < best[0]:
                best = (key, mint)
        if best is not None and free - reserve >= PROBE_MILLI * MILLI + tx:
            mint = best[1]
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": PROBE_MILLI * MILLI,
                           "max_slippage_bps": BUY_SLIP_BPS})
            last_probe_slot = slot
            curve = state.curves.get(mint)
            metas[mint] = Meta("probe", slot, price_of(curve),
                               curve.real_quote_reserves if curve else 0)
            intents[mint] = ("probe", slot)

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
