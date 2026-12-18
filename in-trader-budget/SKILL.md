---
name: in-trader-budget
description: >-
  Indian Stock Market Budget & Position Sizer (INR ₹). Sizes every NSE/BSE
  trade to your INR budget, cash buffer, and max loss per trade, estimates
  Indian statutory charges (STT, NSE txn, SEBI, stamp duty, GST), and writes
  trader/orders.json. Use when the user says "size my position", "how many
  shares can I buy", "calculate quantity", or after /in-trader-timemachine
  before /in-trader-risk.
argument-hint: "[--write] [--json]"
---

# in-trader-budget

Sizes your trade in whole shares (INR ₹) so that if your stop-loss triggers,
your loss stays within `max_loss_per_trade_inr`, while respecting your budget,
cash buffer, and `max_position_pct`.

**Not financial advice.** No trade goes through until `/in-trader-risk` passes
and you explicitly type `yes` in `/in-trader-broker`.

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/size.py" --write
python "${CLAUDE_SKILL_DIR}/size.py" --json
```
