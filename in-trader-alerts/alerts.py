#!/usr/bin/env python3
"""Price & IST Session Alerts for in-trader-alerts (NSE/BSE).
Standard library only. Never places orders.

    python alerts.py clock
    python alerts.py add --from-plan
    python alerts.py add --symbol RELIANCE.NS --above 1340
    python alerts.py check
"""

import argparse
import datetime
import gzip
import json
import os
import sys
import urllib.parse
import urllib.request

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=5m"

NSE_HOLIDAYS = {
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali-Balipratipada",
    "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2026-12-25": "Christmas",
}


def load_json(path, default=None):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def now_ist(now_str=None):
    if now_str:
        return datetime.datetime.strptime(now_str, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    return datetime.datetime.now(IST)


def market_status(now):
    d_str = now.strftime("%Y-%m-%d")
    if d_str in NSE_HOLIDAYS:
        return "HOLIDAY", NSE_HOLIDAYS[d_str]
    if now.weekday() >= 5:
        return "WEEKEND", now.strftime("%A")
    t = now.time()
    if datetime.time(9, 0) <= t < datetime.time(9, 15):
        return "PRE-OPEN", "Pre-open session (09:00-09:15 IST)"
    if datetime.time(9, 15) <= t <= datetime.time(15, 30):
        return "OPEN", "Normal NSE/BSE trading session (09:15-15:30 IST)"
    return "CLOSED", "Outside 09:15-15:30 IST"


def fetch_last_price(symbol, offline=None):
    if offline:
        with open(offline, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and symbol in data:
            return float(data[symbol])
        res = data.get("chart", {}).get("result")
        if res:
            return float(res[0]["meta"]["regularMarketPrice"])
        raise ValueError(f"Price for {symbol} not found in {offline}")

    url = YAHOO_CHART.format(symbol=urllib.parse.quote(symbol))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        data = json.loads(raw.decode("utf-8", errors="replace"))
    res = data.get("chart", {}).get("result")
    if not res:
        raise ValueError(f"No quote for {symbol}")
    return float(res[0]["meta"]["regularMarketPrice"])


def cmd_clock(args):
    now = now_ist(args.now)
    st, detail = market_status(now)
    print(f"[NSE/BSE CLOCK] {now.strftime('%Y-%m-%d %H:%M IST')} | {st} ({detail})")
    return 0 if st == "OPEN" else 1


def cmd_add(args):
    path = os.path.join("trader", "alerts.json")
    doc = load_json(path, {"rules": []})
    rules = doc["rules"]

    if args.from_plan:
        plan = load_json(os.path.join("trader", "plan.json"))
        if not plan:
            print("No trader/plan.json found.", file=sys.stderr)
            return 1
        sym = plan["symbol"]
        rules.append({"id": f"{sym}-stop", "type": "below", "symbol": sym, "price": plan["stop"], "label": "Stop-loss hit", "fired": False})
        rules.append({"id": f"{sym}-target", "type": "above", "symbol": sym, "price": plan["target"], "label": "Target hit", "fired": False})
        rules.append({"id": f"{sym}-flat", "type": "time", "time": plan.get("flat_by", "15:15"), "label": f"Flatten {sym} before MIS auto-square-off", "fired_date": ""})
        save_json(path, doc)
        print(f"Added stop (₹{plan['stop']:.2f}), target (₹{plan['target']:.2f}), and flat-by ({plan.get('flat_by', '15:15')} IST) alerts for {sym}.")
        return 0

    if args.time:
        rules.append({"id": f"time-{args.time}", "type": "time", "time": args.time, "label": args.label or f"IST time {args.time}", "fired_date": ""})
    elif args.symbol and (args.above is not None or args.below is not None):
        sym = args.symbol.strip().upper()
        if not (sym.endswith(".NS") or sym.endswith(".BO")):
            sym += ".NS"
        if args.above is not None:
            rules.append({"id": f"{sym}-above-{args.above}", "type": "above", "symbol": sym, "price": args.above, "label": args.label or f"{sym} >= ₹{args.above}", "fired": False})
        if args.below is not None:
            rules.append({"id": f"{sym}-below-{args.below}", "type": "below", "symbol": sym, "price": args.below, "label": args.label or f"{sym} <= ₹{args.below}", "fired": False})
    else:
        print("Provide --from-plan, --time HH:MM, or --symbol with --above/--below.", file=sys.stderr)
        return 1

    save_json(path, doc)
    print(f"Saved {len(rules)} total alert rule(s) to {path}.")
    return 0


def cmd_check(args):
    path = os.path.join("trader", "alerts.json")
    doc = load_json(path, {"rules": []})
    rules = doc.get("rules", [])
    if not rules:
        print("No alerts configured in trader/alerts.json.")
        return 0

    now = now_ist(args.now)
    today = now.strftime("%Y-%m-%d")
    rings = []
    cache = {}

    for r in rules:
        rtype = r.get("type")
        if rtype == "time":
            hh, mm = map(int, r["time"].split(":"))
            target_t = datetime.time(hh, mm)
            if now.time() >= target_t and r.get("fired_date") != today:
                r["fired_date"] = today
                rings.append(f"[TIME {r['time']} IST] {r.get('label', '')}")
        elif rtype in ("above", "below") and not r.get("fired", False):
            sym = r["symbol"]
            if sym not in cache:
                try:
                    cache[sym] = fetch_last_price(sym, args.offline)
                except Exception:
                    continue
            px = cache[sym]
            if (rtype == "above" and px >= float(r["price"])) or (rtype == "below" and px <= float(r["price"])):
                r["fired"] = True
                rings.append(f"[PRICE {sym}] ₹{px:.2f} ({rtype} ₹{float(r['price']):.2f}) - {r.get('label', '')}")

    save_json(path, doc)
    if rings:
        for msg in rings:
            print(f"RING: {msg}")
    else:
        print(f"No alerts triggered @ {now.strftime('%H:%M IST')}.")
    return 0


def main():
    p = argparse.ArgumentParser(description="NSE/BSE Price & IST Session Alerts")
    sub = p.add_subparsers(dest="cmd", required=True)

    pc = sub.add_parser("clock")
    pc.add_argument("--now")

    pa = sub.add_parser("add")
    pa.add_argument("--from-plan", action="store_true")
    pa.add_argument("--symbol")
    pa.add_argument("--above", type=float)
    pa.add_argument("--below", type=float)
    pa.add_argument("--time")
    pa.add_argument("--label")

    pck = sub.add_parser("check")
    pck.add_argument("--now")
    pck.add_argument("--offline")

    args = p.parse_args()
    if args.cmd == "clock":
        sys.exit(cmd_clock(args))
    elif args.cmd == "add":
        sys.exit(cmd_add(args))
    else:
        sys.exit(cmd_check(args))


if __name__ == "__main__":
    main()
