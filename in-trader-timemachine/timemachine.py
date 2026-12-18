#!/usr/bin/env python3
"""Time Machine for in-trader-timemachine (NSE/BSE).
Replays the rest of the IST session 10,000 times from the stock's own
recent 5-minute bars (time-of-day matched) plus every historical session
where the same ORB rule fired. Standard library only. Never places orders.

    python timemachine.py run --write
    python timemachine.py run --offline fixtures/RELIANCE_60d.json --seed 19
"""

import argparse
import datetime
import gzip
import json
import os
import random
import sys
import urllib.parse
import urllib.request

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=60d&interval=5m"


def fetch_bars(symbol, offline=None):
    if offline:
        with open(offline, encoding="utf-8") as fh:
            raw = json.load(fh)
    else:
        url = YAHOO_CHART.format(symbol=urllib.parse.quote(symbol))
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            raw = json.loads(data.decode("utf-8", errors="replace"))
    res = raw.get("chart", {}).get("result")
    if not res:
        return []
    r0 = res[0]
    ts = r0.get("timestamp") or []
    q = (r0.get("indicators", {}).get("quote") or [{}])[0]
    o, h, l, c = q.get("open") or [], q.get("high") or [], q.get("low") or [], q.get("close") or []
    bars = []
    for i, t in enumerate(ts):
        if i >= len(c) or c[i] is None:
            continue
        dt = datetime.datetime.fromtimestamp(t, tz=datetime.timezone.utc).astimezone(IST)
        bars.append({
            "dt": dt,
            "o": float(o[i] if i < len(o) and o[i] is not None else c[i]),
            "h": float(h[i] if i < len(h) and h[i] is not None else c[i]),
            "l": float(l[i] if i < len(l) and l[i] is not None else c[i]),
            "c": float(c[i]),
        })
    return bars


def group_sessions(bars, exclude_date=None):
    by_day = {}
    for b in bars:
        d = b["dt"].date()
        if exclude_date and d == exclude_date:
            continue
        by_day.setdefault(d, []).append(b)
    # Keep normal full NSE sessions (>= 60 five-minute bars; filters out Muhurat 1h sessions)
    return {d: sorted(bs, key=lambda x: x["dt"]) for d, bs in by_day.items() if len(bs) >= 60}


def build_tod_pool(sessions, entry_time_str, flat_by_str):
    eh, em = map(int, entry_time_str.split(":"))
    fh, fm = map(int, flat_by_str.split(":"))
    entry_t = datetime.time(eh, em)
    flat_t = datetime.time(fh, fm)

    slots = []
    cur = datetime.datetime(2026, 1, 1, eh, em) + datetime.timedelta(minutes=5)
    end = datetime.datetime(2026, 1, 1, fh, fm)
    while cur <= end:
        slots.append(cur.strftime("%H:%M"))
        cur += datetime.timedelta(minutes=5)

    pool = {s: [] for s in slots}
    for _, bs in sessions.items():
        for i in range(1, len(bs)):
            t_str = bs[i]["dt"].strftime("%H:%M")
            if t_str in pool and bs[i - 1]["c"] > 0:
                ret = (bs[i]["c"] - bs[i - 1]["c"]) / bs[i - 1]["c"]
                hi_r = (bs[i]["h"] - bs[i - 1]["c"]) / bs[i - 1]["c"]
                lo_r = (bs[i]["l"] - bs[i - 1]["c"]) / bs[i - 1]["c"]
                pool[t_str].append((ret, hi_r, lo_r))
    return slots, pool


def run_monte_carlo(entry, stop, target, slots, pool, trials=10000, seed=19):
    rng = random.Random(seed)
    target_first = 0
    stop_first = 0
    still_open = 0
    end_pnls = []

    for _ in range(trials):
        px = entry
        outcome = "open"
        for s in slots:
            choices = pool.get(s)
            if not choices:
                continue
            ret, hi_r, lo_r = rng.choice(choices)
            hi = px * (1.0 + hi_r)
            lo = px * (1.0 + lo_r)
            px = px * (1.0 + ret)
            if lo <= stop and hi >= target:
                # conservative tie-break: stop hit
                outcome = "stop"
                break
            elif lo <= stop:
                outcome = "stop"
                break
            elif hi >= target:
                outcome = "target"
                break
        if outcome == "target":
            target_first += 1
            end_pnls.append((target - entry) / (entry - stop))
        elif outcome == "stop":
            stop_first += 1
            end_pnls.append(-1.0)
        else:
            still_open += 1
            end_pnls.append((px - entry) / (entry - stop))

    return {
        "trials": trials,
        "seed": seed,
        "target_first_pct": round(target_first * 100.0 / trials, 1),
        "stop_first_pct": round(stop_first * 100.0 / trials, 1),
        "open_at_flat_by_pct": round(still_open * 100.0 / trials, 1),
        "expected_r": round(sum(end_pnls) / trials, 3),
    }


def run_history_orb(sessions, target_r, flat_by_str, or_minutes=15):
    fh, fm = map(int, flat_by_str.split(":"))
    flat_t = datetime.time(fh, fm)
    fired, wins, losses, flat_exits = 0, 0, 0, 0

    for d, bs in sorted(sessions.items()):
        open_dt = datetime.datetime.combine(d, datetime.time(9, 15), tzinfo=IST)
        or_end = open_dt + datetime.timedelta(minutes=or_minutes)
        or_bars = [b for b in bs if open_dt <= b["dt"] < or_end]
        if not or_bars:
            continue
        or_high = max(b["h"] for b in or_bars)
        or_low = min(b["l"] for b in or_bars)
        or_mid = (or_high + or_low) / 2.0

        after = [b for b in bs if or_end <= b["dt"] and b["dt"].time() <= flat_t]
        entry_idx = None
        for idx, b in enumerate(after):
            if b["c"] > or_high:
                entry_idx = idx
                break
        if entry_idx is None:
            continue

        entry_px = after[entry_idx]["c"]
        stop_px = or_mid
        if stop_px >= entry_px:
            continue
        target_px = entry_px + target_r * (entry_px - stop_px)
        fired += 1

        outcome = "flat"
        for b in after[entry_idx + 1:]:
            if b["l"] <= stop_px:
                outcome = "loss"
                break
            if b["h"] >= target_px:
                outcome = "win"
                break
        if outcome == "win":
            wins += 1
        elif outcome == "loss":
            losses += 1
        else:
            flat_exits += 1

    return {"fired": fired, "wins": wins, "losses": losses, "flat_exits": flat_exits}


def verdict(mc):
    er = mc["expected_r"]
    if er >= 0.15:
        return "clear lean (positive expectancy)"
    if er >= 0.05:
        return "slight lean"
    if er > -0.05:
        return "coin flip"
    return "unfavorable (negative expectancy)"


def main():
    p = argparse.ArgumentParser(description="NSE/BSE Time Machine")
    sub = p.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("run")
    pr.add_argument("--plan", default=os.path.join("trader", "plan.json"))
    pr.add_argument("--offline", help="Offline 60d 5m bars JSON")
    pr.add_argument("--trials", type=int, default=10000)
    pr.add_argument("--seed", type=int, default=19)
    pr.add_argument("--write", action="store_true")
    pr.add_argument("--json", action="store_true")

    args = p.parse_args()
    if not os.path.isfile(args.plan):
        print(f"Plan file not found: {args.plan}", file=sys.stderr)
        sys.exit(1)

    with open(args.plan, encoding="utf-8") as fh:
        plan = json.load(fh)

    bars = fetch_bars(plan["symbol"], args.offline)
    entry_date = datetime.datetime.strptime(plan["entry_date"], "%Y-%m-%d").date()
    sessions = group_sessions(bars, exclude_date=entry_date)
    if len(sessions) < 20:
        print(f"Refused: only {len(sessions)} full sessions found (need >= 20).", file=sys.stderr)
        sys.exit(1)

    slots, pool = build_tod_pool(sessions, plan["entry_time"], plan["flat_by"])
    mc = run_monte_carlo(plan["entry"], plan["stop"], plan["target"], slots, pool, args.trials, args.seed)
    hist = run_history_orb(sessions, plan.get("reward_risk", 1.0), plan["flat_by"]) if plan.get("setup") == "orb" else None
    v = verdict(mc)

    out = {
        "symbol": plan["symbol"],
        "sessions_in_pool": len(sessions),
        "monte_carlo": mc,
        "historical_orb": hist,
        "verdict": v,
        "note": "Simulation from past 5-min bars, not a prediction.",
    }

    if args.write:
        os.makedirs("trader", exist_ok=True)
        with open(os.path.join("trader", "timemachine.json"), "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=2)

    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"[TIME MACHINE] {plan['symbol']} ({len(sessions)} past sessions, {mc['trials']} replays, seed={mc['seed']})")
        print(f"  Target first: {mc['target_first_pct']}% | Stop first: {mc['stop_first_pct']}% | Open at {plan['flat_by']}: {mc['open_at_flat_by_pct']}%")
        print(f"  Expected R:   {mc['expected_r']:+.3f}R -> Verdict: {v}")
        if hist:
            print(f"  History ORB:  fired {hist['fired']} times -> {hist['wins']} target, {hist['losses']} stop, {hist['flat_exits']} flat")
    sys.exit(0)


if __name__ == "__main__":
    main()
