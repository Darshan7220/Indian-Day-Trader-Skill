---
name: in-trader-alerts
description: >-
  Indian Stock Market Price & IST Session Alerts (NSE/BSE). Checks NSE market
  hours and holidays, sets stop, target, and 15:15 IST MIS flat-by alerts from
  trader/plan.json, and rings once when triggered. Use when the user says
  "alert me when RELIANCE hits", "set stop and target alerts", "is NSE open",
  or after /in-trader-broker while a trade is open.
argument-hint: "[clock | add --from-plan | check]"
---

# in-trader-alerts

Tracks NSE/BSE market status (IST `09:15`-`15:30` and NSE holidays), price
alerts, and `15:15` IST MIS flatten reminders.

**Not financial advice.**

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/alerts.py" clock
python "${CLAUDE_SKILL_DIR}/alerts.py" add --from-plan
python "${CLAUDE_SKILL_DIR}/alerts.py" check
```
