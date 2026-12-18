---
name: in-trader-news
description: >-
  Indian Stock Market News & Corporate Announcements Monitor. Tracks breaking
  news and NSE corporate announcements (quarterly results, board meetings,
  dividends, order wins, SEBI/RBI notices, SAST/pledge filings) for stocks on
  your watchlist in IST. Use when the user says "check news on RELIANCE",
  "any corporate announcements", "why is TCS moving", "earnings this week",
  or after /in-trader-scanner before /in-trader-entry.
argument-hint: "[--tickers SYM1,SYM2] [--hours 24]"
---

# in-trader-news

Checks headlines and NSE corporate announcements before you enter a day trade,
so you do not walk blindly into quarterly results, board meetings, or
regulatory notices.

**Not financial advice.**

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/news.py" --tickers RELIANCE.NS,TCS.NS --hours 24
python "${CLAUDE_SKILL_DIR}/news.py" --hours 12           # reads trader/watchlist.json
```

## Catalyst Tags

- `results`: Quarterly results, board meetings, financial statements
- `dividend_corp_action`: Dividend, bonus, split, buyback, rights issue
- `deal_order`: Order wins, MoUs, acquisitions, demergers
- `regulatory`: SEBI, RBI, NCLT, GST, notices
- `insider_pledge`: SAST, promoter pledge, bulk/block deals
