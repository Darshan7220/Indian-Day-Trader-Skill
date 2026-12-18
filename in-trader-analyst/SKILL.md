---
name: in-trader-analyst
description: >-
  Indian Stock Market Earnings & Fundamentals Analyst (NSE/BSE). Reads
  quarterly financial results (Revenue, Net Profit/PAT, EBIT in INR Crores,
  EPS, P/E, ROE, Debt/Equity, QoQ growth) for NSE/BSE stocks. Use when the
  user says "check quarterly results for TCS", "fundamentals of RELIANCE",
  "revenue and profit growth", or when researching an Indian stock.
argument-hint: "SYMBOL [--json]"
---

# in-trader-analyst

Summarizes quarterly Revenue, PAT (Net Profit), and key ratios in **INR Crores**
(`1 Cr = ₹1,00,00,000`) for NSE/BSE stocks.

**Not financial advice.**

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/facts.py" RELIANCE.NS
python "${CLAUDE_SKILL_DIR}/facts.py" TCS.NS --json
```
