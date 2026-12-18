---
name: in-trader-scanner
description: >-
  Indian Stock Market Chart Scanner (NSE/BSE). Scans Indian equities for
  pre-market daily setups (20-day closing-high breakout, bull flag, 20-SMA
  reclaim, oversold bounce) and intraday 15-minute Opening Range Breakouts
  (09:15-09:30 IST) on 5-minute bars, then writes trader/watchlist.json for
  in-trader-news and in-trader-entry. Use when the user says "scan NSE",
  "scan Indian stocks", "find Nifty setups", "opening range breakouts",
  "scan for bull flags", "oversold NSE stocks", "build my watchlist", or at
  the start of the Indian trading day before /in-trader-news.
argument-hint: "[universe | daily | orb] [--at HH:MM]"
---

# in-trader-scanner

The Chart Scanner is the first step of an Indian intraday trade. It reads free
public NSE/BSE charts and lists stocks that match a rule. A scan is a list of
charts matching a rule, not a recommendation to buy. Most day traders lose
money; this tool does not predict the future.

**Not financial advice.** No trade goes through until `/in-trader-risk` passes
and you explicitly type `yes` in `/in-trader-broker`.

## Commandsl

```bash
python "${CLAUDE_SKILL_DIR}/scan.py" universe                     # NSE EQUITY_L.csv -> trader/universe.txt
python "${CLAUDE_SKILL_DIR}/scan.py" universe --nifty50           # Built-in Nifty 50 list
python "${CLAUDE_SKILL_DIR}/scan.py" daily                        # Pre-market daily scan -> trader/watchlist.json
python "${CLAUDE_SKILL_DIR}/scan.py" daily --symbols RELIANCE.NS,TCS.NS
python "${CLAUDE_SKILL_DIR}/scan.py" orb --at 09:45               # Intraday 15-min ORB (IST)
```

## Indian Market Defaults

- **Timezone**: `Asia/Kolkata` (IST, UTC+05:30). Market hours `09:15` to `15:30` IST.
- **Opening Range**: `09:15` to `09:30` IST (`--or-minutes 15`).
- **Filters**: `--min-price 50` (INR ₹50), `--min-volume 500000` (for `daily`).
- **Symbols**: Automatically appends `.NS` for NSE (or `.BO` with `--exchange BSE`).

## What it reads and writes

| file | what |
| --- | --- |
| `trader/universe.txt` | `SYMBOL\|Company Name` list for NSE/BSE |
| `trader/watchlist.json` | Scan hits read by `in-trader-news` and `in-trader-entry` |
| `trader/config.json` | Optional `no_entries_after` cutoff (default `14:45` IST) |
