---
name: in-trader-exit
description: >-
  Indian Stock Market Exit Planner (NSE/BSE). Sets your stop-loss (or-mid,
  or-low, price, pct, or ATR) and target (1R, 1.5R, 2R, or price) BEFORE you
  enter, plus flat-by time (default 15:15 IST before MIS auto-square-off).
  Writes trader/plan.json. Use when the user says "plan my exit", "where is
  my stop and target", "set stop loss", or after /in-trader-entry before
  /in-trader-timemachine.
argument-hint: "[plan | show] [--stop or-mid] [--target 2R] [--write]"
---

# in-trader-exit

Sets your stop-loss, target, and flat-by time before you risk a rupee.
Defaults to `flat_by: "15:15"` IST so you exit cleanly before Indian brokers
(such as Angel One) trigger MIS auto-square-off around 15:15-15:20 IST.

**Not financial advice.** No trade goes through until `/in-trader-risk` passes
and you explicitly type `yes` in `/in-trader-broker`.

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/exit.py" plan --stop or-mid --target 2R --write
python "${CLAUDE_SKILL_DIR}/exit.py" plan --symbol RELIANCE.NS --entry 1320.50 --or-high 1318.00 --or-low 1304.00 --write
python "${CLAUDE_SKILL_DIR}/exit.py" show
```
