#!/usr/bin/env python3
"""News & NSE Corporate Announcements Monitor for in-trader-news.
Standard library only. Never places orders.

    python news.py --tickers RELIANCE.NS,TCS.NS --hours 24
    python news.py --hours 12                        # reads trader/watchlist.json
    python news.py --tickers RELIANCE.NS --offline fixtures/news.json
"""

import argparse
import datetime
import email.utils
import gzip
import http.cookiejar
import json
import os
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
YAHOO_RSS = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={symbol}&region=IN&lang=en-IN"
NSE_CORP = "https://www.nseindia.com/api/corporate-announcements?index=equities&symbol={symbol}"

TAG_RULES = {
    "results": ("result", "q1", "q2", "q3", "q4", "quarter", "earnings", "board meeting", "financial"),
    "dividend_corp_action": ("dividend", "bonus", "split", "buyback", "rights issue", "agm", "egm"),
    "deal_order": ("order", "contract", "mou", "acquir", "acquisition", "merger", "demerger", "joint venture"),
    "regulatory": ("sebi", "rbi", "nclt", "gst", "tax", "penalty", "show cause", "notice"),
    "insider_pledge": ("sast", "pledge", "insider", "promoter", "bulk deal", "block deal"),
}


def norm_symbol(sym):
    s = sym.strip().upper()
    return s if (s.endswith(".NS") or s.endswith(".BO")) else f"{s}.NS"


def strip_suffix(sym):
    return sym.replace(".NS", "").replace(".BO", "")


def tag_headline(text):
    low = text.lower()
    tags = []
    for tag, words in TAG_RULES.items():
        if any(w in low for w in words):
            tags.append(tag)
    return tags or ["general"]


def fetch_yahoo_rss(symbol):
    url = YAHOO_RSS.format(symbol=urllib.parse.quote(symbol))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/xml,text/xml"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    items = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        link = (item.findtext("link") or "").strip()
        dt = None
        if pub:
            try:
                dt = email.utils.parsedate_to_datetime(pub).astimezone(IST)
            except Exception:
                dt = None
        items.append({
            "source": "yahoo_rss",
            "symbol": symbol,
            "title": title,
            "time_ist": dt.strftime("%Y-%m-%d %H:%M IST") if dt else pub,
            "ts": dt.timestamp() if dt else 0.0,
            "tags": tag_headline(title),
            "link": link,
        })
    return items


def fetch_nse_announcements(symbol):
    clean = strip_suffix(symbol)
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    headers = {"User-Agent": UA, "Accept": "application/json,text/html", "Accept-Encoding": "gzip"}
    try:
        req1 = urllib.request.Request("https://www.nseindia.com", headers=headers)
        opener.open(req1, timeout=10).read()
        req2 = urllib.request.Request(NSE_CORP.format(symbol=urllib.parse.quote(clean)), headers=headers)
        resp = opener.open(req2, timeout=12)
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except Exception:
        return []

    items = []
    for row in data if isinstance(data, list) else []:
        desc = (row.get("desc") or row.get("attchmntText") or "").strip()
        dt_str = (row.get("an_dt") or row.get("sort_date") or "").strip()
        ts = 0.0
        time_ist = dt_str
        for fmt in ("%d-%b-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
            try:
                dt = datetime.datetime.strptime(dt_str, fmt).replace(tzinfo=IST)
                ts = dt.timestamp()
                time_ist = dt.strftime("%Y-%m-%d %H:%M IST")
                break
            except ValueError:
                continue
        if desc:
            items.append({
                "source": "nse_announcement",
                "symbol": symbol,
                "title": desc,
                "time_ist": time_ist,
                "ts": ts,
                "tags": tag_headline(desc),
                "link": row.get("attchmntFile") or "",
            })
    return items


def load_offline(path, tickers):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    items = data if isinstance(data, list) else data.get("items", [])
    wanted = {norm_symbol(t) for t in tickers} if tickers else None
    out = []
    for it in items:
        sym = norm_symbol(it.get("symbol", ""))
        if wanted and sym not in wanted:
            continue
        title = it.get("title", "")
        out.append({
            "source": it.get("source", "offline"),
            "symbol": sym,
            "title": title,
            "time_ist": it.get("time_ist", ""),
            "ts": float(it.get("ts", 0.0)),
            "tags": it.get("tags") or tag_headline(title),
            "link": it.get("link", ""),
        })
    return out


def resolve_tickers(args):
    if args.tickers:
        return [norm_symbol(t) for t in args.tickers.split(",") if t.strip()]
    wl = os.path.join("trader", "watchlist.json")
    if os.path.isfile(wl):
        with open(wl, encoding="utf-8") as fh:
            data = json.load(fh)
        return [norm_symbol(h["symbol"]) for h in data.get("hits", []) if h.get("symbol")]
    return []


def main():
    p = argparse.ArgumentParser(description="NSE/BSE News & Corporate Announcements Monitor")
    p.add_argument("--tickers", help="Comma-separated symbols (e.g. RELIANCE.NS,TCS.NS)")
    p.add_argument("--hours", type=float, default=24.0)
    p.add_argument("--now", help="Pin clock 'YYYY-MM-DD HH:MM' IST")
    p.add_argument("--offline", help="Offline JSON fixture")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    tickers = resolve_tickers(args)
    if not tickers:
        print("No tickers given and trader/watchlist.json not found.", file=sys.stderr)
        sys.exit(1)

    now = datetime.datetime.strptime(args.now, "%Y-%m-%d %H:%M").replace(tzinfo=IST) if args.now else datetime.datetime.now(IST)
    cutoff_ts = (now - datetime.timedelta(hours=args.hours)).timestamp()

    all_items = []
    if args.offline:
        all_items = load_offline(args.offline, tickers)
    else:
        for sym in tickers:
            try:
                all_items.extend(fetch_yahoo_rss(sym))
            except Exception:
                pass
            all_items.extend(fetch_nse_announcements(sym))

    filtered = [it for it in all_items if it["ts"] == 0.0 or it["ts"] >= cutoff_ts]
    filtered.sort(key=lambda x: x["ts"], reverse=True)

    payload = {
        "as_of": now.strftime("%Y-%m-%d %H:%M IST"),
        "hours": args.hours,
        "tickers": tickers,
        "count": len(filtered),
        "items": filtered,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"[NEWS] {payload['as_of']} | {len(filtered)} item(s) across {len(tickers)} ticker(s)")
        for it in filtered:
            print(f"  [{it['symbol']}] ({','.join(it['tags'])}) {it['time_ist']} - {it['title']}")
    sys.exit(0)


if __name__ == "__main__":
    main()
