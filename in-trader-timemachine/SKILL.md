---
name: in-trader-timemachine
description: >-
  Indian Stock Market Time Machine (NSE/BSE). Replays the rest of the IST
  session 10,000 times from the stock's own recent 5-minute bars (time-of-day
  matched, excluding short Muhurat sessions) plus every past session the ORB
  rule fired, and reports honest odds before you risk a rupee. Use when the
  user says "run time machine", "what are the odds", "backtest this setup",
  or after /in-trader-exit before /in-trader-budget.
argument-hint: "run [--trials 10000] [--seed 19] [--write]"
---

# in-trader-timemachine

Replays the rest of the IST trading session 10,000 times using the stock's
own time-of-day 5-minute bar distribution over the last ~60 sessions, plus
re-runs the same ORB rule on those historical sessions.

**Not financial advice.** A simulation is a reality check, never a promise.

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/timemachine.py" run --write
python "${CLAUDE_SKILL_DIR}/timemachine.py" run --trials 10000 --seed 19 --json
```
