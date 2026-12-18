#!/usr/bin/env python3
"""Exit Planner for in-trader-exit (NSE/BSE): sets stop and target BEFORE entry.
Standard library only. Long side only. Never places orders.

    python exit.py plan --stop or-mid --target 1.5R --write
    python exit.py plan --symbol RELIANCE.NS --entry 1320.50 --or-high 1318.00 --or-low 1304.00 --write
    python exit.py show
"""

import argparse
import datetime
import gzip
import json
import os
import sys
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, ROUND_HALF_UP

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=5m"
PAISE = Decimal("0.01")
MIN_RISK_PCT = Decimal("0.05")
NOTE = "A stop is a plan, not a guarantee: a gap or circuit limit can fill past it."


class PlanError(Exception):
    pass


def d(val):
    try:
        return Decimal(str(val))
    except InvalidOperation:
        raise PlanError(f"Invalid number: {val}")


def round_down_paise(val):
    return val.quantize(PAISE, rounding=ROUND_FLOOR)


def round_half_up_paise(val):
    return val.quantize(PAISE, rounding=ROUND_HALF_UP)


def load_json(path):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return None


def compute_atr(bars, period=14):
    if len(bars) < 2:
        raise PlanError("Not enough bars to compute ATR.")
    trs = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["h"], bars[i]["l"], bars[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    used = trs[-period:] if len(trs) >= period else trs
    return Decimal(str(sum(used) / len(used))), len(used) < period


def fetch_bars(symbol, offline=None):
    if offline:
        with open(offline, encoding="utf-8") as fh:
            raw = json.load(fh)
    else:
        url = YAHOO_CHART.format(symbol=urllib.parse.quote(symbol))
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=15) as resp:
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
    h, l, c = q.get("high") or [], q.get("low") or [], q.get("close") or []
    out = []
    for i, t in enumerate(ts):
        if i >= len(c) or c[i] is None:
            continue
        out.append({
            "dt": datetime.datetime.fromtimestamp(t, tz=datetime.timezone.utc).astimezone(IST),
            "h": float(h[i] if i < len(h) and h[i] is not None else c[i]),
            "l": float(l[i] if i < len(l) and l[i] is not None else c[i]),
            "c": float(c[i]),
        })
    return out


def build_plan(args):
    cfg = load_json(os.path.join("trader", "config.json")) or {}
    flat_by = args.flat_by or cfg.get("flat_by", "15:15")
    min_rr = Decimal(str(cfg.get("min_reward_risk", 1.0)))

    entry_data = load_json(os.path.join("trader", "entry.json")) or {}
    if args.entry is None:
        if not entry_data or entry_data.get("status") != "triggered":
            raise PlanError("trader/entry.json is missing or not triggered (pass --entry to plan manually).")

    symbol = (args.symbol or entry_data.get("symbol") or "").strip().upper()
    if not symbol:
        raise PlanError("Symbol is required.")
    if not (symbol.endswith(".NS") or symbol.endswith(".BO")):
        symbol += ".NS"

    entry = d(args.entry if args.entry is not None else entry_data["entry_price"])
    setup = args.setup or entry_data.get("setup", "orb")
    or_high = d(args.or_high) if args.or_high is not None else (d(entry_data["or_high"]) if "or_high" in entry_data else None)
    or_low = d(args.or_low) if args.or_low is not None else (d(entry_data["or_low"]) if "or_low" in entry_data else None)

    stop_rule = args.stop or ("or-mid" if setup == "orb" else None)
    if not stop_rule:
        raise PlanError("No default stop for non-ORB setup; pass --stop (e.g. pct:1, atr:1.5, price:1300).")

    warn = []
    if stop_rule == "or-mid":
        if or_high is None or or_low is None:
            raise PlanError("or-mid stop requires --or-high and --or-low (or entry.json).")
        stop = round_down_paise((or_high + or_low) / Decimal("2"))
    elif stop_rule == "or-low":
        if or_low is None:
            raise PlanError("or-low stop requires --or-low (or entry.json).")
        stop = round_down_paise(or_low)
    elif stop_rule.startswith("price:"):
        stop = round_down_paise(d(stop_rule.split(":", 1)[1]))
    elif stop_rule.startswith("pct:"):
        pct = d(stop_rule.split(":", 1)[1])
        stop = round_down_paise(entry * (Decimal("1") - pct / Decimal("100")))
    elif stop_rule.startswith("atr:"):
        k = d(stop_rule.split(":", 1)[1])
        bars = fetch_bars(symbol, args.offline)
        atr_val, short_atr = compute_atr(bars)
        if short_atr:
            warn.append("Fewer than 14 bars available; ATR averaged over available bars.")
        stop = round_down_paise(entry - k * atr_val)
    else:
        raise PlanError(f"Unknown stop rule: {stop_rule}")

    if stop >= entry:
        raise PlanError(f"Stop ₹{stop} must be below entry ₹{entry} for a long trade.")

    risk = entry - stop
    risk_pct = (risk / entry) * Decimal("100")
    if risk_pct < MIN_RISK_PCT:
        raise PlanError(f"Risk {risk_pct:.3f}% (₹{risk}) is below minimum {MIN_RISK_PCT}%.")

    target_rule = args.target or "2R"
    if target_rule.upper().endswith("R"):
        r_mult = d(target_rule[:-1])
        target = round_half_up_paise(entry + r_mult * risk)
    elif target_rule.startswith("price:"):
        target = round_half_up_paise(d(target_rule.split(":", 1)[1]))
    else:
        raise PlanError(f"Unknown target rule: {target_rule}")

    if target <= entry:
        raise PlanError(f"Target ₹{target} must be above entry ₹{entry}.")

    reward = target - entry
    rr = (reward / risk).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rr < min_rr:
        warn.append(f"Reward/risk {rr} is below config min_reward_risk {min_rr}.")

    plan = {
        "symbol": symbol,
        "side": "buy",
        "currency": "INR",
        "setup": setup,
        "entry": float(entry),
        "entry_time": args.entry_time or entry_data.get("entry_time", "09:35"),
        "entry_date": args.entry_date or entry_data.get("entry_date", datetime.datetime.now(IST).strftime("%Y-%m-%d")),
        "stop": float(stop),
        "stop_rule": stop_rule,
        "target": float(target),
        "target_rule": target_rule,
        "risk_per_share": float(risk),
        "reward_per_share": float(reward),
        "reward_risk": float(rr),
        "flat_by": flat_by,
        "or_high": float(or_high) if or_high is not None else None,
        "or_low": float(or_low) if or_low is not None else None,
        "warnings": warn,
        "note": NOTE,
    }
    return plan


def main():
    p = argparse.ArgumentParser(description="NSE/BSE Exit Planner")
    sub = p.add_subparsers(dest="cmd", required=True)

    pp = sub.add_parser("plan")
    pp.add_argument("--symbol")
    pp.add_argument("--setup", choices=["orb", "level"])
    pp.add_argument("--entry", type=float)
    pp.add_argument("--entry-time")
    pp.add_argument("--entry-date")
    pp.add_argument("--or-high", type=float)
    pp.add_argument("--or-low", type=float)
    pp.add_argument("--stop", help="or-mid | or-low | price:X | pct:X | atr:K")
    pp.add_argument("--target", help="1R | 1.5R | 2R | price:X")
    pp.add_argument("--flat-by", help="IST time HH:MM (default 15:15)")
    pp.add_argument("--offline", help="Offline 5m bars JSON for ATR")
    pp.add_argument("--write", action="store_true")
    pp.add_argument("--json", action="store_true")

    ps = sub.add_parser("show")
    ps.add_argument("--json", action="store_true")

    args = p.parse_args()
    if args.cmd == "show":
        plan = load_json(os.path.join("trader", "plan.json"))
        if not plan:
            print("No trader/plan.json found.", file=sys.stderr)
            sys.exit(1)
        if args.json:
            print(json.dumps(plan, indent=2))
        else:
            print(f"[PLAN] {plan['symbol']} | Entry ₹{plan['entry']:.2f} | Stop ₹{plan['stop']:.2f} ({plan['stop_rule']}) | Target ₹{plan['target']:.2f} ({plan['target_rule']}) | R:R {plan['reward_risk']} | Flat by {plan['flat_by']} IST")
        sys.exit(0)

    try:
        plan = build_plan(args)
    except PlanError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.write:
        os.makedirs("trader", exist_ok=True)
        with open(os.path.join("trader", "plan.json"), "w", encoding="utf-8") as fh:
            json.dump(plan, fh, indent=2)

    if args.json:
        print(json.dumps(plan, indent=2))
    else:
        print(f"[PLAN] {plan['symbol']} ({plan['setup']})")
        print(f"  Entry:  ₹{plan['entry']:.2f} @ {plan['entry_time']} IST")
        print(f"  Stop:   ₹{plan['stop']:.2f} ({plan['stop_rule']}) | Risk: ₹{plan['risk_per_share']:.2f}/sh")
        print(f"  Target: ₹{plan['target']:.2f} ({plan['target_rule']}) | R:R: {plan['reward_risk']}")
        print(f"  Flat:   {plan['flat_by']} IST (before MIS auto-square-off)")
        for w in plan["warnings"]:
            print(f"  Warning: {w}")
    sys.exit(0)


if __name__ == "__main__":
    main()
