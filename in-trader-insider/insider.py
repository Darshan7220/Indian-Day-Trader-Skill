#!/usr/bin/env python3
"""SEBI Insider (PIT) & NSE Bulk/Block Deals Tracker for in-trader-insider.
The Indian-market equivalent of trader-pelosi: reads public SEBI PIT
disclosures (Promoter/Director/KMP trades) and NSE Bulk/Block deals, alerts
once per new filing, converts values to INR Lakhs/Crores, and flags trades in
stocks you hold in trader/portfolio.json. Standard library only.

    python insider.py pit --symbol RELIANCE
    python insider.py deals --type bulk
    python insider.py new --offline fixtures/pit.json
"""

import argparse
import datetime
import gzip
import hashlib
import http.cookiejar
import json
import os
import sys
import urllib.parse
import urllib.request

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
NSE_PIT_URL = "https://www.nseindia.com/api/corporates-pit?index=equities"
NSE_LARGE_DEAL_URL = "https://www.nseindia.com/api/snapshot-capital-market-largedeal"


def load_json(path, default=None):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def fetch_nse_json(url):
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    headers = {"User-Agent": UA, "Accept": "application/json", "Accept-Encoding": "gzip"}
    opener.open(urllib.request.Request("https://www.nseindia.com", headers=headers), timeout=10).read()
    resp = opener.open(urllib.request.Request(url, headers=headers), timeout=15)
    raw = resp.read()
    if resp.headers.get("Content-Encoding") == "gzip":
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8", errors="replace"))


def fmt_inr_lakhs_cr(val):
    if val >= 1e7:
        return f"₹{val / 1e7:.2f} Cr"
    if val >= 1e5:
        return f"₹{val / 1e5:.2f} L"
    return f"₹{val:,.0f}"


def normalize_pit_rows(data, symbol_filter=None):
    rows = data.get("data", data) if isinstance(data, dict) else data
    out = []
    filt = symbol_filter.strip().upper().replace(".NS", "").replace(".BO", "") if symbol_filter else None
    for r in rows if isinstance(rows, list) else []:
        sym = (r.get("symbol") or "").strip().upper()
        if filt and sym != filt:
            continue
        qty = float(r.get("secAcq") or r.get("qty") or 0)
        val = float(r.get("secVal") or r.get("value") or 0)
        person = (r.get("acqName") or r.get("person") or "Unknown").strip()
        cat = (r.get("personCategory") or r.get("category") or "").strip()
        mode = (r.get("tdpTransactionType") or r.get("transactionType") or "").strip()
        trade_dt = (r.get("acqfromDt") or r.get("tradeDate") or "").strip()
        filed_dt = (r.get("date") or r.get("intimDt") or "").strip()
        uid = hashlib.sha256(f"{sym}|{person}|{mode}|{qty}|{val}|{trade_dt}|{filed_dt}".encode()).hexdigest()[:14]
        out.append({
            "id": uid,
            "symbol": f"{sym}.NS" if sym else "",
            "person": person,
            "category": cat,
            "action": mode,
            "qty": int(qty),
            "value_inr": val,
            "value_fmt": fmt_inr_lakhs_cr(val),
            "trade_date": trade_dt,
            "filed_date": filed_dt,
        })
    return out


def normalize_deal_rows(data, deal_type="all", symbol_filter=None):
    out = []
    filt = symbol_filter.strip().upper().replace(".NS", "").replace(".BO", "") if symbol_filter else None
    buckets = []
    if deal_type in ("all", "bulk"):
        buckets.extend(("BULK", r) for r in data.get("BULK_DEALS_DATA", []))
    if deal_type in ("all", "block"):
        buckets.extend(("BLOCK", r) for r in data.get("BLOCK_DEALS_DATA", []))
    for kind, r in buckets:
        sym = (r.get("symbol") or "").strip().upper()
        if filt and sym != filt:
            continue
        qty = float(r.get("qty") or 0)
        price = float(r.get("watp") or r.get("price") or 0)
        val = qty * price
        out.append({
            "deal_type": kind,
            "symbol": f"{sym}.NS" if sym else "",
            "client": (r.get("clientName") or "").strip(),
            "action": (r.get("buySell") or "").strip(),
            "qty": int(qty),
            "price": price,
            "value_inr": val,
            "value_fmt": fmt_inr_lakhs_cr(val),
            "date": (r.get("date") or "").strip(),
        })
    return out


def portfolio_symbols():
    port = load_json(os.path.join("trader", "portfolio.json"), {})
    return set((port.get("positions") or {}).keys())


def main():
    p = argparse.ArgumentParser(description="SEBI PIT Insider & NSE Bulk/Block Deals Tracker")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("pit", "new"):
        pp = sub.add_parser(name)
        pp.add_argument("--symbol")
        pp.add_argument("--offline")
        pp.add_argument("--json", action="store_true")

    pd = sub.add_parser("deals")
    pd.add_argument("--type", default="all", choices=["all", "bulk", "block"])
    pd.add_argument("--symbol")
    pd.add_argument("--offline")
    pd.add_argument("--json", action="store_true")

    args = p.parse_args()
    held = portfolio_symbols()

    if args.cmd in ("pit", "new"):
        if args.offline:
            data = load_json(args.offline, {})
        else:
            url = NSE_PIT_URL
            if args.symbol:
                clean = args.symbol.strip().upper().replace(".NS", "").replace(".BO", "")
                url += f"&symbol={urllib.parse.quote(clean)}"
            data = fetch_nse_json(url)
        rows = normalize_pit_rows(data, args.symbol)
        if args.cmd == "new":
            state_path = os.path.join("trader", "state", "insider.json")
            state = load_json(state_path, {"seen": []})
            seen = set(state.get("seen", []))
            rows = [r for r in rows if r["id"] not in seen]
            state["seen"] = list(seen | {r["id"] for r in rows})
            save_json(state_path, state)
        for r in rows:
            r["in_portfolio"] = r["symbol"] in held
        if args.json:
            print(json.dumps({"count": len(rows), "disclosures": rows}, indent=2))
        else:
            print(f"[SEBI PIT] {len(rows)} disclosure(s)")
            for r in rows:
                flag = " [HELD]" if r["in_portfolio"] else ""
                print(f"  {r['symbol']:14s}{flag} | {r['action']} {r['qty']:,} ({r['value_fmt']}) | {r['person']} ({r['category']}) | filed {r['filed_date']}")
        sys.exit(0 if rows else 1)

    else:
        data = load_json(args.offline, {}) if args.offline else fetch_nse_json(NSE_LARGE_DEAL_URL)
        rows = normalize_deal_rows(data, args.type, args.symbol)
        for r in rows:
            r["in_portfolio"] = r["symbol"] in held
        if args.json:
            print(json.dumps({"count": len(rows), "deals": rows}, indent=2))
        else:
            print(f"[NSE {args.type.upper()} DEALS] {len(rows)} deal(s)")
            for r in rows:
                flag = " [HELD]" if r["in_portfolio"] else ""
                print(f"  [{r['deal_type']}] {r['symbol']:14s}{flag} | {r['action']} {r['qty']:,} @ ₹{r['price']:.2f} ({r['value_fmt']}) | {r['client']}")
        sys.exit(0 if rows else 1)


if __name__ == "__main__":
    main()
