import argparse
import datetime
import json
import os
import tempfile
import unittest

from _load import load

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def make_yahoo_5m_payload(sessions_days=25, breakout_today=True):
    """Generate synthetic 5-min IST bars (09:15 to 15:25) for N trading days."""
    timestamps = []
    opens, highs, lows, closes, vols = [], [], [], [], []
    base_day = datetime.date(2026, 10, 1)
    day_count = 0
    cur = base_day
    while day_count < sessions_days:
        if cur.weekday() < 5:
            dt = datetime.datetime.combine(cur, datetime.time(9, 15), tzinfo=IST)
            px = 1300.0
            for bar_idx in range(75):  # 09:15 to 15:25
                bdt = dt + datetime.timedelta(minutes=5 * bar_idx)
                timestamps.append(int(bdt.timestamp()))
                if day_count == sessions_days - 1 and breakout_today and bar_idx == 3:
                    # 09:30 bar breaks out above OR high (~1308)
                    o, h, l, c = 1306.0, 1322.0, 1305.0, 1320.5
                else:
                    delta = ((bar_idx % 5) - 2) * 1.2
                    o = px
                    c = round(px + delta, 2)
                    h = round(max(o, c) + 2.0, 2)
                    l = round(min(o, c) - 2.0, 2)
                    px = c
                opens.append(o)
                highs.append(h)
                lows.append(l)
                closes.append(c)
                vols.append(25000)
            day_count += 1
        cur += datetime.timedelta(days=1)

    last_date = datetime.datetime.fromtimestamp(timestamps[-1], tz=datetime.timezone.utc).astimezone(IST).date()
    payload = {
        "chart": {
            "result": [{
                "meta": {"regularMarketPrice": closes[-1]},
                "timestamp": timestamps,
                "indicators": {"quote": [{"open": opens, "high": highs, "low": lows, "close": closes, "volume": vols}]},
            }]
        }
    }
    return payload, last_date


class TestIndianTradingPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_cwd = os.getcwd()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.orig_cwd)
        self.tmp.cleanup()

    def test_scanner_universe_and_orb(self):
        scan = load("in-trader-scanner", "scan")
        csv_text = "SYMBOL,NAME OF COMPANY,SERIES\nRELIANCE,Reliance Industries,EQ\nBADTEST,Test Stock,BE\nTCS,Tata Consultancy Services,EQ\n"
        rows = scan.parse_nse_equity_csv(csv_text)
        self.assertEqual(rows, [("RELIANCE.NS", "Reliance Industries"), ("TCS.NS", "Tata Consultancy Services")])

        yahoo_data, last_date = make_yahoo_5m_payload(sessions_days=25, breakout_today=True)
        bars = scan.extract_bars(yahoo_data)
        target_dt = datetime.datetime.combine(last_date, datetime.time(9, 30), tzinfo=IST)
        hit = scan.scan_orb_symbol("RELIANCE.NS", bars, target_dt, 15, 50.0, 0)
        self.assertIsNotNone(hit)
        self.assertEqual(hit["symbol"], "RELIANCE.NS")
        self.assertGreater(hit["close"], hit["or_high"])

    def test_news_tagging_and_offline(self):
        news = load("in-trader-news", "news")
        self.assertIn("results", news.tag_headline("Board meeting for Q2 quarterly results"))
        self.assertIn("deal_order", news.tag_headline("Company wins Rs 500 Cr EPC contract"))

        fx = os.path.join(self.tmp.name, "news.json")
        with open(fx, "w", encoding="utf-8") as fh:
            json.dump([{"symbol": "RELIANCE", "title": "Q2 financial results declared", "ts": 0}], fh)
        items = news.load_offline(fx, ["RELIANCE.NS"])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["symbol"], "RELIANCE.NS")

    def test_full_order_pipeline_and_broker_gates(self):
        entry_mod = load("in-trader-entry", "entry")
        exit_mod = load("in-trader-exit", "exit")
        tm_mod = load("in-trader-timemachine", "timemachine")
        budget_mod = load("in-trader-budget", "size")
        risk_mod = load("in-trader-risk", "check")
        broker_mod = load("in-trader-broker", "ticket")
        alerts_mod = load("in-trader-alerts", "alerts")

        yahoo_data, last_date = make_yahoo_5m_payload(sessions_days=25, breakout_today=True)
        fx_5m = os.path.join(self.tmp.name, "rel_5m.json")
        with open(fx_5m, "w", encoding="utf-8") as fh:
            json.dump(yahoo_data, fh)

        # 1. Entry
        bars = entry_mod.fetch_5m_bars("RELIANCE.NS", offline=fx_5m)
        now_entry = datetime.datetime.combine(last_date, datetime.time(9, 40), tzinfo=IST)
        ent = entry_mod.evaluate_entry("RELIANCE.NS", bars, now_entry, setup="orb")
        self.assertEqual(ent["status"], "triggered")
        os.makedirs("trader", exist_ok=True)
        with open(os.path.join("trader", "entry.json"), "w", encoding="utf-8") as fh:
            json.dump(ent, fh)

        # 2. Exit plan
        plan_args = argparse.Namespace(
            symbol=None, setup=None, entry=None, entry_time=None, entry_date=None,
            or_high=None, or_low=None, stop="or-mid", target="2R", flat_by="15:15", offline=None,
        )
        plan = exit_mod.build_plan(plan_args)
        self.assertEqual(plan["flat_by"], "15:15")
        self.assertLess(plan["stop"], plan["entry"])
        self.assertGreater(plan["target"], plan["entry"])

        # 3. Time Machine
        tm_bars = tm_mod.fetch_bars("RELIANCE.NS", offline=fx_5m)
        sessions = tm_mod.group_sessions(tm_bars, exclude_date=last_date)
        self.assertGreaterEqual(len(sessions), 20)
        slots, pool = tm_mod.build_tod_pool(sessions, plan["entry_time"], plan["flat_by"])
        mc = tm_mod.run_monte_carlo(plan["entry"], plan["stop"], plan["target"], slots, pool, trials=500, seed=19)
        self.assertEqual(mc["trials"], 500)

        # 4. Budget sizing
        cfg = {"budget": 100000, "max_loss_per_trade_inr": 1000, "paper": True}
        order = budget_mod.size_order(plan, cfg)
        self.assertGreater(order["qty"], 0)
        self.assertLessEqual(order["max_loss_inr"], 1000.0)
        with open(os.path.join("trader", "orders.json"), "w", encoding="utf-8") as fh:
            json.dump({"currency": "INR", "orders": [order]}, fh)

        # 5. Risk check PASS
        res_pass = risk_mod.check_order(order, cfg, now_entry, None)
        self.assertEqual(res_pass["verdict"], "PASS")
        os.makedirs(os.path.join("trader", "state"), exist_ok=True)
        with open(os.path.join("trader", "state", "risk.json"), "w", encoding="utf-8") as fh:
            json.dump({"date": last_date.strftime("%Y-%m-%d"), "results": [res_pass]}, fh)

        # 6. Broker gates: READY, explicit 'yes' check, Angel One payload
        ready, _ = broker_mod.is_ready(order, {"results": [res_pass]}, last_date.strftime("%Y-%m-%d"))
        self.assertTrue(ready)
        self.assertTrue(broker_mod.is_explicit_yes("yes"))
        self.assertFalse(broker_mod.is_explicit_yes("ok"))
        ao_payload = broker_mod.build_angelone_payload(order)
        self.assertEqual(ao_payload["tradingsymbol"], "RELIANCE-EQ")
        self.assertEqual(ao_payload["variety"], "ROBO")
        self.assertEqual(ao_payload["producttype"], "INTRADAY")

        # 7. Alerts clock (holiday vs open)
        hol_st, _ = alerts_mod.market_status(datetime.datetime(2026, 1, 26, 10, 0, tzinfo=IST))
        self.assertEqual(hol_st, "HOLIDAY")
        open_st, _ = alerts_mod.market_status(datetime.datetime(2026, 10, 19, 10, 0, tzinfo=IST))
        self.assertEqual(open_st, "OPEN")

    def test_analyst_and_insider(self):
        analyst = load("in-trader-analyst", "facts")
        insider = load("in-trader-insider", "insider")

        summary_fx = {
            "quoteSummary": {
                "result": [{
                    "summaryDetail": {"marketCap": {"raw": 18000000000000}, "trailingPE": {"raw": 28.5}},
                    "defaultKeyStatistics": {"trailingEps": {"raw": 105.2}},
                    "financialData": {"returnOnEquity": {"raw": 0.16}, "debtToEquity": {"raw": 35.0}, "operatingMargins": {"raw": 0.14}},
                    "incomeStatementHistoryQuarterly": {
                        "incomeStatementHistory": [
                            {"endDate": {"fmt": "2026-09-30"}, "totalRevenue": {"raw": 2400000000000}, "netIncome": {"raw": 190000000000}, "ebit": {"raw": 320000000000}},
                            {"endDate": {"fmt": "2026-06-30"}, "totalRevenue": {"raw": 2200000000000}, "netIncome": {"raw": 175000000000}, "ebit": {"raw": 300000000000}},
                        ]
                    },
                }]
            }
        }
        facts = analyst.parse_summary("RELIANCE.NS", summary_fx)
        self.assertEqual(facts["market_cap_cr"], 1800000.0)
        self.assertGreater(facts["qoq_revenue_growth_pct"], 0)

        pit_fx = {"data": [{"symbol": "RELIANCE", "acqName": "Promoter Group", "personCategory": "Promoters", "tdpTransactionType": "Buy", "secAcq": "10000", "secVal": "13200000", "acqfromDt": "16-Oct-2026", "date": "17-Oct-2026"}]}
        pit_rows = insider.normalize_pit_rows(pit_fx)
        self.assertEqual(len(pit_rows), 1)
        self.assertEqual(pit_rows[0]["symbol"], "RELIANCE.NS")
        self.assertEqual(pit_rows[0]["value_fmt"], "₹1.32 Cr")

        deal_fx = {"BULK_DEALS_DATA": [{"symbol": "TCS", "clientName": "Morgan Stanley", "buySell": "BUY", "qty": "50000", "watp": "4100", "date": "16-Oct-2026"}], "BLOCK_DEALS_DATA": []}
        deals = insider.normalize_deal_rows(deal_fx, deal_type="bulk")
        self.assertEqual(len(deals), 1)
        self.assertEqual(deals[0]["deal_type"], "BULK")
        self.assertEqual(deals[0]["value_fmt"], "₹20.50 Cr")


if __name__ == "__main__":
    unittest.main()
