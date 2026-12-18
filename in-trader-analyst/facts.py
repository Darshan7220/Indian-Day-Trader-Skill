#!/usr/bin/env python3
"""Earnings & Fundamentals Analyst for in-trader-analyst (NSE/BSE, INR Crores).
Standard library only. Never places orders.

    python facts.py RELIANCE.NS
    python facts.py TCS.NS --offline fixtures/tcs_facts.json --json
"""

import argparse
import gzip
import json
import sys
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
YAHOO_SUMMARY = "https://query1.finance.yahoo.com/v10/finance/quoteSummary/{symbol}?modules=incomeStatementHistoryQuarterly,financialData,defaultKeyStatistics,summaryDetail"
CRORE = 1e7


def norm_symbol(sym):
    s = sym.strip().upper()
    return s if (s.endswith(".NS") or s.endswith(".BO")) else f"{s}.NS"


def to_crores(val):
    if val is None:
        return None
    return round(float(val) / CRORE, 2)


def raw_val(obj):
    if isinstance(obj, dict):
        return obj.get("raw")
    return obj


def parse_summary(symbol, data):
    res = data.get("quoteSummary", {}).get("result")
    if not res:
        raise ValueError(f"No fundamental data found for {symbol}.")
    r0 = res[0]
    fin = r0.get("financialData", {})
    stats = r0.get("defaultKeyStatistics", {})
    summary = r0.get("summaryDetail", {})
    inc = r0.get("incomeStatementHistoryQuarterly", {}).get("incomeStatementHistory", [])

    quarters = []
    for q in inc[:4]:
        end_dt = q.get("endDate", {}).get("fmt", "")
        rev = to_crores(raw_val(q.get("totalRevenue")))
        pat = to_crores(raw_val(q.get("netIncome")))
        ebit = to_crores(raw_val(q.get("ebit")))
        quarters.append({
            "period_end": end_dt,
            "revenue_cr": rev,
            "pat_cr": pat,
            "ebit_cr": ebit,
        })

    qoq_rev = None
    if len(quarters) >= 2 and quarters[0]["revenue_cr"] and quarters[1]["revenue_cr"]:
        qoq_rev = round(((quarters[0]["revenue_cr"] - quarters[1]["revenue_cr"]) / abs(quarters[1]["revenue_cr"])) * 100.0, 2)

    qoq_pat = None
    if len(quarters) >= 2 and quarters[0]["pat_cr"] is not None and quarters[1]["pat_cr"]:
        qoq_pat = round(((quarters[0]["pat_cr"] - quarters[1]["pat_cr"]) / abs(quarters[1]["pat_cr"])) * 100.0, 2)

    return {
        "symbol": symbol,
        "currency": "INR",
        "market_cap_cr": to_crores(raw_val(summary.get("marketCap"))),
        "trailing_pe": raw_val(summary.get("trailingPE")),
        "eps_ttm": raw_val(stats.get("trailingEps")),
        "roe_pct": round(float(raw_val(fin.get("returnOnEquity"))) * 100.0, 2) if raw_val(fin.get("returnOnEquity")) is not None else None,
        "debt_to_equity": raw_val(fin.get("debtToEquity")),
        "operating_margin_pct": round(float(raw_val(fin.get("operatingMargins"))) * 100.0, 2) if raw_val(fin.get("operatingMargins")) is not None else None,
        "qoq_revenue_growth_pct": qoq_rev,
        "qoq_pat_growth_pct": qoq_pat,
        "quarters": quarters,
    }


def fetch_summary(symbol, offline=None):
    if offline:
        with open(offline, encoding="utf-8") as fh:
            data = json.load(fh)
        return parse_summary(symbol, data)
    url = YAHOO_SUMMARY.format(symbol=urllib.parse.quote(symbol))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        data = json.loads(raw.decode("utf-8", errors="replace"))
    return parse_summary(symbol, data)


def main():
    p = argparse.ArgumentParser(description="NSE/BSE Quarterly Fundamentals Analyst")
    p.add_argument("symbol")
    p.add_argument("--offline", help="Offline quoteSummary JSON fixture")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    sym = norm_symbol(args.symbol)
    try:
        facts = fetch_summary(sym, args.offline)
    except Exception as exc:
        print(f"Error fetching {sym}: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(facts, indent=2))
    else:
        print(f"[ANALYST] {facts['symbol']} | MCap: ₹{facts['market_cap_cr']} Cr | P/E: {facts['trailing_pe']} | EPS: ₹{facts['eps_ttm']} | ROE: {facts['roe_pct']}%")
        print(f"  QoQ Rev: {facts['qoq_revenue_growth_pct']}% | QoQ PAT: {facts['qoq_pat_growth_pct']}% | Op Margin: {facts['operating_margin_pct']}%")
        for q in facts["quarters"]:
            print(f"  {q['period_end']}: Rev ₹{q['revenue_cr']} Cr | PAT ₹{q['pat_cr']} Cr")
    sys.exit(0)


if __name__ == "__main__":
    main()
