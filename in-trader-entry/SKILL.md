---
name: in-trader-entry
description: >-
  Indian Stock Market Entry Timer (NSE/BSE). Watches a setup bar by bar on
  5-minute IST bars (09:15-15:30) and reports waiting, triggered, or expired,
  writing trader/entry.json when triggered. Use when the user says "watch
  RELIANCE for entry", "did it trigger", "time my entry", "check ORB trigger",
  or after /in-trader-news before /in-trader-exit.
argument-hint: "[check | watch] SYMBOL [--setup orb|level]"
---

# in-trader-entry

Watches a stock bar by bar on 5-minute IST candles and tells you the exact
moment a setup triggers (`waiting`, `triggered`, or `expired` after
`no_entries_after`, default `14:45` IST).

**Not financial advice.** No trade goes through until `/in-trader-risk` passes
and you explicitly type `yes` in `/in-trader-broker`.

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/entry.py" check RELIANCE.NS --setup orb
python "${CLAUDE_SKILL_DIR}/entry.py" check TCS.NS --setup level --level 4120.00
python "${CLAUDE_SKILL_DIR}/entry.py" watch RELIANCE.NS --setup orb --every 30
```

## What it writes

- `trader/entry.json`: Written when `status == "triggered"`, read by `/in-trader-exit`.
