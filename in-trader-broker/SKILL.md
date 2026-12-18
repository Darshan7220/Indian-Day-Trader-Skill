---
name: in-trader-broker
description: >-
  Indian Stock Market Order Executor (Paper Trading default + Angel One
  SmartAPI). Renders plain-INR tickets and Angel One SmartAPI placeOrder JSON
  payloads, enforces explicit 'yes' confirmation and today's in-trader-risk
  PASS fingerprint, builds flatten tickets before 15:15 IST MIS square-off,
  and logs fills to trader/state/broker.json. Use when the user says "place the
  order", "show ticket", "execute", "send to Angel One", "flatten position",
  "set up paper trading", or after /in-trader-risk passes.
argument-hint: "[show | approve | result | fill | flatten | log]"
---

# in-trader-broker

The strictest skill in the pack. An order can proceed only after **three** gates:

1. `/in-trader-risk` passed this exact order today (matched by fingerprint).
2. You typed an explicit `yes` for this exact order in chat.
3. You confirmed the execution (paper by default; Angel One SmartAPI only if `"paper": false`).

**Not financial advice.** `ticket.py` never talks to a broker API on its own.

## Paper Trading (Default) & Angel One SmartAPI Setup

- `"paper": true` is the default in `trader/config.json`.
- For Angel One SmartAPI (`smartapi-python` or REST `placeOrder`), keep credentials in environment variables (`ANGEL_API_KEY`, `ANGEL_CLIENT_ID`, `ANGEL_PIN`, `ANGEL_TOTP_SECRET`), never in chat or git.
- See `angelone_config.example.json` in this folder for the structure.

## Commands

```bash
python "${CLAUDE_SKILL_DIR}/ticket.py" show
python "${CLAUDE_SKILL_DIR}/ticket.py" approve --index 1 --reply "yes"
python "${CLAUDE_SKILL_DIR}/ticket.py" result --index 1 --status placed --broker-id AO123 --filled-qty 50 --filled-price 1320.50
python "${CLAUDE_SKILL_DIR}/ticket.py" flatten --symbol RELIANCE.NS --qty 50
```
