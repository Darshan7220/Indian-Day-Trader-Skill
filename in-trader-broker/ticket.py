#!/usr/bin/env python3
"""Order Executor for in-trader-broker (Paper Trading default + Angel One SmartAPI).
ticket.py NEVER talks to a broker directly. It renders tickets, checks that a
reply is an explicit 'yes' for that order, builds Angel One SmartAPI payloads,
builds flatten tickets before 15:15 IST MIS square-off, and keeps the log in
trader/state/broker.json. Standard library only.

    python ticket.py show
    python ticket.py approve --index 1 --reply "yes"
    python ticket.py result --index 1 --status placed --broker-id AO123 --filled-qty 50 --filled-price 1320.50
    python ticket.py fill --symbol RELIANCE.NS --side sell --qty 50 --price 1335.00
    python ticket.py flatten --symbol RELIANCE.NS --qty 50
    python ticket.py log
"""

import argparse
import datetime
import json
import os
import sys

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def load_json(path, default=None):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def is_explicit_yes(reply):
    return (reply or "").strip().lower() == "yes"


def to_angel_symbol(sym):
    clean = sym.strip().upper().replace(".NS", "").replace(".BO", "")
    return f"{clean}-EQ"


def build_angelone_payload(order, symbol_token=""):
    entry = float(order["entry"])
    stop = order.get("stop")
    target = order.get("target")
    has_bracket = stop is not None and target is not None and order.get("side", "BUY").upper() == "BUY"

    payload = {
        "variety": "ROBO" if has_bracket else "NORMAL",
        "tradingsymbol": to_angel_symbol(order["symbol"]),
        "symboltoken": symbol_token or "LOOKUP_VIA_SCRIPMASTER",
        "transactiontype": order.get("side", "BUY").upper(),
        "exchange": order.get("exchange", "NSE"),
        "ordertype": order.get("order_type", "LIMIT"),
        "producttype": order.get("product_type", "INTRADAY"),
        "duration": "DAY",
        "price": str(entry),
        "quantity": str(order["qty"]),
    }
    if has_bracket:
        payload["squareoff"] = str(round(float(target) - entry, 2))
        payload["stoploss"] = str(round(entry - float(stop), 2))
    return payload


def is_ready(order, risk_doc, today_str):
    if not risk_doc:
        return False, "No risk check found (run in-trader-risk first)."
    for r in risk_doc.get("results", []):
        if r.get("fingerprint") == order.get("fingerprint") and r.get("date") == today_str:
            if r.get("verdict") == "PASS":
                return True, "PASS"
            return False, "; ".join(r.get("reasons", ["BLOCK"]))
    return False, "Order changed or not checked today (re-run in-trader-risk)."


def now_ist(now_str=None):
    if now_str:
        return datetime.datetime.strptime(now_str, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    return datetime.datetime.now(IST)


def cmd_show(args):
    now = now_ist(args.now)
    today = now.strftime("%Y-%m-%d")
    orders_doc = load_json(os.path.join("trader", "orders.json"))
    if not orders_doc or not orders_doc.get("orders"):
        print("No orders in trader/orders.json.", file=sys.stderr)
        return 1
    cfg = load_json(os.path.join("trader", "config.json"), {})
    paper = cfg.get("paper", True)
    risk_doc = load_json(os.path.join("trader", "state", "risk.json"))

    tickets = []
    for o in orders_doc["orders"]:
        ready, reason = is_ready(o, risk_doc, today)
        tickets.append({
            "index": o["index"],
            "symbol": o["symbol"],
            "mode": "PAPER" if paper else "LIVE",
            "ready": ready,
            "risk_status": reason,
            "order": o,
            "angelone_payload": build_angelone_payload(o),
        })

    if args.json:
        print(json.dumps({"date": today, "tickets": tickets}, indent=2))
    else:
        for t in tickets:
            o = t["order"]
            status = "READY" if t["ready"] else f"NOT READY ({t['risk_status']})"
            print(f"[TICKET #{t['index']} | {t['mode']} | {status}]")
            print(f"  {o['side']} {o['qty']} {o['symbol']} ({o['product_type']}) @ ₹{o['entry']:.2f} = ₹{o['notional_inr']:,.2f}")
            if o.get("stop") is not None:
                print(f"  SL: ₹{o['stop']:.2f} | Target: ₹{o['target']:.2f} | Max Loss: ₹{o['max_loss_inr']:,.2f} | Flat by: {o['flat_by']} IST")
            print(f"  Angel One SmartAPI: {json.dumps(t['angelone_payload'])}")
    return 0


def cmd_approve(args):
    now = now_ist(args.now)
    today = now.strftime("%Y-%m-%d")
    orders_doc = load_json(os.path.join("trader", "orders.json"))
    risk_doc = load_json(os.path.join("trader", "state", "risk.json"))
    if not orders_doc:
        print("No trader/orders.json found.", file=sys.stderr)
        return 1
    match = [o for o in orders_doc.get("orders", []) if o["index"] == args.index]
    if not match:
        print(f"Order #{args.index} not found.", file=sys.stderr)
        return 1
    order = match[0]
    ready, reason = is_ready(order, risk_doc, today)
    if not ready:
        print(f"Refused: Order #{args.index} is not READY ({reason}).", file=sys.stderr)
        return 1
    if not is_explicit_yes(args.reply):
        print(f"Denied: Reply '{args.reply}' is not an explicit 'yes'.", file=sys.stderr)
        return 1

    state_path = os.path.join("trader", "state", "broker.json")
    state = load_json(state_path, {"events": []})
    state["events"].append({
        "type": "approval",
        "date": today,
        "time": now.strftime("%H:%M:%S IST"),
        "index": args.index,
        "symbol": order["symbol"],
        "fingerprint": order["fingerprint"],
        "reply": args.reply.strip(),
        "status": "approved",
    })
    save_json(state_path, state)
    print(f"Approved Order #{args.index} ({order['symbol']}, fp={order['fingerprint']}).")
    return 0


def update_portfolio(symbol, side, qty, price):
    p_path = os.path.join("trader", "portfolio.json")
    port = load_json(p_path, {"currency": "INR", "positions": {}})
    pos = port["positions"].setdefault(symbol, {"qty": 0, "avg_price": 0.0})
    if side.lower() == "buy":
        total_cost = pos["qty"] * pos["avg_price"] + qty * price
        pos["qty"] += qty
        pos["avg_price"] = round(total_cost / pos["qty"], 2) if pos["qty"] > 0 else 0.0
    else:
        pos["qty"] = max(0, pos["qty"] - qty)
        if pos["qty"] == 0:
            pos["avg_price"] = 0.0
    save_json(p_path, port)


def cmd_result(args):
    now = now_ist(args.now)
    today = now.strftime("%Y-%m-%d")
    orders_doc = load_json(os.path.join("trader", "orders.json"), {"orders": []})
    match = [o for o in orders_doc.get("orders", []) if o["index"] == args.index]
    if not match:
        print(f"Order #{args.index} not found.", file=sys.stderr)
        return 1
    order = match[0]
    state_path = os.path.join("trader", "state", "broker.json")
    state = load_json(state_path, {"events": []})
    state["events"].append({
        "type": "execution",
        "date": today,
        "time": now.strftime("%H:%M:%S IST"),
        "index": args.index,
        "symbol": order["symbol"],
        "fingerprint": order["fingerprint"],
        "status": args.status,
        "broker_id": args.broker_id or "",
        "filled_qty": args.filled_qty,
        "filled_price": args.filled_price,
        "max_loss_inr": order.get("max_loss_inr", 0.0),
    })
    save_json(state_path, state)
    if args.status == "placed" and args.filled_qty > 0 and args.filled_price > 0:
        update_portfolio(order["symbol"], order.get("side", "BUY"), args.filled_qty, args.filled_price)
    print(f"Recorded {args.status} for Order #{args.index} ({order['symbol']}).")
    return 0


def cmd_fill(args):
    now = now_ist(args.now)
    sym = args.symbol.strip().upper()
    if not (sym.endswith(".NS") or sym.endswith(".BO")):
        sym += ".NS"
    update_portfolio(sym, args.side, args.qty, args.price)
    state_path = os.path.join("trader", "state", "broker.json")
    state = load_json(state_path, {"events": []})
    state["events"].append({
        "type": "fill",
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S IST"),
        "symbol": sym,
        "side": args.side.upper(),
        "qty": args.qty,
        "price": args.price,
        "status": "filled",
    })
    save_json(state_path, state)
    print(f"Recorded {args.side.upper()} fill: {args.qty} {sym} @ ₹{args.price:.2f}")
    return 0


def cmd_flatten(args):
    sym = args.symbol.strip().upper()
    if not (sym.endswith(".NS") or sym.endswith(".BO")):
        sym += ".NS"
    order = {
        "index": 1,
        "symbol": sym,
        "exchange": "NSE",
        "side": "SELL",
        "order_type": "MARKET",
        "product_type": "INTRADAY",
        "qty": args.qty,
        "entry": 0.0,
        "stop": None,
        "target": None,
        "notional_inr": 0.0,
        "max_loss_inr": 0.0,
        "flat_by": "15:15",
        "fingerprint": f"flatten-{sym}-{args.qty}",
    }
    save_json(os.path.join("trader", "orders.json"), {"currency": "INR", "orders": [order]})
    print(f"Built flatten SELL ticket for {args.qty} {sym} (MARKET, INTRADAY).")
    return 0


def cmd_log(args):
    state = load_json(os.path.join("trader", "state", "broker.json"), {"events": []})
    for ev in state.get("events", []):
        print(f"{ev.get('date')} {ev.get('time')} | {ev.get('type')} | {ev.get('symbol')} | {ev.get('status')}")
    return 0


def main():
    p = argparse.ArgumentParser(description="Paper & Angel One SmartAPI Ticket Manager")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("show")
    ps.add_argument("--now")
    ps.add_argument("--json", action="store_true")

    pa = sub.add_parser("approve")
    pa.add_argument("--index", type=int, default=1)
    pa.add_argument("--reply", required=True)
    pa.add_argument("--now")

    pr = sub.add_parser("result")
    pr.add_argument("--index", type=int, default=1)
    pr.add_argument("--status", required=True, choices=["placed", "rejected", "cancelled", "paper"])
    pr.add_argument("--broker-id", default="")
    pr.add_argument("--filled-qty", type=int, default=0)
    pr.add_argument("--filled-price", type=float, default=0.0)
    pr.add_argument("--now")

    pf = sub.add_parser("fill")
    pf.add_argument("--symbol", required=True)
    pf.add_argument("--side", required=True, choices=["buy", "sell"])
    pf.add_argument("--qty", type=int, required=True)
    pf.add_argument("--price", type=float, required=True)
    pf.add_argument("--now")

    pfl = sub.add_parser("flatten")
    pfl.add_argument("--symbol", required=True)
    pfl.add_argument("--qty", type=int, required=True)

    sub.add_parser("log")

    args = p.parse_args()
    dispatch = {
        "show": cmd_show,
        "approve": cmd_approve,
        "result": cmd_result,
        "fill": cmd_fill,
        "flatten": cmd_flatten,
        "log": cmd_log,
    }
    sys.exit(dispatch[args.cmd](args))


if __name__ == "__main__":
    main()
