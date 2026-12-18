#!/usr/bin/env python3
"""Risk Manager for in-trader-risk (NSE/BSE, INR).
Checks every proposed order in trader/orders.json against your config limits
and writes PASS or BLOCK with the order fingerprint to trader/state/risk.json.
Standard library only. Never places orders.

    python check.py
    python check.py --now "2026-10-19 10:15" --json
"""

import argparse
import datetime
import json
import os
import sys

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

DEFAULTS = {
    "budget": 100000.0,
    "cash_buffer_pct": 10.0,
    "max_position_pct": 75.0,
    "max_order_inr": 75000.0,
    "min_order_inr": 500.0,
    "max_loss_per_trade_inr": 1000.0,
    "max_daily_loss_inr": 3000.0,
    "max_trades_per_day": 3,
    "max_orders_per_day": 10,
    "min_reward_risk": 1.0,
    "require_stop": True,
    "no_entries_before": "09:30",
    "no_entries_after": "14:45",
    "flat_by": "15:15",
    "mis_leverage": 1.0,
    "blocked": [],
    "allow_fno": False,
    "allow_margin": False,
    "allow_short": False,
}


def load_json(path):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return None


def parse_hhmm(s):
    h, m = map(int, s.split(":"))
    return datetime.time(h, m)


def check_order(order, cfg, now, broker_state):
    c = dict(DEFAULTS)
    c.update(cfg or {})
    reasons = []

    sym = order["symbol"].upper()
    clean_sym = sym.replace(".NS", "").replace(".BO", "")
    blocked = {b.strip().upper().replace(".NS", "").replace(".BO", "") for b in c.get("blocked", [])}
    if clean_sym in blocked or sym in blocked:
        reasons.append(f"{sym} is on blocked list.")

    if order.get("side", "BUY").upper() != "BUY" and not c.get("allow_short", False):
        reasons.append("Short selling is disabled (allow_short=false).")

    if float(c.get("mis_leverage", 1.0)) > 1.0 and not c.get("allow_margin", False):
        reasons.append("MIS leverage > 1x is disabled (allow_margin=false).")

    if c.get("require_stop", True):
        if order.get("stop") is None or float(order["stop"]) >= float(order["entry"]):
            reasons.append("Valid stop-loss below entry is required.")

    max_loss = float(order.get("max_loss_inr", 0))
    if max_loss > float(c["max_loss_per_trade_inr"]):
        reasons.append(f"Max loss ₹{max_loss:.2f} exceeds limit ₹{c['max_loss_per_trade_inr']:.2f}.")

    notional = float(order.get("notional_inr", 0))
    if notional > float(c["max_order_inr"]):
        reasons.append(f"Order value ₹{notional:.2f} exceeds max_order_inr ₹{c['max_order_inr']:.2f}.")
    if notional < float(c["min_order_inr"]):
        reasons.append(f"Order value ₹{notional:.2f} is below min_order_inr ₹{c['min_order_inr']:.2f}.")

    risk_sh = float(order["entry"]) - float(order["stop"])
    reward_sh = float(order["target"]) - float(order["entry"])
    rr = (reward_sh / risk_sh) if risk_sh > 0 else 0.0
    if rr < float(c["min_reward_risk"]):
        reasons.append(f"Reward/risk {rr:.2f} is below min_reward_risk {c['min_reward_risk']}.")

    t_now = now.time()
    t_before = parse_hhmm(c["no_entries_before"])
    t_after = parse_hhmm(c["no_entries_after"])
    if t_now < t_before:
        reasons.append(f"Time {t_now.strftime('%H:%M')} IST is before no_entries_before ({c['no_entries_before']} IST).")
    if t_now > t_after:
        reasons.append(f"Time {t_now.strftime('%H:%M')} IST is after no_entries_after ({c['no_entries_after']} IST).")

    today_str = now.strftime("%Y-%m-%d")
    today_entries = [e for e in (broker_state or {}).get("events", []) if e.get("date") == today_str and e.get("status") == "placed"]
    if len(today_entries) >= int(c["max_trades_per_day"]):
        reasons.append(f"Already placed {len(today_entries)} trade(s) today (limit {c['max_trades_per_day']}).")

    used_risk = sum(float(e.get("max_loss_inr", 0)) for e in today_entries)
    if used_risk + max_loss > float(c["max_daily_loss_inr"]):
        reasons.append(f"Daily risk budget exceeded: used ₹{used_risk:.2f} + ₹{max_loss:.2f} > ₹{c['max_daily_loss_inr']:.2f}.")

    return {
        "index": order.get("index", 1),
        "symbol": sym,
        "fingerprint": order.get("fingerprint", ""),
        "verdict": "PASS" if not reasons else "BLOCK",
        "reasons": reasons,
        "date": today_str,
        "checked_at": now.strftime("%Y-%m-%d %H:%M IST"),
    }


def main():
    p = argparse.ArgumentParser(description="NSE/BSE Risk Manager")
    p.add_argument("--orders", default=os.path.join("trader", "orders.json"))
    p.add_argument("--config", default=os.path.join("trader", "config.json"))
    p.add_argument("--now", help="Pin clock 'YYYY-MM-DD HH:MM' IST")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    orders_doc = load_json(args.orders)
    if not orders_doc or not orders_doc.get("orders"):
        print(f"No orders found in {args.orders}", file=sys.stderr)
        sys.exit(1)

    cfg = load_json(args.config) or {}
    broker_state = load_json(os.path.join("trader", "state", "broker.json"))
    now = datetime.datetime.strptime(args.now, "%Y-%m-%d %H:%M").replace(tzinfo=IST) if args.now else datetime.datetime.now(IST)

    results = [check_order(o, cfg, now, broker_state) for o in orders_doc["orders"]]
    payload = {"date": now.strftime("%Y-%m-%d"), "checked_at": now.strftime("%Y-%m-%d %H:%M IST"), "results": results}

    os.makedirs(os.path.join("trader", "state"), exist_ok=True)
    with open(os.path.join("trader", "state", "risk.json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    all_pass = all(r["verdict"] == "PASS" for r in results)
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        for r in results:
            print(f"[{r['verdict']}] #{r['index']} {r['symbol']} (fp={r['fingerprint']})")
            for reason in r["reasons"]:
                print(f"  - {reason}")

    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
