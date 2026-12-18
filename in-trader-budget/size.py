#!/usr/bin/env python3
"""Budget Manager for in-trader-budget (NSE/BSE, INR).
Sizes every position to your INR budget and max loss per trade, estimates
Indian statutory charges (STT, NSE txn, SEBI, stamp duty, GST), and writes
trader/orders.json. Standard library only. Never places orders.

    python size.py --write
    python size.py --json
"""

import argparse
import hashlib
import json
import math
import os
import sys

DEFAULTS = {
    "currency": "INR",
    "exchange": "NSE",
    "budget": 100000.0,
    "cash_buffer_pct": 10.0,
    "max_position_pct": 75.0,
    "max_order_inr": 75000.0,
    "min_order_inr": 500.0,
    "max_loss_per_trade_inr": 1000.0,
    "product_type": "INTRADAY",
    "mis_leverage": 1.0,
    "broker": "angelone",
    "paper": True,
}


def load_json(path):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return None


def estimate_intraday_charges(buy_val, sell_val, brokerage_per_order=20.0):
    """Approximate NSE equity intraday statutory charges in INR."""
    turnover = buy_val + sell_val
    brokerage = min(brokerage_per_order, buy_val * 0.0003) + min(brokerage_per_order, sell_val * 0.0003)
    stt = sell_val * 0.00025
    nse_txn = turnover * 0.0000322
    sebi = turnover * 0.000001
    stamp = buy_val * 0.00003
    gst = 0.18 * (brokerage + nse_txn + sebi)
    total = brokerage + stt + nse_txn + sebi + stamp + gst
    return round(total, 2)


def order_fingerprint(order):
    core = {
        "symbol": order["symbol"],
        "side": order["side"],
        "qty": order["qty"],
        "entry": order["entry"],
        "stop": order["stop"],
        "target": order["target"],
        "product_type": order["product_type"],
        "flat_by": order["flat_by"],
    }
    raw = json.dumps(core, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def size_order(plan, cfg):
    c = dict(DEFAULTS)
    c.update(cfg or {})

    entry = float(plan["entry"])
    stop = float(plan["stop"])
    target = float(plan["target"])
    risk_sh = entry - stop
    if risk_sh <= 0:
        raise ValueError("Stop must be below entry.")

    budget = float(c["budget"])
    lev = float(c.get("mis_leverage", 1.0))
    usable_cash = budget * (1.0 - float(c["cash_buffer_pct"]) / 100.0) * lev
    max_pos_val = budget * (float(c["max_position_pct"]) / 100.0) * lev
    max_ord_val = float(c["max_order_inr"])
    cap_val = min(usable_cash, max_pos_val, max_ord_val)

    qty_risk = int(math.floor(float(c["max_loss_per_trade_inr"]) / risk_sh))
    qty_cap = int(math.floor(cap_val / entry))
    qty = min(qty_risk, qty_cap)

    if qty <= 0:
        raise ValueError(f"Calculated quantity is 0 (risk/sh=₹{risk_sh:.2f}, max_loss=₹{c['max_loss_per_trade_inr']}, cap=₹{cap_val:.2f}).")

    notional = round(qty * entry, 2)
    if notional < float(c["min_order_inr"]):
        raise ValueError(f"Order value ₹{notional:.2f} is below min_order_inr ₹{c['min_order_inr']}.")

    max_loss = round(qty * risk_sh, 2)
    max_profit = round(qty * (target - entry), 2)
    est_charges = estimate_intraday_charges(notional, qty * target)

    order = {
        "index": 1,
        "symbol": plan["symbol"],
        "exchange": c.get("exchange", "NSE"),
        "side": "BUY",
        "order_type": "LIMIT",
        "product_type": c.get("product_type", "INTRADAY"),
        "qty": qty,
        "entry": entry,
        "stop": stop,
        "target": target,
        "notional_inr": notional,
        "max_loss_inr": max_loss,
        "max_profit_inr": max_profit,
        "est_charges_inr": est_charges,
        "flat_by": plan.get("flat_by", c.get("flat_by", "15:15")),
    }
    order["fingerprint"] = order_fingerprint(order)
    return order


def main():
    p = argparse.ArgumentParser(description="NSE/BSE Position Sizer (INR)")
    p.add_argument("--plan", default=os.path.join("trader", "plan.json"))
    p.add_argument("--config", default=os.path.join("trader", "config.json"))
    p.add_argument("--write", action="store_true")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    plan = load_json(args.plan)
    if not plan:
        print(f"Plan file not found: {args.plan}", file=sys.stderr)
        sys.exit(1)
    cfg = load_json(args.config) or {}

    try:
        order = size_order(plan, cfg)
    except ValueError as exc:
        print(f"Cannot size order: {exc}", file=sys.stderr)
        sys.exit(1)

    payload = {"currency": "INR", "orders": [order]}
    if args.write:
        os.makedirs("trader", exist_ok=True)
        with open(os.path.join("trader", "orders.json"), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"[BUDGET] {order['symbol']} ({order['product_type']})")
        print(f"  Qty:        {order['qty']} shares @ ₹{order['entry']:.2f} = ₹{order['notional_inr']:,.2f}")
        print(f"  Stop/Tgt:   SL ₹{order['stop']:.2f} | Target ₹{order['target']:.2f}")
        print(f"  Max Loss:   ₹{order['max_loss_inr']:,.2f} | Max Profit: ₹{order['max_profit_inr']:,.2f}")
        print(f"  Est Charges: ₹{order['est_charges_inr']:.2f} (STT+NSE+SEBI+Stamp+GST)")
    sys.exit(0)


if __name__ == "__main__":
    main()
