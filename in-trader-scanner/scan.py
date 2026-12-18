#!/usr/bin/env python3
"""Chart Scanner for in-trader-scanner (NSE/BSE Indian Stock Market).
Standard library only. Never places orders.

    python scan.py universe                          # NSE EQ list -> trader/universe.txt
    python scan.py universe --nifty50                # Built-in Nifty 50 list
    python scan.py daily                             # Pre-market daily setups -> trader/watchlist.json
    python scan.py daily --symbols RELIANCE.NS,TCS.NS
    python scan.py orb --at 09:45                    # 15-min Opening Range Breakouts (IST)
"""

import argparse
import csv
import datetime
import gzip
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
NSE_EQUITY_CSV = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={range}&interval={interval}"

NIFTY50 = [
    ("ADANIENT.NS", "Adani Enterprises Limited"),
    ("ADANIPORTS.NS", "Adani Ports and Special Economic Zone Limited"),
    ("APOLLOHOSP.NS", "Apollo Hospitals Enterprise Limited"),
    ("ASIANPAINT.NS", "Asian Paints Limited"),
    ("AXISBANK.NS", "Axis Bank Limited"),
    ("BAJAJ-AUTO.NS", "Bajaj Auto Limited"),
    ("BAJFINANCE.NS", "Bajaj Finance Limited"),
    ("BAJAJFINSV.NS", "Bajaj Finserv Limited"),
    ("BEL.NS", "Bharat Electronics Limited"),
    ("BPCL.NS", "Bharat Petroleum Corporation Limited"),
    ("BHARTIARTL.NS", "Bharti Airtel Limited"),
    ("BRITANNIA.NS", "Britannia Industries Limited"),
    ("CIPLA.NS", "Cipla Limited"),
    ("COALINDIA.NS", "Coal India Limited"),
    ("DRREDDY.NS", "Dr. Reddy's Laboratories Limited"),
    ("EICHERMOT.NS", "Eicher Motors Limited"),
    ("GRASIM.NS", "Grasim Industries Limited"),
    ("HCLTECH.NS", "HCL Technologies Limited"),
    ("HDFCBANK.NS", "HDFC Bank Limited"),
    ("HDFCLIFE.NS", "HDFC Life Insurance Company Limited"),
    ("HEROMOTOCO.NS", "Hero MotoCorp Limited"),
    ("HINDALCO.NS", "Hindalco Industries Limited"),
    ("HINDUNILVR.NS", "Hindustan Unilever Limited"),
    ("ICICIBANK.NS", "ICICI Bank Limited"),
    ("ITC.NS", "ITC Limited"),
    ("INDUSINDBK.NS", "IndusInd Bank Limited"),
    ("INFY.NS", "Infosys Limited"),
    ("JSWSTEEL.NS", "JSW Steel Limited"),
    ("KOTAKBANK.NS", "Kotak Mahindra Bank Limited"),
    ("LT.NS", "Larsen & Toubro Limited"),
    ("M&M.NS", "Mahindra & Mahindra Limited"),
    ("MARUTI.NS", "Maruti Suzuki India Limited"),
    ("NTPC.NS", "NTPC Limited"),
    ("NESTLEIND.NS", "Nestle India Limited"),
    ("ONGC.NS", "Oil and Natural Gas Corporation Limited"),
    ("POWERGRID.NS", "Power Grid Corporation of India Limited"),
    ("RELIANCE.NS", "Reliance Industries Limited"),
    ("SBILIFE.NS", "SBI Life Insurance Company Limited"),
    ("SHRIRAMFIN.NS", "Shriram Finance Limited"),
    ("SBIN.NS", "State Bank of India"),
    ("SUNPHARMA.NS", "Sun Pharmaceutical Industries Limited"),
    ("TCS.NS", "Tata Consultancy Services Limited"),
    ("TATACONSUM.NS", "Tata Consumer Products Limited"),
    ("TATAMOTORS.NS", "Tata Motors Limited"),
    ("TATASTEEL.NS", "Tata Steel Limited"),
    ("TECHM.NS", "Tech Mahindra Limited"),
    ("TITAN.NS", "Titan Company Limited"),
    ("TRENT.NS", "Trent Limited"),
    ("ULTRACEMCO.NS", "UltraTech Cement Limited"),
    ("WIPRO.NS", "Wipro Limited"),
]


def norm_symbol(sym, exchange="NSE"):
    s = sym.strip().upper()
    if s.endswith(".NS") or s.endswith(".BO"):
        return s
    return f"{s}.BO" if exchange.upper() == "BSE" else f"{s}.NS"


def now_ist(now_str=None):
    if now_str:
        dt = datetime.datetime.strptime(now_str, "%Y-%m-%d %H:%M")
        return dt.replace(tzinfo=IST)
    return datetime.datetime.now(IST)


def http_get(url, timeout=15):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Encoding": "gzip",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
        return data.decode("utf-8", errors="replace")


def load_config():
    path = os.path.join("trader", "config.json")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def parse_nse_equity_csv(text, exchange="NSE"):
    rows = []
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        clean = {k.strip().upper(): (v or "").strip() for k, v in row.items() if k}
        sym = clean.get("SYMBOL", "")
        series = clean.get("SERIES", "")
        name = clean.get("NAME OF COMPANY", clean.get("NAME", sym))
        if not sym or series != "EQ":
            continue
        if any(x in sym for x in ("TEST", "DUMMY", "NSETEST")):
            continue
        rows.append((norm_symbol(sym, exchange), name))
    return rows


def cmd_universe(args):
    os.makedirs("trader", exist_ok=True)
    out_path = os.path.join("trader", "universe.txt")
    if args.nifty50:
        rows = list(NIFTY50)
    elif args.offline:
        with open(args.offline, encoding="utf-8") as fh:
            rows = parse_nse_equity_csv(fh.read(), args.exchange)
    else:
        try:
            text = http_get(NSE_EQUITY_CSV, timeout=20)
            rows = parse_nse_equity_csv(text, args.exchange)
        except Exception as exc:
            print(f"NSE CSV fetch failed ({exc}); falling back to built-in Nifty 50 list.", file=sys.stderr)
            rows = list(NIFTY50)

    if not rows:
        print("No symbols found in universe.", file=sys.stderr)
        return 1

    with open(out_path, "w", encoding="utf-8") as fh:
        for sym, name in rows:
            fh.write(f"{sym}|{name}\n")
    print(f"Wrote {len(rows)} symbols to {out_path}")
    return 0


def load_symbols(args):
    if args.symbols:
        return [norm_symbol(s, args.exchange) for s in args.symbols.split(",") if s.strip()]
    if args.watchlist and os.path.isfile(args.watchlist):
        with open(args.watchlist, encoding="utf-8") as fh:
            data = json.load(fh)
        return [norm_symbol(h["symbol"], args.exchange) for h in data.get("hits", []) if h.get("symbol")]
    uni = os.path.join("trader", "universe.txt")
    if os.path.isfile(uni):
        syms = []
        with open(uni, encoding="utf-8") as fh:
            for line in fh:
                if "|" in line:
                    syms.append(line.split("|", 1)[0].strip())
        if args.limit and args.limit > 0:
            syms = syms[:args.limit]
        return syms
    return [s for s, _ in NIFTY50[: (args.limit or len(NIFTY50))]]


def fetch_yahoo_bars(symbol, range_str, interval, offline_dir=None):
    if offline_dir:
        candidates = [
            os.path.join(offline_dir, f"{symbol}.json"),
            os.path.join(offline_dir, f"{symbol.replace('.NS', '').replace('.BO', '')}.json"),
        ]
        if os.path.isfile(offline_dir):
            candidates = [offline_dir]
        for p in candidates:
            if os.path.isfile(p):
                with open(p, encoding="utf-8") as fh:
                    data = json.load(fh)
                return extract_bars(data)
        raise FileNotFoundError(f"No offline fixture for {symbol} in {offline_dir}")

    url = YAHOO_CHART.format(symbol=urllib.parse.quote(symbol), range=range_str, interval=interval)
    raw = json.loads(http_get(url))
    return extract_bars(raw)


def extract_bars(yahoo_json):
    result = yahoo_json.get("chart", {}).get("result")
    if not result:
        return []
    r0 = result[0]
    ts_list = r0.get("timestamp") or []
    quote = (r0.get("indicators", {}).get("quote") or [{}])[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    vols = quote.get("volume") or []
    bars = []
    for i, ts in enumerate(ts_list):
        if i >= len(closes) or closes[i] is None:
            continue
        o = opens[i] if i < len(opens) and opens[i] is not None else closes[i]
        h = highs[i] if i < len(highs) and highs[i] is not None else closes[i]
        l = lows[i] if i < len(lows) and lows[i] is not None else closes[i]
        v = vols[i] if i < len(vols) and vols[i] is not None else 0
        dt = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).astimezone(IST)
        bars.append({"dt": dt, "o": float(o), "h": float(h), "l": float(l), "c": float(closes[i]), "v": int(v)})
    return bars


def rsi(closes, period=14):
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, period + 1):
        diff = closes[-period - 1 + i] - closes[-period - 2 + i]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_g = sum(gains) / period
    avg_l = sum(losses) / period
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return 100.0 - (100.0 / (1.0 + rs))


def scan_daily_symbol(symbol, bars, min_price, min_vol):
    if len(bars) < 22:
        return None
    last = bars[-1]
    prev = bars[-2]
    if last["c"] < min_price or last["v"] < min_vol:
        return None

    closes = [b["c"] for b in bars]
    sma20 = sum(closes[-20:]) / 20.0
    prev_sma20 = sum(closes[-21:-1]) / 20.0
    high20 = max(closes[-21:-1])
    r = rsi(closes, 14)

    setups = []
    if last["c"] > high20:
        setups.append("20d_high")
    if prev["c"] <= prev_sma20 and last["c"] > sma20:
        setups.append("reclaim_20sma")
    if len(closes) >= 12:
        prior_run = (closes[-4] - closes[-11]) / closes[-11]
        pullback = (max(closes[-4:]) - last["c"]) / max(closes[-4:])
        if prior_run >= 0.06 and 0.0 <= pullback <= 0.04 and last["c"] > sma20:
            setups.append("bull_flag")
    if r is not None and r < 30.0:
        setups.append("oversold")
    if r is not None and r < 35.0 and last["c"] > prev["c"]:
        setups.append("oversold_bounce")

    if not setups:
        return None
    return {
        "symbol": symbol,
        "setups": setups,
        "close": round(last["c"], 2),
        "volume": last["v"],
        "sma20": round(sma20, 2),
        "rsi14": round(r, 2) if r is not None else None,
        "date": last["dt"].strftime("%Y-%m-%d"),
    }


def scan_orb_symbol(symbol, bars, target_dt, or_minutes, min_price, min_vol):
    session_date = target_dt.date()
    day_bars = [b for b in bars if b["dt"].date() == session_date and b["dt"] <= target_dt]
    if not day_bars:
        return None

    open_dt = datetime.datetime.combine(session_date, datetime.time(9, 15), tzinfo=IST)
    or_end = open_dt + datetime.timedelta(minutes=or_minutes)
    or_bars = [b for b in day_bars if open_dt <= b["dt"] < or_end]
    if not or_bars or target_dt < or_end:
        return None

    or_high = max(b["h"] for b in or_bars)
    or_low = min(b["l"] for b in or_bars)
    after_bars = [b for b in day_bars if b["dt"] >= or_end]
    if not after_bars:
        return None

    last = after_bars[-1]
    cum_vol = sum(b["v"] for b in day_bars)
    if last["c"] < min_price or cum_vol < min_vol:
        return None

    if last["c"] > or_high:
        pct_over = ((last["c"] - or_high) / or_high) * 100.0
        return {
            "symbol": symbol,
            "setup": "orb_breakout",
            "close": round(last["c"], 2),
            "or_high": round(or_high, 2),
            "or_low": round(or_low, 2),
            "pct_over_or": round(pct_over, 2),
            "volume": cum_vol,
            "bar_time": last["dt"].strftime("%H:%M"),
        }
    return None


def cmd_scan(mode, args):
    cfg = load_config()
    no_entries_after = cfg.get("no_entries_after", "14:45")
    now = now_ist(args.now)
    if args.at:
        hh, mm = map(int, args.at.split(":"))
        now = now.replace(hour=hh, minute=mm, second=0, microsecond=0)

    if mode == "orb":
        nh, nm = map(int, no_entries_after.split(":"))
        cutoff = now.replace(hour=nh, minute=nm, second=0, microsecond=0)
        if now > cutoff:
            print(f"Past no_entries_after ({no_entries_after} IST); no new ORB entries.", file=sys.stderr)
            return 1

    symbols = load_symbols(args)
    hits, failed = [], 0
    for sym in symbols:
        try:
            if mode == "daily":
                bars = fetch_yahoo_bars(sym, "3mo", "1d", args.offline)
                hit = scan_daily_symbol(sym, bars, args.min_price, args.min_volume)
            else:
                bars = fetch_yahoo_bars(sym, "5d", "5m", args.offline)
                hit = scan_orb_symbol(sym, bars, now, args.or_minutes, args.min_price, args.min_volume)
            if hit:
                hits.append(hit)
        except Exception:
            failed += 1
        if not args.offline:
            time.sleep(0.05)

    payload = {
        "mode": mode,
        "exchange": args.exchange,
        "currency": "INR",
        "as_of": now.strftime("%Y-%m-%d %H:%M IST"),
        "universe": len(symbols),
        "scanned": len(symbols) - failed,
        "failed": failed,
        "hits": hits,
    }

    if not args.no_write:
        os.makedirs("trader", exist_ok=True)
        with open(os.path.join("trader", "watchlist.json"), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"[{mode.upper()}] {payload['as_of']} | scanned {payload['scanned']}/{payload['universe']} | hits: {len(hits)}")
        for h in hits[: args.show]:
            if mode == "daily":
                print(f"  {h['symbol']:15s} ₹{h['close']:8.2f}  vol={h['volume']:9d}  setups={','.join(h['setups'])}")
            else:
                print(f"  {h['symbol']:15s} ₹{h['close']:8.2f}  OR=[{h['or_low']:.2f}, {h['or_high']:.2f}]  +{h['pct_over_or']:.2f}% @ {h['bar_time']} IST")

    return 0 if hits else 1


def main():
    p = argparse.ArgumentParser(description="NSE/BSE Chart Scanner")
    sub = p.add_subparsers(dest="cmd", required=True)

    pu = sub.add_parser("universe", help="Build NSE/BSE equity universe")
    pu.add_argument("--exchange", default="NSE", choices=["NSE", "BSE"])
    pu.add_argument("--nifty50", action="store_true")
    pu.add_argument("--offline", help="Path to local NSE EQUITY_L.csv")

    for mode, def_vol in (("daily", 500000), ("orb", 0)):
        ps = sub.add_parser(mode, help=f"Run {mode} scan")
        ps.add_argument("--exchange", default="NSE", choices=["NSE", "BSE"])
        ps.add_argument("--symbols", help="Comma-separated symbols (e.g. RELIANCE.NS,TCS.NS)")
        ps.add_argument("--watchlist", help="Path to watchlist.json")
        ps.add_argument("--limit", type=int, default=0)
        ps.add_argument("--min-price", type=float, default=50.0)
        ps.add_argument("--min-volume", type=int, default=def_vol)
        ps.add_argument("--or-minutes", type=int, default=15)
        ps.add_argument("--at", help="IST time HH:MM")
        ps.add_argument("--now", help="Pin clock 'YYYY-MM-DD HH:MM' IST")
        ps.add_argument("--offline", help="Offline fixture file or directory")
        ps.add_argument("--no-write", action="store_true")
        ps.add_argument("--show", type=int, default=25)
        ps.add_argument("--json", action="store_true")

    args = p.parse_args()
    if args.cmd == "universe":
        sys.exit(cmd_universe(args))
    else:
        sys.exit(cmd_scan(args.cmd, args))


if __name__ == "__main__":
    main()
