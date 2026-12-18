#!/usr/bin/env python3
"""Entry Timer for in-trader-entry (NSE/BSE).
Watches a setup bar by bar on 5-minute bars (IST 09:15 - 15:30) and writes
trader/entry.json when triggered. Standard library only. Never places orders.

    python entry.py check RELIANCE.NS --setup orb
    python entry.py check RELIANCE.NS --setup level --level 1320.50
    python entry.py watch RELIANCE.NS --setup orb --every 30
"""

import argparse
import datetime
import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=5m"


def norm_symbol(sym):
    s = sym.strip().upper()
    return s if (s.endswith(".NS") or s.endswith(".BO")) else f"{s}.NS"


def load_config():
    p = os.path.join("trader", "config.json")
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def fetch_5m_bars(symbol, offline=None):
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
    ts_list = r0.get("timestamp") or []
    q = (r0.get("indicators", {}).get("quote") or [{}])[0]
    opens, highs, lows, closes, vols = q.get("open") or [], q.get("high") or [], q.get("low") or [], q.get("close") or [], q.get("volume") or []
    bars = []
    for i, ts in enumerate(ts_list):
        if i >= len(closes) or closes[i] is None:
            continue
        dt = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).astimezone(IST)
        bars.append({
            "dt": dt,
            "o": float(opens[i] if i < len(opens) and opens[i] is not None else closes[i]),
            "h": float(highs[i] if i < len(highs) and highs[i] is not None else closes[i]),
            "l": float(lows[i] if i < len(lows) and lows[i] is not None else closes[i]),
            "c": float(closes[i]),
            "v": int(vols[i] if i < len(vols) and vols[i] is not None else 0),
        })
    return bars


def evaluate_entry(symbol, bars, now, setup="orb", or_minutes=15, level=None, no_entries_after="14:45"):
    session_date = now.date()
    day_bars = [b for b in bars if b["dt"].date() == session_date and b["dt"] <= now]
    nh, nm = map(int, no_entries_after.split(":"))
    cutoff = datetime.datetime.combine(session_date, datetime.time(nh, nm), tzinfo=IST)

    if now > cutoff:
        return {"symbol": symbol, "setup": setup, "status": "expired", "reason": f"Past no_entries_after ({no_entries_after} IST)", "as_of": now.strftime("%Y-%m-%d %H:%M IST")}

    if not day_bars:
        return {"symbol": symbol, "setup": setup, "status": "waiting", "reason": "No session bars yet", "as_of": now.strftime("%Y-%m-%d %H:%M IST")}

    # Only use closed 5-min bars (bar start + 5m <= now)
    closed_bars = [b for b in day_bars if b["dt"] + datetime.timedelta(minutes=5) <= now]
    if setup == "orb":
        open_dt = datetime.datetime.combine(session_date, datetime.time(9, 15), tzinfo=IST)
        or_end = open_dt + datetime.timedelta(minutes=or_minutes)
        if now < or_end:
            return {"symbol": symbol, "setup": "orb", "status": "waiting", "reason": f"Opening range still forming until {or_end.strftime('%H:%M')} IST", "as_of": now.strftime("%Y-%m-%d %H:%M IST")}
        or_bars = [b for b in day_bars if open_dt <= b["dt"] < or_end]
        if not or_bars:
            return {"symbol": symbol, "setup": "orb", "status": "waiting", "reason": "No opening-range bars available", "as_of": now.strftime("%Y-%m-%d %H:%M IST")}
        or_high = round(max(b["h"] for b in or_bars), 2)
        or_low = round(min(b["l"] for b in or_bars), 2)
        after = [b for b in closed_bars if b["dt"] >= or_end]
        for b in after:
            if b["c"] > or_high:
                return {
                    "symbol": symbol,
                    "setup": "orb",
                    "status": "triggered",
                    "entry_price": round(b["c"], 2),
                    "entry_time": b["dt"].strftime("%H:%M"),
                    "entry_date": session_date.strftime("%Y-%m-%d"),
                    "or_high": or_high,
                    "or_low": or_low,
                    "as_of": now.strftime("%Y-%m-%d %H:%M IST"),
                }
        return {
            "symbol": symbol,
            "setup": "orb",
            "status": "waiting",
            "or_high": or_high,
            "or_low": or_low,
            "reason": f"No closed 5m bar above OR high {or_high:.2f} yet",
            "as_of": now.strftime("%Y-%m-%d %H:%M IST"),
        }

    # level setup
    if level is None:
        return {"symbol": symbol, "setup": "level", "status": "waiting", "reason": "--level required for level setup", "as_of": now.strftime("%Y-%m-%d %H:%M IST")}
    for b in closed_bars:
        if b["c"] > level:
            return {
                "symbol": symbol,
                "setup": "level",
                "status": "triggered",
                "entry_price": round(b["c"], 2),
                "entry_time": b["dt"].strftime("%H:%M"),
                "entry_date": session_date.strftime("%Y-%m-%d"),
                "level": round(level, 2),
                "as_of": now.strftime("%Y-%m-%d %H:%M IST"),
            }
    return {"symbol": symbol, "setup": "level", "status": "waiting", "level": round(level, 2), "reason": f"No closed 5m bar above {level:.2f} yet", "as_of": now.strftime("%Y-%m-%d %H:%M IST")}


def main():
    p = argparse.ArgumentParser(description="NSE/BSE Entry Timer")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "watch"):
        ps = sub.add_parser(name)
        ps.add_argument("symbol")
        ps.add_argument("--setup", default="orb", choices=["orb", "level"])
        ps.add_argument("--or-minutes", type=int, default=15)
        ps.add_argument("--level", type=float)
        ps.add_argument("--now", help="Pin clock 'YYYY-MM-DD HH:MM' IST")
        ps.add_argument("--offline", help="Offline 5m bars JSON")
        ps.add_argument("--no-write", action="store_true")
        ps.add_argument("--json", action="store_true")
        if name == "watch":
            ps.add_argument("--every", type=int, default=30)
            ps.add_argument("--max-polls", type=int, default=60)

    args = p.parse_args()
    cfg = load_config()
    no_after = cfg.get("no_entries_after", "14:45")
    sym = norm_symbol(args.symbol)

    polls = 1 if args.cmd == "check" else args.max_polls
    res = None
    for i in range(polls):
        now = datetime.datetime.strptime(args.now, "%Y-%m-%d %H:%M").replace(tzinfo=IST) if args.now else datetime.datetime.now(IST)
        bars = fetch_5m_bars(sym, args.offline)
        res = evaluate_entry(sym, bars, now, args.setup, args.or_minutes, args.level, no_after)
        if res["status"] in ("triggered", "expired") or args.cmd == "check":
            break
        time.sleep(args.every)

    if res and res["status"] == "triggered" and not args.no_write:
        os.makedirs("trader", exist_ok=True)
        with open(os.path.join("trader", "entry.json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=2)

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"[{res['status'].upper()}] {res['symbol']} ({res['setup']}) @ {res['as_of']}")
        if res["status"] == "triggered":
            print(f"  Entry: ₹{res['entry_price']:.2f} on {res['entry_time']} bar")
        else:
            print(f"  {res.get('reason', '')}")

    sys.exit(0 if res["status"] == "triggered" else 1)


if __name__ == "__main__":
    main()
