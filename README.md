# Indian Day Trader Skill (NSE / BSE)

11 AI agent skills for Indian stock market (NSE/BSE) day trading: scan charts,
track corporate announcements & SEBI insider/bulk deals, time every entry and
exit in IST, replay 10,000 sessions before risking a rupee, size positions in
INR, enforce risk limits, and prepare paper or Angel One SmartAPI orders.

Free, MIT, standard-library Python 3.8+ (nothing to `pip install`).

## Install

### Claude & Claude Code

Paste this into Claude:

```text
https://github.com/Darshan7220/Indian-Day-Trader-Skill

install skill
```

Or install as a plugin in Claude Code:

```text
/plugin marketplace add Darshan7220/Indian-Day-Trader-Skill
/plugin install indian-day-trader-skill@indian-day-trader-skill
```

Claude Code namespaces plugin skills, so installed as a plugin they show up as
`/indian-day-trader-skill:in-trader-scanner` and so on. Copy the folders instead
if you want plain `/in-trader-scanner`:

```bash
git clone https://github.com/Darshan7220/Indian-Day-Trader-Skill.git
cp -r Indian-Day-Trader-Skill/in-trader-* ~/.claude/skills/
```

Project-local instead of global: copy the same folders into your repo's
`.claude/skills/`. No Claude Code at all? Paste any single `SKILL.md` at the
top of a chat and it runs as a mode (you lose the Python tools, but the method works).

### Google Antigravity

Clone the repository and copy the `in-trader-*` skill folders into your Antigravity skills directory:

- **Global (all projects):** `~/.agents/skills/` (or `~/.gemini/config/skills/`)
- **Project-local (single workspace):** `.agents/skills/` in your project root

**macOS / Linux:**

```bash
git clone https://github.com/Darshan7220/Indian-Day-Trader-Skill.git
mkdir -p ~/.agents/skills
cp -r Indian-Day-Trader-Skill/in-trader-* ~/.agents/skills/
```

**Windows (PowerShell):**

```powershell
git clone https://github.com/Darshan7220/Indian-Day-Trader-Skill.git
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.agents\skills" | Out-Null
Copy-Item -Recurse -Force "Indian-Day-Trader-Skill\in-trader-*" "$env:USERPROFILE\.agents\skills\"
```

Open a new conversation in Antigravity and the 11 `in-trader-*` skills will be discovered automatically.

> **Requirements:** Python 3.8 or newer (`python --version`). Nothing to `pip install`.

## Quick Start

Once installed, trigger any skill by slash command or natural language in Claude Code or Antigravity:

- **Scan the market:** `/in-trader-scanner` or *"Scan NSE for opening range breakouts"*
- **Check news & filings:** `/in-trader-news` or *"Check news and corporate announcements on RELIANCE"*
- **Research fundamentals:** `/in-trader-analyst` or *"Check quarterly results for TCS"*
- **Track insider & bulk deals:** `/in-trader-insider` or *"Show today's SEBI PIT insider trades and NSE bulk deals"*
- **Full trade workflow:** `scanner -> news -> entry -> exit -> timemachine -> budget -> risk -> broker`

> **Tip:** Paper trading (`"paper": true`) is enabled by default in `in-trader-budget/config.example.json`. Copy/customize your budget & risk settings inside your working `trader/` folder as prompted by `/in-trader-budget` and `/in-trader-risk`.

## The Eleven Skills

| command | job | what it does |
| --- | --- | --- |
| `/in-trader-scanner` | Chart Scanner | Scans NSE/BSE equities (`EQUITY_L.csv` / Nifty 50) for daily setups & 15-min IST ORB breakouts. |
| `/in-trader-news` | News & Corporate Monitor | Tracks Yahoo Finance India RSS & NSE Corporate Announcements (results, dividends, orders, SEBI notices). |
| `/in-trader-entry` | Entry Timer | Watches a setup bar by bar on 5-min IST candles (`waiting` / `triggered` / `expired`). |
| `/in-trader-exit` | Exit Planner | Sets stop (`or-mid`, `or-low`, `pct`, `atr`, `price`), target (`1R`/`2R`), and `15:15` IST flat-by before MIS auto-square-off. |
| `/in-trader-timemachine` | Time Machine | Replays the rest of the IST session 10,000 times + historical ORB backtest before you risk ₹1. |
| `/in-trader-budget` | Budget Manager (INR) | Sizes whole shares in ₹ to your budget & max loss, and estimates STT, NSE txn, SEBI, stamp duty & GST. |
| `/in-trader-risk` | Risk Manager (INR) | Validates every order against INR limits, IST window (`09:30`-`14:45`), blocked list, and no short/margin/F&O by default. |
| `/in-trader-broker` | Order Executor | Paper trading by default + Angel One SmartAPI `placeOrder` (`ROBO`/`NORMAL`) payload; requires risk `PASS` + explicit `yes`. |
| `/in-trader-alerts` | Price & IST Alerts | Checks NSE market clock/holidays and rings once on stop, target, and `15:15` IST MIS flatten reminder. |
| `/in-trader-analyst` | Fundamentals Analyst | Summarizes quarterly Revenue, PAT, EBIT in ₹ Crores, EPS, P/E, ROE, and QoQ growth. |
| `/in-trader-insider` | Insider & Bulk Deals | Tracks public SEBI PIT insider disclosures (Promoters/Directors/KMPs) & NSE Bulk/Block Deals. |

## Pipeline

```text
scanner -> news -> entry -> exit -> timemachine -> budget -> risk -> broker   (one trade)
alerts: stop, target, flat by 15:15 IST                                       (while open)
news / analyst / insider                                                      (research)
```

## Run Offline Tests

```bash
python -m unittest discover -s tests -v
```

## Fine Print

- **Not financial advice.** Software that reads public data and does arithmetic.
- **Paper first.** `"paper": true` is the default in `in-trader-budget/config.example.json`.
- **No trade without `yes`.** `in-trader-broker/ticket.py` never talks to a broker API; it only prepares tickets after `/in-trader-risk` passes and you type `yes`.
- **Angel One SmartAPI keys** belong in environment variables (`ANGEL_API_KEY`, `ANGEL_CLIENT_ID`, `ANGEL_PIN`, `ANGEL_TOTP_SECRET`), never in chat.
