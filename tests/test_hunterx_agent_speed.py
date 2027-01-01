import threading
import time
import unittest
from types import MethodType

from hunterx_local_agent import Engine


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


if __name__ == "__main__":
    unittest.main()
