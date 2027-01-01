import threading
import time
import unittest
from decimal import Decimal
from unittest.mock import patch
from pathlib import Path
import json
import tempfile
import hunterx_local_agent as agent_module

from hunterx_local_agent import (
    AGENT_VERSION,
    LOW_VOLUME_TARGET_STRONG_BPS,
    LOW_VOLUME_TARGET_WEAK_BPS,
    TP_ADAPTIVE_FLOOR_BPS,
    TP_ADAPTIVE_MID_BPS,
    TP_BPS,
    TRAIL_GIVEBACK_BPS,
    TRAIL_LOCK_PROFIT_BPS,
    TRAIL_START_PROFIT_BPS,
    Engine,
)


def bare_engine():
    engine = Engine.__new__(Engine)
    engine.lock = threading.RLock()
    engine.events = []
    engine.last_update = time.time()
    engine.position = {
        "wallet": "0x0000000000000000000000000000000000000001",
        "target": "PNS",
        "quote_asset": "WPLS",
        "amount_raw": "100",
        "cost_raw": "1000",
        "opened_at": int(time.time()),
        "entry_tx": "0xentry",
    }
    engine.tx_outcome_uncertain = False
    engine.pending_tx_hash = None
    engine.busy = True
    engine.busy_reason = "AUTOPILOT_CYCLE"
    engine.cashout_requested = False
    engine.cashout_thread = None
    engine.armed = True
    engine.stop_event = threading.Event()
    return engine


class ProfitChasingControlsTests(unittest.TestCase):
    def test_version_and_aggressive_defaults_are_explicit(self):
        self.assertEqual(AGENT_VERSION, "2.0.1")
        self.assertEqual(TP_BPS, 10300)  # +3.00% configured ceiling
        self.assertEqual(TP_ADAPTIVE_FLOOR_BPS, 10150)  # +1.50%
        self.assertEqual(TP_ADAPTIVE_MID_BPS, 10250)  # +2.50%
        self.assertEqual(LOW_VOLUME_TARGET_WEAK_BPS, 10100)  # +1.00%
        self.assertEqual(LOW_VOLUME_TARGET_STRONG_BPS, 10150)  # +1.50%
        self.assertEqual(TRAIL_START_PROFIT_BPS, 300)
        self.assertEqual(TRAIL_GIVEBACK_BPS, 100)
        self.assertEqual(TRAIL_LOCK_PROFIT_BPS, 150)

    def test_legacy_one_percent_ceiling_is_upgraded_but_higher_custom_goal_is_preserved(self):
        old_app_dir, old_settings_path = agent_module.APP_DIR, agent_module.SETTINGS_PATH
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                agent_module.APP_DIR = Path(temp_dir)
                agent_module.SETTINGS_PATH = Path(temp_dir) / "settings.json"
                agent_module.SETTINGS_PATH.write_text(
                    json.dumps({"schema_version": 2, "take_profit_bps": 10100, "slippage_bps": 4}),
                    encoding="utf-8",
                )
                engine = Engine.__new__(Engine)
                engine.take_profit_bps = TP_BPS
                engine.slippage_bps = 4
                engine.entry_pct = 90
                engine.max_deployment_pct = 90
                engine.min_liquidity_usd = Decimal("1500")
                engine.min_5m_turnover_pct = Decimal("0.05")
                engine.min_score = Decimal("40")
                engine.log = lambda *_args, **_kwargs: None

                Engine.load_settings(engine)

                persisted = json.loads(agent_module.SETTINGS_PATH.read_text(encoding="utf-8"))
                self.assertEqual(engine.take_profit_bps, 10300)
                self.assertEqual(persisted["take_profit_bps"], 10300)
                self.assertEqual(persisted["schema_version"], 3)

                agent_module.SETTINGS_PATH.write_text(
                    json.dumps({"schema_version": 2, "take_profit_bps": 10500, "slippage_bps": 4}),
                    encoding="utf-8",
                )
                custom = Engine.__new__(Engine)
                custom.take_profit_bps = TP_BPS
                custom.slippage_bps = 4
                custom.entry_pct = 90
                custom.max_deployment_pct = 90
                custom.min_liquidity_usd = Decimal("1500")
                custom.min_5m_turnover_pct = Decimal("0.05")
                custom.min_score = Decimal("40")
                custom.log = lambda *_args, **_kwargs: None
                Engine.load_settings(custom)
                self.assertEqual(custom.take_profit_bps, 10500)
        finally:
            agent_module.APP_DIR, agent_module.SETTINGS_PATH = old_app_dir, old_settings_path

    def test_normal_entry_uses_up_to_ninety_percent_but_low_volume_uses_sequential_micro_ticket(self):
        engine = Engine.__new__(Engine)
        engine.entry_pct = 90
        engine.max_deployment_pct = 90
        engine.market_regime = {"mode": "NORMAL"}
        self.assertEqual(Engine.current_entry_pct(engine), 90)

        engine.market_regime = {"mode": "LOW_VOLUME"}
        self.assertEqual(Engine.current_entry_pct(engine), 18)

        engine.max_deployment_pct = 10
        self.assertEqual(Engine.current_entry_pct(engine), 10)
        engine.market_regime = {"mode": "CALIBRATING"}
        self.assertEqual(Engine.current_entry_pct(engine), 0)

    def test_exit_market_does_not_require_entry_buy_flow(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = None
        engine.market_regime = {"mode": "NORMAL"}
        engine.min_liquidity_usd = Decimal("1500")
        engine.take_profit_bps = TP_BPS
        engine.adaptive_market_cache = {"at": 0, "target": None, "bps": 0, "reason": ""}
        engine.active_take_profit_bps = TP_BPS
        engine.adaptive_target_reason = ""
        # Zero recent volume / transactions would fail an entry filter, but
        # a valid, liquid pool must still inform a position's exit analysis.
        row = {
            "pairAddress": "0x0000000000000000000000000000000000000011",
            "priceUsd": "1",
            "liquidity": Decimal("50000"),
            "volume5m": Decimal("0"),
            "turnover": Decimal("0"),
            "txns": 0,
            "r1": 0.0,
            "r5": 0.0,
            "r15": 0.0,
            "acceleration": 0.0,
            "pressure": Decimal("0.5"),
        }
        engine.pair_rows = lambda _target: [row]

        active, reason = Engine.adaptive_exit_target(engine, "PNS")

        self.assertEqual(active, TP_ADAPTIVE_FLOOR_BPS)
        self.assertIn("MIXED FLOW", reason)
        self.assertNotIn("No qualifying depth row", reason)

    def test_exit_feed_failure_retains_configured_target_instead_of_unbound_error(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = None
        engine.market_regime = {"mode": "NORMAL"}
        engine.min_liquidity_usd = Decimal("1500")
        engine.take_profit_bps = TP_BPS
        engine.adaptive_market_cache = {"at": 0, "target": None, "bps": 0, "reason": ""}
        engine.active_take_profit_bps = TP_BPS
        engine.adaptive_target_reason = ""
        def unavailable(_target):
            raise RuntimeError("simulated market feed failure")
        engine.pair_rows = unavailable

        active, reason = Engine.adaptive_exit_target(engine, "PNS")

        self.assertEqual(active, TP_BPS)
        self.assertIn("feed unavailable", reason)
        self.assertIn("simulated market feed failure", reason)

    def test_strong_positive_flow_keeps_full_three_percent_ceiling(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = None
        engine.market_regime = {"mode": "NORMAL"}
        engine.min_liquidity_usd = Decimal("1500")
        engine.take_profit_bps = TP_BPS
        engine.adaptive_market_cache = {"at": 0, "target": None, "bps": 0, "reason": ""}
        engine.active_take_profit_bps = TP_BPS
        engine.adaptive_target_reason = ""
        row = {
            "pairAddress": "0x0000000000000000000000000000000000000012",
            "priceUsd": "1",
            "liquidity": Decimal("100000"),
            "volume5m": Decimal("400"),
            "turnover": Decimal("0.004"),
            "txns": 30,
            "r1": 3.0,
            "r5": 9.0,
            "r15": 22.0,
            "acceleration": 1.0,
            "pressure": Decimal("0.70"),
        }
        engine.pair_rows = lambda _target: [row]

        active, reason = Engine.adaptive_exit_target(engine, "PNS")

        self.assertEqual(active, TP_BPS)
        self.assertIn("STRONG FLOW", reason)

    def test_three_percent_peak_trailing_lock_triggers_after_one_percent_giveback(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = {
            "target": "PNS",
            "quote_asset": "WPLS",
            "amount_raw": "100",
            "cost_raw": "1000",
            "opened_at": time.time() - 120,
            "entry_gas_quote_raw": "0",
            "peak_net_quote_raw": "1040",  # +4.00% peak
            "entry_tx": "0xentry",
        }
        engine.slippage_bps = 4
        engine.current_exit_gas_estimate = 0
        engine.current_exit_spender = "0x0000000000000000000000000000000000000002"
        engine.exit_approval_gas_pls_raw = 0
        engine.last_exit_log = time.time()
        engine.save_position = lambda: None
        engine.ensure_entry_gas_basis = lambda _position: 0
        engine.approval_gas_estimate = lambda *_args: 0
        engine.convert_pls_raw_to_quote = lambda *_args: 0
        engine.gas_cost_in_quote = lambda *_args: {"quote_raw": 1}
        engine.adaptive_exit_target = lambda _target: (10150, "test adaptive target")
        engine.decimals_for = lambda _symbol: 0
        engine.log = lambda *_args, **_kwargs: None

        Engine.record_exit_check(engine, "PNS", 1025, 1000)

        self.assertTrue(engine.exit_status["trailing_profit_triggered"])
        self.assertTrue(engine.exit_status["eligible"])
        self.assertEqual(
            engine.exit_status["exit_reason"],
            "TRAILING_PROFIT_LOCK_AFTER_3PCT_PEAK",
        )
        self.assertEqual(engine.exit_status["required_quote"], "1015")

    def test_cashout_queues_behind_autopilot_read_cycle_and_stops_new_cycles(self):
        engine = bare_engine()
        with patch("hunterx_local_agent.threading.Thread") as thread_type:
            worker = thread_type.return_value
            result = Engine.cashout(engine)

        self.assertTrue(result["queued"])
        self.assertTrue(engine.cashout_requested)
        self.assertFalse(engine.armed)
        self.assertTrue(engine.stop_event.is_set())
        self.assertTrue(engine.busy)  # Current cycle still owns the signer.
        worker.start.assert_called_once()

    def test_duplicate_queued_cashout_is_idempotent(self):
        engine = bare_engine()
        engine.busy = False
        engine.busy_reason = None
        engine.cashout_requested = True
        engine.armed = False

        with patch("hunterx_local_agent.threading.Thread") as thread_type:
            result = Engine.cashout(engine)

        self.assertTrue(result["queued"])
        self.assertFalse(engine.busy)
        thread_type.assert_not_called()

    def test_cashout_never_queues_over_uncertain_transaction(self):
        engine = bare_engine()
        engine.tx_outcome_uncertain = True
        engine.pending_tx_hash = "0xuncertain"

        with self.assertRaisesRegex(RuntimeError, "uncertain transaction"):
            Engine.cashout(engine)

        self.assertFalse(engine.cashout_requested)

    def test_cashout_does_not_interrupt_non_cycle_signer_operation(self):
        engine = bare_engine()
        engine.busy_reason = "CASH_OUT"

        with self.assertRaisesRegex(RuntimeError, "cannot interrupt"):
            Engine.cashout(engine)

        self.assertFalse(engine.cashout_requested)


if __name__ == "__main__":
    unittest.main()
