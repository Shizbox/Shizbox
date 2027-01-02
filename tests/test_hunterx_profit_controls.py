import threading
import time
import unittest
from decimal import Decimal
from unittest.mock import patch
from types import SimpleNamespace
from eth_abi import encode, decode
from pathlib import Path
import json
import tempfile
import hunterx_local_agent as agent_module

from hunterx_local_agent import (
    AGENT_VERSION,
    PULSEX_V1_ROUTER,
    PULSEX_V1_FACTORY,
    PULSEX_V2_ROUTER,
    PULSEX_V2_FACTORY,
    LOW_VOLUME_TARGET_STRONG_BPS,
    LOW_VOLUME_TARGET_WEAK_BPS,
    LOW_VOLUME_TP_TAPER_START_SECONDS,
    LOW_VOLUME_TP_TAPER_HALF_SECONDS,
    LOW_VOLUME_HOLD_MAX_SECONDS,
    LOW_VOLUME_RECOVERY_PROFIT_BPS,
    LOW_VOLUME_MAX_OPEN_POSITIONS,
    POSITION_EXIT_REFRESH_SECONDS,
    ADAPTIVE_MARKET_CACHE_SECONDS,
    POLL_SECONDS,
    exit_timing_policy,
    calculate_exit_floor,
    TP_ADAPTIVE_FLOOR_BPS,
    TP_ADAPTIVE_MID_BPS,
    TP_BPS,
    TP_MIN_BPS,
    TP_MAX_BPS,
    TP_STEP_BPS,
    STOP_LOSS_BPS,
    STOP_LOSS_ENABLED,
    STOP_LOSS_MIN_BPS,
    STOP_LOSS_MAX_BPS,
    STOP_LOSS_STEP_BPS,
    TRAIL_GIVEBACK_BPS,
    TRAIL_LOCK_PROFIT_BPS,
    TRAIL_START_PROFIT_BPS,
    taper_take_profit_for_hold,
    normalize_enabled_assets,
    build_entry_audit,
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
    engine.cashout_requested_entry_tx = None
    engine.cashout_thread = None
    engine.cashout_status = "IDLE"
    engine.cashout_stage = "IDLE"
    engine.cashout_error = None
    engine.cashout_updated_at = 0
    engine.armed = True
    engine.stop_event = threading.Event()
    return engine


class ProfitChasingControlsTests(unittest.TestCase):
    def test_uninitialized_engine_filter_defaults_to_enabled(self):
        engine = Engine.__new__(Engine)
        self.assertTrue(Engine.asset_enabled(engine, "DEX"))
        self.assertFalse(Engine.asset_enabled(engine, "UNKNOWN"))

    def test_asset_allowlist_defaults_on_and_ignores_invalid_persisted_values(self):
        self.assertEqual(
            normalize_enabled_assets(),
            {"PCOCK": True, "PNS": True, "DEX": True, "LEND": True, "HEX": True},
        )
        self.assertEqual(
            normalize_enabled_assets({"PCOCK": False, "DEX": False, "HEX": "off", "UNKNOWN": False}),
            {"PCOCK": False, "PNS": True, "DEX": False, "LEND": True, "HEX": True},
        )

    def test_schema_eight_respects_asset_choices_after_all_on_migration(self):
        engine = Engine.__new__(Engine)
        engine.enabled_assets = normalize_enabled_assets({"PCOCK": False, "HEX": False})
        self.assertEqual(engine.enabled_assets,
            {"PCOCK": False, "PNS": True, "DEX": True, "LEND": True, "HEX": False})

    def test_partial_market_feed_failure_preserves_other_asset_feeds(self):
        engine = Engine.__new__(Engine)
        engine.market_feed_duration_ms = 0
        engine.market_feed_errors = {}
        engine.log = lambda *_args, **_kwargs: None
        def pair_rows(symbol, session=None):
            if symbol == "PNS":
                raise RuntimeError("simulated PNS feed timeout")
            return [{"symbol": symbol}]
        engine.pair_rows = pair_rows

        bridge, targets = Engine.fetch_market_feeds(engine, ["PCOCK", "PNS", "DEX"])

        self.assertEqual(bridge, [{"symbol": "WPLS"}])
        self.assertEqual(targets["PCOCK"], [{"symbol": "PCOCK"}])
        self.assertEqual(targets["PNS"], [])
        self.assertEqual(targets["DEX"], [{"symbol": "DEX"}])
        self.assertIn("simulated PNS feed timeout", engine.market_feed_errors["PNS"])
        self.assertEqual(set(engine.market_feed_errors), {"PNS"})

    def test_asset_toggle_can_be_changed_while_autopilot_is_armed_and_persists(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.enabled_assets = normalize_enabled_assets()
        engine.armed = True
        engine.persisted = None
        engine.persist_settings = lambda: setattr(engine, "persisted", dict(engine.enabled_assets))
        engine.log = lambda *_args, **_kwargs: None
        result = Engine.set_asset_enabled(engine, "DEX", False)
        self.assertFalse(result["DEX"])
        self.assertTrue(result["PNS"])
        self.assertEqual(engine.persisted, result)

    def test_asset_toggle_requires_a_boolean_not_truthy_strings(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.enabled_assets = normalize_enabled_assets()
        with self.assertRaisesRegex(RuntimeError, "true or false"):
            Engine.set_asset_enabled(engine, "DEX", "false")

    def test_force_buy_refuses_a_globally_disabled_asset_before_other_work(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.enabled_assets = normalize_enabled_assets({"DEX": False})
        with self.assertRaisesRegex(RuntimeError, "globally disabled"):
            Engine.force_buy(engine, "DEX")

    def test_entry_audit_retains_source_timestamp_for_historical_comparison(self):
        snapshot = build_entry_audit(
            {"target": "DEX", "observedAt": 1767297600.0,
             "observationSource": "DEXSCREENER_TOKEN_PAIRS", "pairAddress": "0xpool"},
            "NORMAL", 90, 1000, "AUTOPILOT", True,
        )["entry_market_snapshot"]
        self.assertEqual(snapshot["observedAt"], 1767297600.0)
        self.assertEqual(snapshot["observationSource"], "DEXSCREENER_TOKEN_PAIRS")

    def test_trade_history_usd_summary_marks_partial_coverage(self):
        engine = Engine.__new__(Engine)
        totals = Engine.summarize_trade_history(engine, [
            {"trade": {"quote_asset": "WPLS", "realized_net_profit_usd": "-0.24"}},
            {"trade": {"quote_asset": "WPLS", "realized_net_profit_usd": "unavailable"}},
        ])
        self.assertEqual(totals["WPLS"]["usdCoverage"], "1/2")
        self.assertFalse(totals["WPLS"]["usdComplete"])
        self.assertEqual(totals["WPLS"]["usdNetStatus"], "PARTIAL")

    def test_version_and_aggressive_defaults_are_explicit(self):
        self.assertEqual(AGENT_VERSION, "2.12.0")
        self.assertEqual(PULSEX_V1_ROUTER, "0x98bf93ebf5c380C0e6Ae8e192A7e2AE08edAcc02")
        self.assertEqual(PULSEX_V1_FACTORY, "0x1715a3E4A142d8b698131108995174F37aEBA10D")
        self.assertEqual(PULSEX_V2_ROUTER, "0x165C3410fC91EF562C50559f7d2289fEbed552d9")
        self.assertEqual(PULSEX_V2_FACTORY, "0x29eA7545DEf87022BAdc76323F373EA1e707C523")
        self.assertEqual(TP_BPS, 10225)  # +2.25%, 25% below +3.00%
        self.assertEqual(TP_MIN_BPS, 10038)  # +0.38%, rounded from +0.375%
        self.assertEqual(TP_MAX_BPS, 11125)  # +11.25%, 25% below +15.00%
        self.assertEqual(TP_STEP_BPS, 1)
        self.assertEqual(TP_ADAPTIVE_FLOOR_BPS, 10113)  # +1.13%
        self.assertEqual(TP_ADAPTIVE_MID_BPS, 10188)  # +1.88%
        self.assertEqual(LOW_VOLUME_TARGET_WEAK_BPS, 10050)  # +0.50%
        self.assertEqual(LOW_VOLUME_TARGET_STRONG_BPS, 10075)  # +0.75%
        self.assertEqual(LOW_VOLUME_TP_TAPER_START_SECONDS, 120)
        self.assertEqual(LOW_VOLUME_TP_TAPER_HALF_SECONDS, 180)
        self.assertEqual(LOW_VOLUME_HOLD_MAX_SECONDS, 360)
        self.assertEqual(LOW_VOLUME_RECOVERY_PROFIT_BPS, 10000)
        self.assertEqual(TRAIL_START_PROFIT_BPS, 225)
        self.assertEqual(TRAIL_GIVEBACK_BPS, 75)
        self.assertEqual(TRAIL_LOCK_PROFIT_BPS, 113)
        self.assertEqual(STOP_LOSS_BPS, 100)
        self.assertFalse(STOP_LOSS_ENABLED)
        self.assertEqual(STOP_LOSS_MIN_BPS, 100)
        self.assertEqual(STOP_LOSS_MAX_BPS, 1000)
        self.assertEqual(STOP_LOSS_STEP_BPS, 100)

    def test_manual_stop_loss_settings_validate_persist_and_allow_armed_state(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.tx_outcome_uncertain = False
        engine.pending_tx_hash = None
        engine.stop_loss_enabled = False
        engine.stop_loss_bps = 100
        engine.armed = True
        saved = []
        engine.persist_settings = lambda: saved.append(
            (engine.stop_loss_enabled, engine.stop_loss_bps)
        )
        engine.log = lambda *_args, **_kwargs: None

        result = Engine.set_stop_loss_settings(engine, True, 500)
        self.assertEqual(result, {"enabled": True, "thresholdBps": 500})
        self.assertEqual(saved[-1], (True, 500))
        Engine.set_stop_loss_settings(engine, False, 1000)
        self.assertEqual(saved[-1], (False, 1000))

        for invalid in (0, 99, 150, 1050, 1100, True):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(RuntimeError, "1% to 10%"):
                    Engine.set_stop_loss_settings(engine, True, invalid)
        with self.assertRaisesRegex(RuntimeError, "true or false"):
            Engine.set_stop_loss_settings(engine, "true", 300)

    def test_time_taper_reaches_the_reduced_profit_floor_at_30m(self):
        self.assertEqual(taper_take_profit_for_hold(10225, None), (10225, "NO_HOLD_TIMER"))
        self.assertEqual(taper_take_profit_for_hold(10225, 0), (10225, "BASE_TO_10M"))
        self.assertEqual(taper_take_profit_for_hold(10225, 600), (10225, "BASE_TO_10M"))
        self.assertEqual(taper_take_profit_for_hold(10225, 750), (10168, "TAPER_10_TO_15M"))
        self.assertEqual(taper_take_profit_for_hold(10225, 900), (10112, "TAPER_15_TO_30M"))
        self.assertEqual(taper_take_profit_for_hold(10225, 1350), (10075, "TAPER_15_TO_30M"))
        self.assertEqual(taper_take_profit_for_hold(10225, 1800), (10038, "30M_RECOVERY"))
        self.assertEqual(taper_take_profit_for_hold(10225, 2400), (10038, "30M_RECOVERY"))
        self.assertEqual(taper_take_profit_for_hold(10075, 900), (10038, "TAPER_15_TO_30M"))

    def test_low_volume_exit_policy_is_five_times_faster_and_recovers_at_breakeven(self):
        policy = exit_timing_policy("LOW_VOLUME")
        self.assertEqual(policy["hold_max_seconds"], 360)
        self.assertEqual(policy["taper_start_seconds"], 120)
        self.assertEqual(policy["taper_half_seconds"], 180)
        self.assertEqual(policy["recovery_profit_bps"], 10000)
        self.assertEqual(exit_timing_policy("NORMAL")["hold_max_seconds"], 1800)

        self.assertEqual(
            taper_take_profit_for_hold(10075, 0, 360, 120, 180),
            (10075, "BASE_TO_2M"),
        )
        self.assertEqual(
            taper_take_profit_for_hold(10075, 120, 360, 120, 180),
            (10075, "BASE_TO_2M"),
        )
        self.assertEqual(
            taper_take_profit_for_hold(10075, 180, 360, 120, 180),
            (10038, "TAPER_3_TO_6M"),
        )
        self.assertEqual(
            taper_take_profit_for_hold(10075, 360, 360, 120, 180),
            (10038, "6M_BREAKEVEN_RECOVERY"),
        )

        threshold, reason, held = calculate_exit_floor(
            1000, 950, 0, 360, 10050, False,
            hold_max_seconds=360, recovery_profit_bps=10000,
            recovery_reason="RECOVERY_BREAKEVEN_AFTER_6M_NET_OF_GAS",
            breakeven_reason="MAX_HOLD_6M_BREAKEVEN_AFTER_GAS",
        )
        self.assertEqual((threshold, reason, held),
                         (1000, "RECOVERY_BREAKEVEN_AFTER_6M_NET_OF_GAS", 360))
        threshold, reason, _ = calculate_exit_floor(
            1000, 1005, 0, 360, 10050, False, gas_cost_raw=5,
            hold_max_seconds=360, recovery_profit_bps=10000,
            recovery_reason="RECOVERY_BREAKEVEN_AFTER_6M_NET_OF_GAS",
            breakeven_reason="MAX_HOLD_6M_BREAKEVEN_AFTER_GAS",
        )
        self.assertEqual((threshold, reason), (1005, "MAX_HOLD_6M_BREAKEVEN_AFTER_GAS"))

    def test_cached_market_signal_still_recomputes_age_taper(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = {"target": "PNS", "opened_at": time.time() - 750}
        engine.take_profit_bps = TP_BPS
        engine.active_take_profit_bps = TP_BPS
        engine.adaptive_target_reason = ""
        engine.time_taper_status = {}
        engine.adaptive_market_cache = {
            "at": time.time() - 1,
            "target": "PNS",
            "base_bps": TP_BPS,
            "bps": TP_BPS,
            "market_reason": "STRONG FLOW",
            "reason": "STRONG FLOW",
        }
        active, reason = Engine.adaptive_exit_target(engine, "PNS")
        self.assertEqual(active, 10168)
        self.assertEqual(engine.active_take_profit_bps, 10168)
        self.assertEqual(engine.time_taper_status["stage"], "TAPER_10_TO_15M")
        self.assertIn("active +1.68%", reason)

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
                self.assertEqual(engine.take_profit_bps, 10225)
                self.assertEqual(persisted["take_profit_bps"], 10225)
                self.assertEqual(persisted["schema_version"], 8)

                agent_module.SETTINGS_PATH.write_text(
                    json.dumps({"schema_version": 2, "take_profit_bps": 10500, "slippage_bps": 4, "enabled_assets": {"DEX": False}}),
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
                self.assertEqual(custom.take_profit_bps, 10375)  # +5.00% scaled down 25%
                self.assertEqual(custom.enabled_assets,
                    {"PCOCK": True, "PNS": True, "DEX": True, "LEND": True, "HEX": True})
        finally:
            agent_module.APP_DIR, agent_module.SETTINGS_PATH = old_app_dir, old_settings_path

    def test_schema_v5_target_is_not_scaled_again_and_stop_loss_migrates_off(self):
        old_app_dir, old_settings_path = agent_module.APP_DIR, agent_module.SETTINGS_PATH
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                agent_module.APP_DIR = Path(temp_dir)
                agent_module.SETTINGS_PATH = Path(temp_dir) / "settings.json"
                agent_module.SETTINGS_PATH.write_text(
                    json.dumps({"schema_version": 5, "take_profit_bps": 10225, "slippage_bps": 4, "enabled_assets": {"PCOCK": False, "PNS": False, "DEX": True, "LEND": True, "HEX": False}}),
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
                self.assertEqual(engine.take_profit_bps, 10225)
                self.assertFalse(engine.stop_loss_enabled)
                self.assertEqual(engine.stop_loss_bps, 100)
                self.assertEqual(persisted["schema_version"], 8)
                self.assertFalse(persisted["stop_loss_enabled"])
                self.assertEqual(engine.enabled_assets,
                    {"PCOCK": True, "PNS": True, "DEX": True, "LEND": True, "HEX": True})
                self.assertEqual(persisted["take_profit_bps"], 10225)
        finally:
            agent_module.APP_DIR, agent_module.SETTINGS_PATH = old_app_dir, old_settings_path

    def test_force_start_keeps_ninety_percent_allocation_for_the_entire_armed_session(self):
        engine = Engine.__new__(Engine)
        engine.entry_pct = 90
        engine.max_deployment_pct = 90
        engine.force_start_allocation = False
        engine.market_regime = {"mode": "CALIBRATING"}
        self.assertEqual(Engine.current_entry_pct(engine), 90)

        engine.market_regime = {"mode": "LOW_VOLUME"}
        self.assertEqual(Engine.current_entry_pct(engine), 30)

        engine.force_start_allocation = True
        self.assertEqual(Engine.current_entry_pct(engine), 90)

        engine.max_deployment_pct = 10
        self.assertEqual(Engine.current_entry_pct(engine), 10)

    def test_force_start_preflight_does_not_wait_for_an_entry_candidate(self):
        engine = Engine.__new__(Engine)
        engine.verify_deployments = lambda: True
        engine.verify_umbra_deployment = lambda: False
        engine.chain_check = lambda: None
        engine.pls = lambda: int(agent_module.GAS_RESERVE * (Decimal(10) ** 18))
        engine.open_positions = lambda: []
        engine.markets_called = False

        def markets():
            engine.markets_called = True
            return []

        engine.markets = markets
        Engine.preflight(engine, force_start=True)
        self.assertFalse(engine.markets_called)

    def test_force_start_arms_persistent_ninety_percent_mode_until_stop(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.armed = False
        engine.force_start_allocation = False
        engine.busy = False
        engine.busy_reason = None
        engine.cashout_requested = False
        engine.tx_outcome_uncertain = False
        engine.pending_tx_hash = None
        engine.stop_event = threading.Event()
        engine.market_regime = {"mode": "LOW_VOLUME"}
        engine.entry_pct = 90
        engine.max_deployment_pct = 90
        engine.calls = []
        engine.preflight = lambda force_start=False: engine.calls.append(force_start)
        engine.log = lambda *_args, **_kwargs: None

        class FakeThread:
            def __init__(self, target, daemon=False):
                self.target = target
                self.daemon = daemon
                self.started = False

            def start(self):
                self.started = True

        with patch.object(agent_module.threading, "Thread", FakeThread):
            Engine.arm(engine, force_start=True)

        self.assertEqual(engine.calls, [True])
        self.assertTrue(engine.armed)
        self.assertTrue(engine.force_start_allocation)
        self.assertEqual(Engine.current_entry_pct(engine), 90)
        self.assertEqual(Engine.max_open_positions(engine), 1)
        self.assertTrue(engine.thread.started)

        Engine.stop(engine)
        self.assertFalse(engine.armed)
        self.assertFalse(engine.force_start_allocation)

    def test_low_volume_poll_interval_is_three_seconds_and_normal_is_five(self):
        engine = Engine.__new__(Engine)
        engine.position = None
        engine.market_regime = {"mode": "LOW_VOLUME"}
        self.assertEqual(Engine.current_poll_seconds(engine), 3)
        engine.market_regime = {"mode": "NORMAL"}
        self.assertEqual(Engine.current_poll_seconds(engine), 5)
        engine.position = {"target": "PCOCK", "entry_regime": "LOW_VOLUME"}
        engine.market_regime = {"mode": "NORMAL"}
        self.assertEqual(Engine.current_poll_seconds(engine), 3)

    def test_force_start_uses_normal_cadence_even_with_low_volume_learner_and_lot(self):
        engine = Engine.__new__(Engine)
        engine.position = {"target": "PNS", "entry_regime": "LOW_VOLUME"}
        engine.positions = [engine.position]
        engine.market_regime = {"mode": "LOW_VOLUME"}
        engine.force_start_allocation = True
        self.assertEqual(Engine.current_poll_seconds(engine), 5)

    def test_force_start_upgrades_existing_armed_session_without_second_loop(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.armed = True
        engine.force_start_allocation = False
        engine.busy = True
        engine.busy_reason = "AUTOPILOT_CYCLE"
        engine.cashout_requested = False
        engine.tx_outcome_uncertain = False
        engine.pending_tx_hash = None
        engine.market_regime = {"mode": "LOW_VOLUME"}
        engine.entry_pct = 90
        engine.max_deployment_pct = 90
        engine.last_arm_error = None
        engine.last_arm_attempt_at = 0
        engine.last_arm_success_at = 0
        engine.arm_preflight_stage = "RUNNING"
        original_thread = object()
        engine.thread = original_thread
        engine.log = lambda *_args, **_kwargs: None

        Engine.arm(engine, force_start=True)

        self.assertTrue(engine.armed)
        self.assertTrue(engine.force_start_allocation)
        self.assertEqual(Engine.current_entry_pct(engine), 90)
        self.assertEqual(Engine.max_open_positions(engine), 1)
        self.assertIs(engine.thread, original_thread)
        self.assertEqual(engine.arm_preflight_stage, "NORMAL_OVERRIDE")
        self.assertIsNone(engine.last_arm_error)

    def test_force_start_preflight_error_is_retained_for_dashboard_diagnostics(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.armed = False
        engine.force_start_allocation = False
        engine.busy = False
        engine.busy_reason = None
        engine.cashout_requested = False
        engine.tx_outcome_uncertain = False
        engine.pending_tx_hash = None
        engine.last_arm_error = None
        engine.last_arm_attempt_at = 0
        engine.last_arm_success_at = 0
        engine.arm_preflight_stage = "IDLE"
        engine.preflight = lambda force_start=False: (_ for _ in ()).throw(RuntimeError("router preflight failed"))
        engine.log = lambda *_args, **_kwargs: None

        with self.assertRaisesRegex(RuntimeError, "router preflight failed"):
            Engine.arm(engine, force_start=True)

        self.assertFalse(engine.armed)
        self.assertEqual(engine.last_arm_error, "router preflight failed")
        self.assertEqual(engine.arm_preflight_stage, "FAILED")
        self.assertFalse(engine.busy)

    def test_fast_operating_intervals_are_explicit(self):
        self.assertEqual(POLL_SECONDS, 5)
        self.assertEqual(POSITION_EXIT_REFRESH_SECONDS, 3)
        self.assertEqual(ADAPTIVE_MARKET_CACHE_SECONDS, 5)
        self.assertEqual(LOW_VOLUME_MAX_OPEN_POSITIONS, 3)

    def test_low_volume_supports_three_distinct_position_ledgers_but_normal_caps_one(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = None
        engine.positions = []
        engine.market_regime = {"mode": "LOW_VOLUME"}
        engine.save_position = lambda: None
        for target in ("PCOCK", "PNS", "DEX"):
            Engine.add_tracked_position(engine, {
                "wallet": "0xwallet", "target": target, "entry_tx": "0x" + target,
                "amount_raw": "100", "cost_raw": "1000", "quote_asset": "WPLS"
            })
        self.assertEqual([p["target"] for p in Engine.open_positions(engine)], ["PCOCK", "PNS", "DEX"])
        self.assertEqual(engine.position["target"], "DEX")
        with self.assertRaisesRegex(RuntimeError, "Position cap reached"):
            Engine.add_tracked_position(engine, {
                "wallet": "0xwallet", "target": "LEND", "entry_tx": "0xLEND",
                "amount_raw": "100", "cost_raw": "1000", "quote_asset": "WPLS"
            })
        with self.assertRaisesRegex(RuntimeError, "already tracked"):
            Engine.add_tracked_position(engine, {
                "wallet": "0xwallet", "target": "DEX", "entry_tx": "0xDEX2",
                "amount_raw": "100", "cost_raw": "1000", "quote_asset": "WPLS"
            })
        engine.market_regime = {"mode": "NORMAL"}
        self.assertEqual(Engine.max_open_positions(engine), 1)
        # Existing positions remain represented when regime changes; no new position is allowed.
        with self.assertRaisesRegex(RuntimeError, "Position cap reached"):
            Engine.add_tracked_position(engine, {
                "wallet": "0xwallet", "target": "LEND", "entry_tx": "0xLEND",
                "amount_raw": "100", "cost_raw": "1000", "quote_asset": "WPLS"
            })

    def test_cycle_isolates_one_position_exit_error_and_still_checks_remaining_lots(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        failing = {"target": "PNS", "entry_tx": "0xpns", "entry_regime": "LOW_VOLUME",
                   "amount_raw": "100", "cost_raw": "1000"}
        selected = {"target": "DEX", "entry_tx": "0xdex", "entry_regime": "LOW_VOLUME",
                    "amount_raw": "100", "cost_raw": "1000"}
        engine.positions = [failing, selected]
        engine.position = selected
        engine.armed = True
        engine.busy = False
        engine.busy_reason = None
        engine.cashout_requested = False
        engine.tx_outcome_uncertain = False
        engine.market_regime = {"mode": "LOW_VOLUME"}
        engine.last_trade_at = time.time()
        engine.last_update = 0
        engine.exit_status = None
        engine.save_position = lambda: None
        engine.log = lambda *_args, **_kwargs: None
        engine.chain_check = lambda: None
        engine.pls = lambda: int(300000 * (10 ** 18))
        engine.current_poll_seconds = lambda: 3
        engine.max_open_positions = lambda: 3
        engine.enter = lambda: self.fail("Must not open a new lot after an exit-check error")
        checked = []
        def manage_exit(position=None):
            if position["target"] == "PNS":
                raise RuntimeError("temporary reverse quote failure")
            checked.append(position["target"])
        engine.manage_exit = manage_exit

        Engine.cycle(engine)

        self.assertEqual(checked, ["DEX"])
        self.assertIn("temporary reverse quote failure", failing["last_exit_error"])
        self.assertNotIn("last_exit_error", selected)
        self.assertEqual([p["target"] for p in Engine.open_positions(engine)], ["PNS", "DEX"])
        self.assertFalse(engine.busy)

    def test_force_buy_is_blocked_while_any_portfolio_lot_has_exit_error(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        failing = {"target": "PNS", "entry_tx": "0xpns", "amount_raw": "100",
                   "cost_raw": "1000", "last_exit_error": "reverse quote unavailable"}
        engine.position = failing
        engine.positions = [failing]
        engine.market_regime = {"mode": "LOW_VOLUME"}
        engine.asset_enabled = lambda _target: True
        engine.cashout_requested = False
        engine.tx_outcome_uncertain = False
        engine.pending_tx_hash = None
        engine.busy = False

        with self.assertRaisesRegex(RuntimeError, "unresolved exit-check error"):
            Engine.force_buy(engine, "DEX")

    def test_exit_cycle_does_not_change_selected_cashout_lot_while_managing_other_positions(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        a = {"target": "PCOCK", "entry_tx": "0xPCOCK", "entry_regime": "LOW_VOLUME"}
        b = {"target": "PNS", "entry_tx": "0xPNS", "entry_regime": "LOW_VOLUME"}
        selected = {"target": "DEX", "entry_tx": "0xDEX", "entry_regime": "LOW_VOLUME"}
        engine.positions = [a, b, selected]
        engine.position = selected
        engine.armed = True
        engine.busy = False
        engine.busy_reason = None
        engine.cashout_requested = False
        engine.tx_outcome_uncertain = False
        engine.market_regime = {"mode": "LOW_VOLUME"}
        engine.last_trade_at = time.time()
        engine.last_update = 0
        engine.exit_status = None
        calls = []
        engine.chain_check = lambda: None
        engine.pls = lambda: int(300000 * (10 ** 18))
        engine.manage_exit = lambda position=None: calls.append(position)
        Engine.cycle(engine)
        self.assertEqual([p["target"] for p in calls], ["PCOCK", "PNS", "DEX"])
        self.assertIs(engine.position, selected)
        self.assertEqual(engine.position["entry_tx"], "0xDEX")
        self.assertEqual(len(Engine.open_positions(engine)), 3)

    def test_multi_position_persistence_migrates_legacy_single_position(self):
        old_app_dir, old_position_path = agent_module.APP_DIR, agent_module.POSITION_PATH
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                agent_module.APP_DIR = Path(temp_dir)
                agent_module.POSITION_PATH = Path(temp_dir) / "position.json"
                wallet = "0x0000000000000000000000000000000000000001"
                legacy = {
                    "wallet": wallet, "target": "PNS", "quote_asset": "WPLS",
                    "entry_tx": "0xlegacy", "amount_raw": "100", "cost_raw": "900"
                }
                agent_module.POSITION_PATH.write_text(json.dumps(legacy), encoding="utf-8")
                engine = Engine.__new__(Engine)
                engine.address = wallet
                engine.position = None
                engine.positions = []
                engine.log = lambda *_args: None
                Engine.load_position(engine)
                self.assertEqual(len(Engine.open_positions(engine)), 1)
                self.assertEqual(engine.position["entry_tx"], "0xlegacy")
                Engine.save_position(engine)
                stored = json.loads(agent_module.POSITION_PATH.read_text(encoding="utf-8"))
                self.assertEqual(stored["schema"], 2)
                self.assertEqual(len(stored["positions"]), 1)
                self.assertEqual(stored["positions"][0]["target"], "PNS")
        finally:
            agent_module.APP_DIR, agent_module.POSITION_PATH = old_app_dir, old_position_path

    def test_three_position_portfolio_round_trips_and_removes_only_closed_lot(self):
        old_app_dir, old_position_path = agent_module.APP_DIR, agent_module.POSITION_PATH
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                agent_module.APP_DIR = Path(temp_dir)
                agent_module.POSITION_PATH = Path(temp_dir) / "position.json"
                wallet = "0x0000000000000000000000000000000000000001"
                engine = Engine.__new__(Engine)
                engine.address = wallet
                engine.position = None
                engine.positions = []
                engine.market_regime = {"mode": "LOW_VOLUME"}
                engine.log = lambda *_args: None
                for target in ("PCOCK", "PNS", "DEX"):
                    Engine.add_tracked_position(engine, {
                        "wallet": wallet, "target": target, "quote_asset": "WPLS",
                        "entry_tx": "0x" + target, "amount_raw": "100", "cost_raw": "900"
                    })
                stored = json.loads(agent_module.POSITION_PATH.read_text(encoding="utf-8"))
                self.assertEqual(len(stored["positions"]), 3)
                restored = Engine.__new__(Engine)
                restored.address = wallet
                restored.position = None
                restored.positions = []
                restored.log = lambda *_args: None
                Engine.load_position(restored)
                self.assertEqual([p["target"] for p in Engine.open_positions(restored)], ["PCOCK", "PNS", "DEX"])
                Engine.remove_tracked_position(restored, restored.position)
                self.assertEqual([p["target"] for p in Engine.open_positions(restored)], ["PCOCK", "PNS"])
                self.assertEqual(restored.position["target"], "PNS")
                saved = json.loads(agent_module.POSITION_PATH.read_text(encoding="utf-8"))
                self.assertEqual([p["target"] for p in saved["positions"]], ["PCOCK", "PNS"])
        finally:
            agent_module.APP_DIR, agent_module.POSITION_PATH = old_app_dir, old_position_path

    def test_position_balance_snapshot_ignores_position_closed_during_rpc_read(self):
        engine = bare_engine()
        engine.valuation_error = None

        def close_during_balance_read(_target):
            engine.position = None
            return 100

        engine.balance = close_during_balance_read
        snapshot, balance_raw, shortfall_raw, error = Engine.read_position_balance_snapshot(engine)

        self.assertIsNone(snapshot)
        self.assertIsNone(balance_raw)
        self.assertEqual(shortfall_raw, 0)
        self.assertIsNone(error)
        self.assertIsNone(engine.valuation_error)

    def test_exit_check_uses_each_lots_own_cost_hold_policy_and_recovery_state(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        selected = {
            "target": "DEX", "quote_asset": "WPLS", "amount_raw": "100",
            "cost_raw": "5000", "opened_at": time.time() - 20,
            "entry_gas_quote_raw": "0", "entry_tx": "0xdex",
            "entry_regime": "NORMAL"
        }
        other = {
            "target": "PNS", "quote_asset": "WPLS", "amount_raw": "100",
            "cost_raw": "1000", "opened_at": time.time() - 420,
            "entry_gas_quote_raw": "0", "entry_tx": "0xpns",
            "entry_regime": "LOW_VOLUME"
        }
        engine.position = selected
        engine.positions = [selected, other]
        engine.market_regime = {"mode": "NORMAL"}
        engine.stop_loss_enabled = False
        engine.stop_loss_bps = 100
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
        engine.adaptive_exit_target = lambda _target, position=None: (TP_BPS, "test target")
        engine.decimals_for = lambda _symbol: 0
        engine.log = lambda *_args, **_kwargs: None
        active_status = {"target": "DEX", "eligible": False}
        engine.exit_status = active_status

        Engine.record_exit_check(engine, "PNS", 900, 1000, position=other)

        self.assertIs(engine.exit_status, active_status)
        self.assertEqual(other["last_exit_status"]["target"], "PNS")
        self.assertEqual(other["last_exit_status"]["max_hold_seconds"], LOW_VOLUME_HOLD_MAX_SECONDS)
        self.assertGreaterEqual(other["last_exit_status"]["hold_seconds"], 420)
        self.assertTrue(other["hold_recovery_mode"])
        self.assertNotIn("last_exit_status", selected)

    def test_adaptive_exit_cache_keeps_separate_five_second_rows_per_asset(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        pns = {"target": "PNS", "quote_asset": "WPLS", "opened_at": time.time() - 180,
               "entry_regime": "LOW_VOLUME", "entry_tx": "0xpns"}
        dex = {"target": "DEX", "quote_asset": "WPLS", "opened_at": time.time() - 30,
               "entry_regime": "NORMAL", "entry_tx": "0xdex"}
        engine.position = dex
        engine.positions = [pns, dex]
        engine.take_profit_bps = TP_BPS
        engine.active_take_profit_bps = TP_BPS
        engine.adaptive_target_reason = ""
        engine.time_taper_status = {}
        engine.min_liquidity_usd = Decimal("1000")
        engine.adaptive_market_cache = {
            "by_target": {
                "PNS": {"target": "PNS", "at": time.time(), "base_bps": LOW_VOLUME_TARGET_STRONG_BPS,
                       "market_reason": "PNS cached signal"}
            }
        }
        dex_row = {
            "pairAddress": "0xdex-pool", "liquidity": Decimal("5000"),
            "priceUsd": "1", "turnover": Decimal("0.5"), "r1": 1.0, "r5": 2.0,
            "r15": 3.0, "acceleration": 0.1, "pressure": Decimal("0.8"),
            "volume5m": Decimal("100"), "txns": 10
        }
        engine.route_for_position = lambda position: {"pairs": ["0xdex-pool" if position["target"] == "DEX" else "0xpns-pool"]}
        engine.pair_rows = lambda target: [dex_row] if target == "DEX" else self.fail("PNS cache should avoid a market read")

        Engine.adaptive_exit_target(engine, "PNS", position=pns)
        Engine.adaptive_exit_target(engine, "DEX", position=dex)
        self.assertIn("PNS", engine.adaptive_market_cache["by_target"])
        self.assertIn("DEX", engine.adaptive_market_cache["by_target"])
        pns_cached_base = engine.adaptive_market_cache["by_target"]["PNS"]["base_bps"]
        Engine.adaptive_exit_target(engine, "PNS", position=pns)
        self.assertEqual(engine.adaptive_market_cache["by_target"]["PNS"]["base_bps"], pns_cached_base)

    def test_adaptive_exit_timing_uses_supplied_nonselected_lot(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        active = {
            "target": "DEX", "quote_asset": "WPLS", "amount_raw": "100",
            "cost_raw": "5000", "opened_at": time.time() - 15,
            "entry_tx": "0xdex", "entry_regime": "NORMAL"
        }
        other = {
            "target": "PNS", "quote_asset": "WPLS", "amount_raw": "100",
            "cost_raw": "1000", "opened_at": time.time() - 240,
            "entry_tx": "0xpns", "entry_regime": "LOW_VOLUME"
        }
        engine.position = active
        engine.positions = [active, other]
        engine.adaptive_market_cache = {
            "target": "PNS", "at": time.time(), "base_bps": LOW_VOLUME_TARGET_STRONG_BPS,
            "market_reason": "cached PNS market signal"
        }
        engine.take_profit_bps = TP_BPS
        engine.active_take_profit_bps = TP_BPS
        engine.adaptive_target_reason = ""
        engine.time_taper_status = {}
        active_target, _reason = Engine.adaptive_exit_target(engine, "PNS", position=other)
        self.assertEqual(engine.time_taper_status["hold_seconds"], 240)
        self.assertEqual(engine.time_taper_status["max_hold_seconds"], LOW_VOLUME_HOLD_MAX_SECONDS)
        self.assertEqual(other["target"], "PNS")
        self.assertGreaterEqual(active_target, 10000)

    def test_exact_exit_allowance_can_be_prepared_for_nonselected_lot(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        selected = {"target": "DEX", "entry_tx": "0xdex", "amount_raw": "200",
                    "exit_prep_gas_pls_raw": "7"}
        other = {"target": "PNS", "entry_tx": "0xpns", "amount_raw": "100",
                 "exit_prep_gas_pls_raw": "11"}
        engine.position = selected
        engine.positions = [selected, other]
        engine.cashout_requested = False
        engine.operation_gas_cost_pls_raw = 0
        engine.address = "0x0000000000000000000000000000000000000001"
        spender = "0x0000000000000000000000000000000000000002"
        engine.approve_exact = lambda _target, _amount, _spender: setattr(engine, "operation_gas_cost_pls_raw", 13)
        engine.token = lambda _target: SimpleNamespace(functions=SimpleNamespace(
            allowance=lambda _owner, _spender: SimpleNamespace(call=lambda: 100)
        ))
        engine.save_position = lambda: None

        allowance = Engine.ensure_exact_exit_allowance(engine, other, "PNS", 100, spender)

        self.assertEqual(allowance, 100)
        self.assertEqual(other["exit_prep_gas_pls_raw"], "24")
        self.assertEqual(selected["exit_prep_gas_pls_raw"], "7")

    def test_position_balance_snapshot_records_error_only_for_same_open_position(self):
        engine = bare_engine()
        engine.valuation_error = None
        engine.balance = lambda _target: (_ for _ in ()).throw(RuntimeError("RPC unavailable"))

        snapshot, balance_raw, shortfall_raw, error = Engine.read_position_balance_snapshot(engine)

        self.assertEqual(snapshot["entry_tx"], "0xentry")
        self.assertIsNone(balance_raw)
        self.assertEqual(shortfall_raw, 0)
        self.assertIn("RPC unavailable", error)
        self.assertEqual(engine.valuation_error, error)

    def test_stop_loss_triggers_at_one_percent_net_of_entry_and_exit_gas(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = {
            "target": "PNS", "quote_asset": "WPLS", "amount_raw": "100",
            "cost_raw": "1000", "opened_at": time.time() - 60,
            "entry_gas_quote_raw": "0", "entry_tx": "0xstop",
        }
        engine.stop_loss_enabled = True
        engine.stop_loss_bps = 100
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
        engine.adaptive_exit_target = lambda _target, position=None: (TP_BPS, "test target")
        engine.decimals_for = lambda _symbol: 0
        engine.log = lambda *_args, **_kwargs: None

        Engine.record_exit_check(engine, "PNS", 990, 1000)

        self.assertTrue(engine.exit_status["stop_loss_triggered"])
        self.assertTrue(engine.exit_status["eligible"])
        self.assertEqual(engine.exit_status["stop_loss_bps"], 100)
        self.assertEqual(engine.exit_status["stop_loss_floor_quote_raw"], "990")
        self.assertEqual(engine.exit_status["exit_reason"], "STOP_LOSS_1PCT_NET_OF_GAS")
        self.assertEqual(engine.exit_status["slippage_adjusted_quote_raw"], "989")

    def test_stop_loss_disabled_by_default_does_not_trigger_even_below_one_percent(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = {
            "target": "PNS", "quote_asset": "WPLS", "amount_raw": "100",
            "cost_raw": "1000", "opened_at": time.time() - 60,
            "entry_gas_quote_raw": "0", "entry_tx": "0xstop",
        }
        engine.stop_loss_enabled = False
        engine.stop_loss_bps = 100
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
        engine.adaptive_exit_target = lambda _target, position=None: (TP_BPS, "test target")
        engine.decimals_for = lambda _symbol: 0
        engine.log = lambda *_args, **_kwargs: None

        Engine.record_exit_check(engine, "PNS", 900, 1000)

        self.assertFalse(engine.exit_status["stop_loss_enabled"])
        self.assertFalse(engine.exit_status["stop_loss_triggered"])
        self.assertFalse(engine.exit_status["eligible"])

    def test_stop_loss_will_not_trigger_without_measured_reverse_quote(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = {
            "target": "PNS", "quote_asset": "WPLS", "amount_raw": "100",
            "cost_raw": "1000", "opened_at": time.time() - 60,
            "entry_gas_quote_raw": "0", "entry_tx": "0xstop",
        }
        engine.stop_loss_enabled = True
        engine.stop_loss_bps = 100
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
        engine.adaptive_exit_target = lambda _target, position=None: (TP_BPS, "test target")
        engine.decimals_for = lambda _symbol: 0
        engine.log = lambda *_args, **_kwargs: None

        Engine.record_exit_check(engine, "PNS", 900, 1000, quote_is_measured=False)

        self.assertFalse(engine.exit_status["stop_loss_triggered"])
        self.assertFalse(engine.exit_status["eligible"])
        self.assertEqual(engine.exit_status["stop_loss_floor_quote"], "unavailable")

    def test_pulsex_exit_valuation_exactly_approves_before_tax_simulation(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.address = "0x0000000000000000000000000000000000000001"
        engine.position = {
            "target":"PNS", "quote_asset":"WPLS", "amount_raw":"1000",
            "cost_raw":"10000", "opened_at":int(time.time()), "entry_tx":"0xpulse",
        }
        engine.cashout_requested = False
        engine.position_valuation_active = True
        engine.position_valuation_last_started = time.time()
        engine.busy = True
        engine.busy_reason = "POSITION_EXIT_QUOTE"
        engine.last_update = time.time()
        engine.exit_approval_gas_pls_raw = 0
        engine.operation_gas_cost_pls_raw = 0
        route = {"kind":"pulsex_v2", "tokens":["PNS","WPLS"], "fees":[], "pairs":["0xpool"]}
        engine.best_exit_route = lambda *_args: (route, 9000, "PulseX v2 tax-aware")
        engine.exit_route_spender = lambda _route: "0x0000000000000000000000000000000000000002"
        allowance = {"value":0}
        engine.token = lambda _target: SimpleNamespace(functions=SimpleNamespace(
            allowance=lambda *_args: SimpleNamespace(call=lambda: allowance["value"])
        ))
        approvals = []
        def exact_approve(target, amount, spender):
            approvals.append((target, amount, spender))
            allowance["value"] = amount
            engine.operation_gas_cost_pls_raw = 123
        engine.approve_exact = exact_approve
        simulations = []
        engine.simulate_pulsex_tax_output = lambda candidate, amount: (
            simulations.append((candidate, amount)) or 8800
        )
        engine.record_exit_check = lambda *_args, **_kwargs: setattr(
            engine, "exit_status", {"stop_loss_triggered":True}
        )
        engine.save_position = lambda: None
        engine.manage_exit = lambda emergency_stop=False: setattr(engine, "emergency_stop_called", emergency_stop)
        engine.log = lambda *_args, **_kwargs: None

        Engine._position_valuation_worker(engine, dict(engine.position))

        self.assertEqual(approvals, [("PNS", 1000, engine.exit_route_spender(route))])
        self.assertEqual(simulations, [(route, 1000)])
        self.assertEqual(engine.position["exit_prep_gas_pls_raw"], "123")
        self.assertTrue(engine.emergency_stop_called)
        self.assertFalse(engine.busy)
        self.assertFalse(engine.position_valuation_active)

    def test_auto_exit_uses_tax_measured_pulsex_quote_before_trigger_check(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.address = "0x0000000000000000000000000000000000000001"
        engine.position = {
            "target":"PNS", "quote_asset":"WPLS", "amount_raw":"1000",
            "cost_raw":"10000", "opened_at":int(time.time()), "entry_tx":"0xauto-pulse",
            "exit_prep_gas_pls_raw":"0",
        }
        engine.armed = True
        engine.cashout_requested = False
        engine.current_exit_spender = "0x0000000000000000000000000000000000000002"
        route = {"kind":"pulsex_v2","tokens":["PNS","WPLS"],"fees":[],"pairs":["0xpulse-pool"]}
        engine.best_exit_route = lambda *_args: (route, 9500, "PulseX v2")
        engine.exit_route_spender = lambda _route: engine.current_exit_spender
        engine.balance = lambda symbol: 1000 if symbol=="PNS" else 0
        engine.token = lambda _target: SimpleNamespace(functions=SimpleNamespace(
            allowance=lambda *_args: SimpleNamespace(call=lambda: 1000)
        ))
        measured = []
        engine.simulate_pulsex_tax_output = lambda candidate, amount: (
            measured.append((candidate,amount)) or 8800
        )
        checked = []
        def record_check(target, quote, cost, position=None):
            checked.append((target,quote,cost))
            engine.exit_status = {"eligible":False}
        engine.record_exit_check = record_check

        Engine.manage_exit(engine)

        self.assertEqual(measured, [(route,1000)])
        self.assertEqual(checked, [("PNS",8800,10000)])

    def test_stop_loss_dispatches_when_auto_is_off(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = {"target":"PNS","amount_raw":"100","cost_raw":"1000",
                           "opened_at":int(time.time()),"entry_tx":"0xstop"}
        engine.cashout_requested = False
        engine.armed = False
        engine.stop_loss_enabled = True
        engine.stop_loss_bps = 100
        engine.busy_reason = "POSITION_EXIT_QUOTE"
        engine.position_valuation_active = True
        engine.position_valuation_last_started = time.time()
        engine.last_update = time.time()
        engine.best_exit_route = lambda *_args: ({"kind":"liberty_v3","tokens":["PNS","WPLS"]}, 900, "test route")
        engine.exit_route_spender = lambda _route: "0x0000000000000000000000000000000000000002"
        engine.token = lambda _target: SimpleNamespace(functions=SimpleNamespace(allowance=lambda *_args: SimpleNamespace(call=lambda: 0)))
        engine.record_exit_check = lambda *_args, **_kwargs: setattr(engine,"exit_status",{"stop_loss_triggered":True})
        engine.manage_exit = lambda emergency_stop=False: setattr(engine,"emergency_stop_called",emergency_stop)
        engine.log = lambda *_args, **_kwargs: None

        Engine._position_valuation_worker(engine, dict(engine.position))

        self.assertTrue(engine.emergency_stop_called)
        self.assertFalse(engine.busy)
        self.assertFalse(engine.position_valuation_active)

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

    def test_reduced_trailing_lock_triggers_after_point_seven_five_percent_giveback(self):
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
        engine.adaptive_exit_target = lambda _target, position=None: (TP_ADAPTIVE_FLOOR_BPS, "test adaptive target")
        engine.decimals_for = lambda _symbol: 0
        engine.log = lambda *_args, **_kwargs: None

        Engine.record_exit_check(engine, "PNS", 1025, 1000)

        self.assertTrue(engine.exit_status["trailing_profit_triggered"])
        self.assertTrue(engine.exit_status["eligible"])
        self.assertEqual(
            engine.exit_status["exit_reason"],
            "TRAILING_PROFIT_LOCK_AFTER_2_25PCT_PEAK",
        )
        self.assertEqual(engine.exit_status["required_quote"], "1011")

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

    def test_cashout_queues_behind_read_only_route_scan(self):
        engine = bare_engine()
        engine.busy_reason = "ROUTE_SCAN"

        with patch("hunterx_local_agent.threading.Thread") as thread_type:
            worker = thread_type.return_value
            result = Engine.cashout(engine)

        self.assertTrue(result["queued"])
        self.assertEqual(engine.cashout_status, "QUEUED")
        self.assertEqual(engine.cashout_requested_entry_tx, "0xentry")
        worker.start.assert_called_once()

    def test_cashout_queues_behind_position_exit_quote(self):
        engine = bare_engine()
        engine.busy_reason = "POSITION_EXIT_QUOTE"

        with patch("hunterx_local_agent.threading.Thread") as thread_type:
            worker = thread_type.return_value
            result = Engine.cashout(engine)

        self.assertTrue(result["queued"])
        self.assertTrue(engine.cashout_requested)
        self.assertFalse(engine.armed)
        self.assertEqual(engine.cashout_status, "QUEUED")
        worker.start.assert_called_once()

    def test_position_valuation_runs_in_background_and_owns_explicit_busy_stage(self):
        engine = Engine.__new__(Engine)
        engine.lock = threading.RLock()
        engine.position = {"target": "PCOCK", "amount_raw": "100", "cost_raw": "1000", "entry_tx": "0xentry"}
        engine.busy = False
        engine.busy_reason = None
        engine.cashout_requested = False
        engine.tx_outcome_uncertain = False
        engine.router_ok = True
        engine.umbra_ok = False
        engine.pulsex_v2_ok = False
        engine.position_valuation_active = False
        engine.position_valuation_last_started = 0
        engine.position_valuation_thread = None

        with patch("hunterx_local_agent.threading.Thread") as thread_type:
            result = Engine.start_position_valuation_if_due(engine)

        self.assertTrue(result)
        self.assertTrue(engine.busy)
        self.assertTrue(engine.position_valuation_active)
        self.assertEqual(engine.busy_reason, "POSITION_EXIT_QUOTE")
        thread_type.return_value.start.assert_called_once()

    def test_pulsex_tax_output_is_found_by_read_only_swap_simulation(self):
        engine = Engine.__new__(Engine)
        engine.address = "0x0000000000000000000000000000000000000001"
        engine.verify_pulsex_v2_route = lambda _route: True
        engine.route_token_address = lambda symbol: {
            "PCOCK": "0x0000000000000000000000000000000000000002",
            "WPLS": "0x0000000000000000000000000000000000000003",
        }[symbol]
        allowance_call = SimpleNamespace(call=lambda: 1000)
        engine.token = lambda _symbol: SimpleNamespace(
            functions=SimpleNamespace(allowance=lambda *_args: allowance_call)
        )
        engine.call = lambda *_args: encode(["uint256[]"], [[1000, 1000]])
        simulated_min_outs = []

        def eth_call(tx):
            values = decode(
                ["uint256", "uint256", "address[]", "address", "uint256"],
                bytes.fromhex(tx["data"][10:]),
            )
            simulated_min_outs.append(values[1])
            if values[1] > 900:
                raise ValueError("execution reverted: actual received output below minimum")
            return b""

        engine.w3 = SimpleNamespace(eth=SimpleNamespace(call=eth_call))
        engine.is_transport_error = lambda _exc: False
        route = {"kind": "pulsex_v2", "tokens": ["PCOCK", "WPLS"], "pairs": [
            "0x0000000000000000000000000000000000000004"
        ]}

        measured = Engine.simulate_pulsex_v2_output(engine, route, 1000)

        self.assertEqual(measured, 900)
        self.assertGreater(len(simulated_min_outs), 0)
        self.assertTrue(all(0 < value <= 1000 for value in simulated_min_outs))

    def test_pulsex_v1_tax_output_uses_its_own_verified_router(self):
        engine = Engine.__new__(Engine)
        engine.address = "0x0000000000000000000000000000000000000001"
        engine.verify_pulsex_route = lambda route: self.assertEqual(route["kind"], "pulsex_v1")
        engine.route_token_address = lambda symbol: {
            "PCOCK": "0x0000000000000000000000000000000000000002",
            "WPLS": "0x0000000000000000000000000000000000000003",
        }[symbol]
        allowance_call = SimpleNamespace(call=lambda: 1000)
        captured = {"spender": None, "router": None}
        engine.token = lambda symbol: SimpleNamespace(
            functions=SimpleNamespace(allowance=lambda _owner, spender:
                (captured.update(spender=spender) or allowance_call))
        )
        engine.exit_route_spender = lambda _route: PULSEX_V1_ROUTER
        engine.call = lambda to, _data: (
            captured.update(router=to) or encode(["uint256[]"], [[1000, 1000]])
        )
        engine.w3 = SimpleNamespace(eth=SimpleNamespace(call=lambda _tx: b""))
        engine.is_transport_error = lambda _exc: False
        route = {"kind":"pulsex_v1","tokens":["PCOCK","WPLS"],"pairs":[
            "0x0000000000000000000000000000000000000004"
        ]}

        measured = Engine.simulate_pulsex_v1_output(engine, route, 1000)

        self.assertEqual(measured, 1000)
        self.assertEqual(captured["spender"], PULSEX_V1_ROUTER)
        self.assertEqual(captured["router"], PULSEX_V1_ROUTER)

    def test_exit_route_spender_separates_pulsex_generations(self):
        self.assertEqual(Engine.exit_route_spender(None, {"kind":"pulsex_v1"}), PULSEX_V1_ROUTER)
        self.assertEqual(Engine.exit_route_spender(None, {"kind":"pulsex_v2"}), PULSEX_V2_ROUTER)

    def test_pulsex_tax_simulation_refuses_without_exact_router_allowance(self):
        engine = Engine.__new__(Engine)
        engine.address = "0x0000000000000000000000000000000000000001"
        engine.verify_pulsex_v2_route = lambda _route: True
        allowance_call = SimpleNamespace(call=lambda: 99)
        engine.token = lambda _symbol: SimpleNamespace(
            functions=SimpleNamespace(allowance=lambda *_args: allowance_call)
        )
        engine.call = lambda *_args: (_ for _ in ()).throw(AssertionError("no quote after allowance failure"))
        route = {"kind": "pulsex_v2", "tokens": ["PCOCK", "WPLS"], "pairs": [
            "0x0000000000000000000000000000000000000004"
        ]}

        with self.assertRaisesRegex(RuntimeError, "exact allowance"):
            Engine.simulate_pulsex_v2_output(engine, route, 100)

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

    def test_cashout_queue_is_cancelled_if_tracked_position_changes(self):
        engine = bare_engine()
        engine.busy = False
        engine.cashout_requested = True
        engine.cashout_requested_entry_tx = "0xoriginal"
        engine.position["entry_tx"] = "0xreplacement"
        engine.last_error = None
        engine.log = lambda *_args, **_kwargs: None

        Engine._cashout_when_idle(engine)

        self.assertFalse(engine.cashout_requested)
        self.assertEqual(engine.cashout_status, "CANCELLED")
        self.assertEqual(engine.cashout_stage, "POSITION_CHANGED")
        self.assertIn("position changed", engine.cashout_error)

    def test_cashout_stage_updates_do_not_overwrite_running_status(self):
        engine = bare_engine()
        engine.cashout_status = "RUNNING"

        Engine._cashout_stage(engine, "TRANSFER_TAX_SIMULATION", "read-only simulation")

        self.assertEqual(engine.cashout_status, "RUNNING")
        self.assertEqual(engine.cashout_stage, "TRANSFER_TAX_SIMULATION")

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
