import json
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import MethodType
from decimal import Decimal
from unittest.mock import patch

import hunterx_local_agent as agent_module
from hunterx_local_agent import Engine, atomic_write_json, build_entry_audit, operative_exit_target_bps, trade_entry_audit_fields


class ParallelMarketFeedTests(unittest.TestCase):
    def test_six_market_feeds_are_fetched_concurrently_with_bounded_workers(self):
        engine = Engine.__new__(Engine)
        guard = threading.Lock()
        active = 0
        peak = 0

        def fake_pair_rows(self, symbol, session=None):
            nonlocal active, peak
            with guard:
                active += 1
                peak = max(peak, active)
            time.sleep(0.04)
            with guard:
                active -= 1
            return [{"symbol": symbol}]

        engine.pair_rows = MethodType(fake_pair_rows, engine)
        bridge, targets = engine.fetch_market_feeds(
            ["PCOCK", "PNS", "DEX", "LEND", "HEX"]
        )

        self.assertEqual(bridge, [{"symbol": "WPLS"}])
        self.assertEqual(
            list(targets),
            ["PCOCK", "PNS", "DEX", "LEND", "HEX"],
        )
        self.assertEqual(
            [targets[symbol][0]["symbol"] for symbol in targets],
            ["PCOCK", "PNS", "DEX", "LEND", "HEX"],
        )
        self.assertGreater(peak, 1, "feed reads should overlap rather than serialize")
        self.assertLessEqual(peak, 6, "the worker pool must remain bounded")
        self.assertGreaterEqual(engine.market_feed_duration_ms, 0)

    def test_single_target_fetch_still_returns_wpls_bridge_feed(self):
        engine = Engine.__new__(Engine)
        engine.pair_rows = MethodType(
            lambda self, symbol, session=None: [{"symbol": symbol}], engine
        )

        bridge, targets = engine.fetch_market_feeds(["PNS"])

        self.assertEqual(bridge[0]["symbol"], "WPLS")
        self.assertEqual(targets, {"PNS": [{"symbol": "PNS"}]})



class PersistenceAndTradeAuditTests(unittest.TestCase):
    def test_concurrent_atomic_json_writes_leave_valid_file_and_no_shared_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "market-history.json"
            barrier = threading.Barrier(4)

            def write(index):
                barrier.wait()
                atomic_write_json(path, {"writer": index, "samples": [index] * 50})

            with ThreadPoolExecutor(max_workers=4) as workers:
                list(workers.map(write, range(4)))

            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn(stored["writer"], range(4))
            self.assertEqual(stored["samples"], [stored["writer"]] * 50)
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_entry_audit_keeps_regime_allocation_and_market_provenance_json_safe(self):
        audit = build_entry_audit({
            "target": "PCOCK",
            "dexId": "pulsex",
            "pairAddress": "0xpool",
            "liquidity": Decimal("50000"),
            "volume5m": Decimal("200"),
            "pressure": Decimal("0.7"),
            "rankScore": Decimal("0.84"),
            "route": {"tokens": ["WPLS", "PCOCK"], "pairs": ["0xpool"], "fees": [2500]},
        }, "NORMAL", 90, 123456, "AUTOPILOT", True)

        self.assertEqual(audit["entry_regime"], "NORMAL")
        self.assertEqual(audit["entry_pct"], 90)
        self.assertEqual(audit["entry_quote_inventory_raw"], "123456")
        self.assertEqual(audit["entry_trigger"], "AUTOPILOT")
        self.assertTrue(audit["entry_autopilot_armed"])
        self.assertEqual(audit["entry_market_snapshot"]["liquidity"], "50000")
        self.assertEqual(audit["entry_market_snapshot"]["routePairs"], ["0xpool"])
        persisted = trade_entry_audit_fields({**audit, "entry_tx": "0xentry",
            "route": {"tokens": ["WPLS", "PCOCK"], "pairs": ["0xpool"], "fees": [2500]}})
        self.assertEqual(persisted["entry_regime"], "NORMAL")
        self.assertEqual(persisted["entry_tx"], "0xentry")
        self.assertEqual(persisted["entry_route"]["tokens"], ["WPLS", "PCOCK"])
        json.dumps(persisted)

    def test_completed_trade_journal_restores_only_the_same_wallet(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trade-history.json"
            with patch.object(agent_module, "TRADE_HISTORY_PATH", path):
                writer = Engine.__new__(Engine)
                writer.address = "0xabc"
                writer.trade_history = []
                writer.trade_history_lock = threading.Lock()
                writer.pls_usd_price = None
                writer.pls_usd_price_updated_at = 0
                writer.wallet_usd_prices = {}
                writer.log = lambda *args: None
                writer.record_completed_trade({
                    "side": "CASH_OUT", "target": "PCOCK",
                    "entry_regime": "NORMAL", "entry_pct": 90,
                    "entry_tx": "0xentry", "tx": "0xsale"
                })

                restored = Engine.__new__(Engine)
                restored.address = "0xabc"
                restored.trade_history = []
                restored.log = lambda *args: None
                restored.load_trade_history()
                self.assertEqual(restored.last_trade["entry_tx"], "0xentry")
                self.assertEqual(restored.last_trade["tx"], "0xsale")
                self.assertEqual(len(restored.trade_history), 1)

                other_wallet = Engine.__new__(Engine)
                other_wallet.address = "0xdef"
                other_wallet.trade_history = []
                other_wallet.log = lambda *args: None
                other_wallet.load_trade_history()
                self.assertIsNone(other_wallet.last_trade)
                self.assertEqual(other_wallet.trade_history, [])

    def test_trade_ledger_keeps_all_time_count_and_usd_net_when_detail_rows_roll(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trade-history.json"
            with patch.object(agent_module, "TRADE_HISTORY_PATH", path):
                writer = Engine.__new__(Engine)
                writer.address = "0xabc"
                writer.trade_history = []
                writer.trade_history_lock = threading.Lock()
                writer.pls_usd_price = Decimal("0.50")
                writer.pls_usd_price_updated_at = time.time()
                writer.wallet_usd_prices = {}
                writer.trade_history_total_count = 0
                writer.trade_history_count_exact = True
                writer.trade_history_tracking_since = time.time() - 60
                writer.trade_history_totals_by_quote = {}
                writer.wallet_usd_prices = {}
                writer.pls_usd_price = Decimal("0.50")
                writer.pls_usd_price_updated_at = time.time()
                writer.log = lambda *args: None
                for index in range(53):
                    self.assertTrue(writer.record_completed_trade({
                        "side": "SELL", "target": "PNS", "quote_asset": "WPLS",
                        "realized_quote_profit": "12.0",
                        "realized_net_quote_profit": "10.0",
                        "entry_tx": "0xentry{}".format(index),
                        "tx": "0xsale{}".format(index)
                    }))

                stored = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(stored["schema"], 2)
                self.assertEqual(stored["totalCount"], 53)
                self.assertEqual(len(stored["records"]), 50)
                self.assertEqual(stored["records"][-1]["trade"]["trade_number"], 53)
                self.assertEqual(stored["records"][-1]["trade"]["realized_net_profit_usd"], "5.00")
                self.assertEqual(stored["totalsByQuote"]["WPLS"]["count"], 53)
                self.assertEqual(stored["totalsByQuote"]["WPLS"]["net"], "530.0")
                self.assertEqual(stored["totalsByQuote"]["WPLS"]["usdNet"], "265.00")

                restored = Engine.__new__(Engine)
                restored.address = "0xabc"
                restored.log = lambda *args: None
                restored.load_trade_history()
                self.assertEqual(restored.trade_history_total_count, 53)
                self.assertTrue(restored.trade_history_count_exact)
                self.assertEqual(len(restored.trade_history), 50)
                self.assertEqual(restored.last_trade["trade_number"], 53)
                self.assertEqual(restored.trade_history_totals_by_quote["WPLS"]["usdNet"], "265.00")

    def test_wallet_usd_prices_use_highest_liquidity_live_pair_and_wpls_proxy(self):
        engine = Engine.__new__(Engine)
        engine.wallet_usd_prices = {}
        engine.pls_usd_price = None
        engine.pls_usd_price_updated_at = 0
        bridge = [
            {"priceUsd": "0.000004", "liquidity": Decimal("1000"), "volume5m": Decimal("100"),
             "pairAddress": "0xlow", "dexId": "venue-a"},
            {"priceUsd": "0.000005", "liquidity": Decimal("5000"), "volume5m": Decimal("200"),
             "pairAddress": "0xhigh", "dexId": "venue-b"},
        ]
        targets = {"PNS": [
            {"priceUsd": "0.001", "liquidity": Decimal("2000"), "volume5m": Decimal("10"),
             "pairAddress": "0xpns-low", "dexId": "venue-a"},
            {"priceUsd": "0.002", "liquidity": Decimal("8000"), "volume5m": Decimal("20"),
             "pairAddress": "0xpns-high", "dexId": "venue-b"},
        ]}
        prices = engine.update_wallet_usd_prices(bridge, targets)
        self.assertEqual(engine.pls_usd_price, Decimal("0.000005"))
        self.assertEqual(prices["PLS"]["priceUsd"], "0.000005")
        self.assertEqual(prices["WPLS"]["basis"], "WPLS_POOL_SPOT_PROXY")
        self.assertEqual(prices["PNS"]["priceUsd"], "0.002")
        self.assertEqual(prices["PNS"]["pool"], "0xpns-high")

    def test_exit_policy_reports_the_rule_that_actually_controls_the_floor(self):
        self.assertEqual(operative_exit_target_bps(
            "RECOVERY_PLUS_0_38_AFTER_30M_NET_OF_GAS", 10113, True), 10038)
        self.assertEqual(operative_exit_target_bps(
            "MAX_HOLD_30M_BREAKEVEN_AFTER_GAS", 10150, False), 10000)
        self.assertEqual(operative_exit_target_bps(
            "STANDARD_TAKE_PROFIT_NET_OF_ESTIMATED_GAS", 10150, False), 10150)


class StartupAndDipSignalTests(unittest.TestCase):
    def test_hourly_dip_signal_matches_flattening_screenshot_pattern(self):
        sample = {
            "r1h": -9.16,
            "r5": -0.04,
            "pressure": 0.58,
            "buys": 4,
            "txns": 7,
        }
        self.assertTrue(agent_module.dip_recovery_signal(sample))

    def test_hourly_dip_signal_rejects_a_continuing_selloff(self):
        sample = {
            "r1h": -9.16,
            "r5": -1.25,
            "pressure": 0.58,
            "buys": 4,
            "txns": 7,
        }
        self.assertFalse(agent_module.dip_recovery_signal(sample))

    def test_hourly_dip_signal_requires_real_buy_flow(self):
        sample = {
            "r1h": -9.16,
            "r5": -0.04,
            "pressure": 0.54,
            "buys": 4,
            "txns": 7,
        }
        self.assertFalse(agent_module.dip_recovery_signal(sample))


if __name__ == "__main__":
    unittest.main()
