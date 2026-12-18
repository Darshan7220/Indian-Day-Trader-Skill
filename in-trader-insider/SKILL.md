---
name: in-trader-insider
description: >-
  Indian Stock Market Insider & Institutional Deals Tracker (SEBI PIT + NSE
  Bulk/Block Deals). Reads public SEBI Prohibition of Insider Trading (PIT)
  disclosures (Promoters, Directors, KMPs) and NSE Bulk & Block Deals, alerts
  once per new filing, formats values in INR Lakhs/Crores, and flags trades in
  stocks you hold. Use when the user says "insider trades", "promoter buying",
  "bulk deals", "block deals", "SEBI PIT filings", or "who bought today on NSE".
argument-hint: "[pit | new | deals] [--symbol SYM]"
---

# in-trader-insider

The Indian-market counterpart to `trader-pelosi`: reads public **SEBI PIT
(Prohibition of Insider Trading)** disclosures and **NSE Bulk & Block Deals**
directly from NSE's public disclosure endpoints.

There is no inside information here: only public SEBI/NSE filings, read
quickly. **Not financial advice.**

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/insider.py" pit --symbol RELIANCE
python "${CLAUDE_SKILL_DIR}/insider.py" new                    # alerts once per new filing
python "${CLAUDE_SKILL_DIR}/insider.py" deals --type bulk      # NSE Bulk / Block deals
```
