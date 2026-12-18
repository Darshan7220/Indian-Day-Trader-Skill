---
name: in-trader-risk
description: >-
  Indian Stock Market Risk Manager (NSE/BSE, INR). Checks every proposed order
  against your INR limits (max loss per trade, daily loss limit, trades per day,
  reward/risk, IST entry window 09:30-14:45, blocked list, no short/margin/F&O
  unless enabled) and writes PASS or BLOCK to trader/state/risk.json. Use when
  the user says "check risk", "validate my order", or after /in-trader-budget
  before /in-trader-broker.
argument-hint: "[--now 'YYYY-MM-DD HH:MM'] [--json]"
---

# in-trader-risk

Checks every proposed order in `trader/orders.json` against `trader/config.json`
and writes `PASS` or `BLOCK` (with the order's fingerprint) to
`trader/state/risk.json`. `/in-trader-broker` will not mark an order `READY`
without a `PASS` from today matching that exact fingerprint.

**Not financial advice.** No trade goes through until `/in-trader-risk` passes
and you explicitly type `yes` in `/in-trader-broker`.

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/check.py"
python "${CLAUDE_SKILL_DIR}/check.py" --json
```
