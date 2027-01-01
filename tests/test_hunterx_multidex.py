import unittest

from eth_abi import encode as abi_encode

from hunterx_multidex import (
    UMBRA_ROUTER,
    ZERO_ADDRESS,
    WPLS_ADDRESS,
    UmbraError,
    choose_route_candidate,
    route_tolerance_pls_raw,
    validate_umbra_build,
    validate_umbra_quote,
    EXECUTE_TUPLE_TYPE,
    EXECUTE_SELECTOR,
)


class RouteToleranceTests(unittest.TestCase):
    def setUp(self):
        self.pls_usd = "0.000005"

    def test_five_cents_converts_to_native_pls_wei(self):
        raw = route_tolerance_pls_raw(self.pls_usd)
        self.assertEqual(raw, 10_000 * 10**18)

    def test_invalid_price_does_not_create_a_tolerance(self):
        for price in (None, 0, -1, "nan", "not-a-price"):
            self.assertIsNone(route_tolerance_pls_raw(price))

    def test_direct_route_wins_when_aggregate_edge_is_below_five_cents(self):
        direct = {"route": {"kind": "direct"}, "netRoundtripRaw": 10**21}
        aggregate = {"route": {"kind": "umbra"}, "netRoundtripRaw": 10**21 + 10**22 - 1}
        self.assertIs(choose_route_candidate([direct, aggregate], self.pls_usd), direct)

    def test_aggregate_route_wins_at_five_cents_or_more(self):
        direct = {"route": {"kind": "direct"}, "netRoundtripRaw": 10**21}
        aggregate = {"route": {"kind": "umbra"}, "netRoundtripRaw": 10**21 + 10**22}
        self.assertIs(choose_route_candidate([direct, aggregate], self.pls_usd), aggregate)

    def test_direct_route_wins_when_pls_usd_is_unknown(self):
        direct = {"route": {"kind": "direct"}, "netRoundtripRaw": 100}
        aggregate = {"route": {"kind": "umbra"}, "netRoundtripRaw": 10**30}
        self.assertIs(choose_route_candidate([direct, aggregate], None), direct)

    def test_simpler_direct_route_wins_within_five_cents(self):
        simple = {"route": {"kind": "direct", "tokens": ["WPLS", "PNS"]},
                  "gasEstimate": 100, "netRoundtripRaw": 1000}
        higher_net = {"route": {"kind": "direct", "tokens": ["WPLS", "PCOCK", "PNS"]},
                      "gasEstimate": 80, "netRoundtripRaw": 999}
        self.assertIs(choose_route_candidate([higher_net, simple], self.pls_usd,
                                             tolerance_raw=2), simple)

    def test_aggregate_route_can_stand_alone(self):
        aggregate = {"route": {"kind": "umbra"}, "netRoundtripRaw": 100}
        self.assertIs(choose_route_candidate([aggregate], self.pls_usd), aggregate)


class UmbraQuoteValidationTests(unittest.TestCase):
    def quote(self, **verification):
        return {
            "expectedOut": "123456789",
            "gas": "250000",
            "plsUsd": "0.000005",
            "priceImpactBps": 24,
            "legs": [{"venues": ["PulseX V2", "9mm V3"]}],
            "verification": {
                "status": "ExecuteSim",
                "reasonRefuses": False,
                "feeOnTransfer": False,
                **verification,
            },
        }

    def test_accepts_full_execute_sim_quote(self):
        parsed = validate_umbra_quote(self.quote())
        self.assertEqual(parsed["expectedOut"], 123456789)
        self.assertEqual(parsed["gas"], 250000)
        self.assertEqual(parsed["venues"], ["PulseX V2", "9mm V3"])

    def test_rejects_quoter_only_or_unverifiable_status(self):
        for status in ("ViaQuoter", "Verified", "Unverifiable", "failed"):
            with self.subTest(status=status):
                with self.assertRaises(UmbraError):
                    validate_umbra_quote(self.quote(status=status))

    def test_rejects_explicit_refusal(self):
        with self.assertRaises(UmbraError):
            validate_umbra_quote(self.quote(reasonRefuses=True, reason="simulation refused"))

    def test_rejects_unknown_transfer_tax(self):
        with self.assertRaises(UmbraError):
            validate_umbra_quote(self.quote(feeOnTransfer=True, taxBps=None, taxProbe="unknown"))

    def test_accepts_measured_transfer_tax_when_full_simulation_passes(self):
        parsed = validate_umbra_quote(
            self.quote(feeOnTransfer=True, taxBps=250, taxProbe="measured")
        )
        self.assertEqual(parsed["expectedOut"], 123456789)

    def test_rejects_invalid_tax_measurement(self):
        with self.assertRaises(UmbraError):
            validate_umbra_quote(self.quote(taxBps=10001))


class UmbraBuildValidationTests(unittest.TestCase):
    recipient = "0x00000000000000000000000000000000000000aa"
    token_in = ZERO_ADDRESS
    token_out = "0x00000000000000000000000000000000000000bb"

    def calldata(self, recipient=None, token_in=None, token_out=None, amount=5 * 10**18, min_out=900, paths=None):
        resolved_in = token_in or self.token_in
        resolved_out = token_out or self.token_out
        hop_input = WPLS_ADDRESS if resolved_in.lower() == ZERO_ADDRESS.lower() else resolved_in
        hop_output = WPLS_ADDRESS if resolved_out.lower() == ZERO_ADDRESS.lower() else resolved_out
        path = (10000, ((0, hop_input, hop_output, 0, bytes(32)),))
        native_in = resolved_in.lower() == ZERO_ADDRESS.lower()
        native_out = resolved_out.lower() == ZERO_ADDRESS.lower()
        flags = (2 if native_in else 0) | (4 if native_out else 0)
        params = (
            resolved_in, resolved_out, amount, min_out,
            0, 1, recipient or self.recipient, 2_000_000_000,
            flags, [path] if paths is None else paths,
            b"", b"", 0, 0,
        )
        return "0x" + (EXECUTE_SELECTOR + abi_encode([EXECUTE_TUPLE_TYPE], [params])).hex()

    def build(self, **overrides):
        payload = {
            "router": UMBRA_ROUTER, "calldata": self.calldata(),
            "value": str(5 * 10**18), "minOut": "900",
            "expectedOut": "1000", "nativeIn": True,
        }
        payload.update(overrides)
        return payload

    def test_accepts_exact_native_pls_value_and_reviewed_min_out(self):
        parsed = validate_umbra_build(
            self.build(), 5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
        )
        self.assertEqual(parsed["value"], 5 * 10**18)
        self.assertTrue(parsed["nativeIn"])

    def test_rejects_wrong_recipient(self):
        with self.assertRaises(UmbraError):
            validate_umbra_build(
                self.build(calldata=self.calldata(recipient="0x00000000000000000000000000000000000000bb")),
                5 * 10**18, ZERO_ADDRESS, 900,
                "0x00000000000000000000000000000000000000aa", self.token_out
            )

    def test_rejects_empty_execution_paths(self):
        with self.assertRaises(UmbraError):
            validate_umbra_build(
                self.build(calldata=self.calldata(paths=[])),
                5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
            )

    def test_accepts_native_pls_output_wrapped_as_wpls_on_last_hop(self):
        erc20_input = "0x0000000000000000000000000000000000000010"
        payload = self.build(
            calldata=self.calldata(token_in=erc20_input, token_out=ZERO_ADDRESS),
            value="0",
            nativeIn=False,
        )
        parsed = validate_umbra_build(
            payload, 5 * 10**18, erc20_input, 900, self.recipient, ZERO_ADDRESS
        )
        self.assertEqual(parsed["encodedTokenOut"].lower(), ZERO_ADDRESS.lower())
        self.assertTrue(parsed["nativeOut"])

    def test_rejects_native_pls_output_if_final_hop_does_not_end_in_wpls(self):
        erc20_input = "0x0000000000000000000000000000000000000010"
        wrong_path = (10000, ((0, erc20_input,
            "0x00000000000000000000000000000000000000cc", 0, bytes(32)),))
        payload = self.build(
            calldata=self.calldata(token_in=erc20_input, token_out=ZERO_ADDRESS, paths=[wrong_path]),
            value="0",
            nativeIn=False,
        )
        with self.assertRaisesRegex(UmbraError, "native PLS paths must terminate at WPLS"):
            validate_umbra_build(
                payload, 5 * 10**18, erc20_input, 900, self.recipient, ZERO_ADDRESS
            )

    def test_rejects_discontinuous_multi_hop_path(self):
        first_out = "0x0000000000000000000000000000000000000020"
        wrong_second_in = "0x0000000000000000000000000000000000000021"
        bad_path = (10000, (
            (0, WPLS_ADDRESS, first_out, 0, bytes(32)),
            (0, wrong_second_in, self.token_out, 0, bytes(32)),
        ))
        payload = self.build(calldata=self.calldata(paths=[bad_path]))
        with self.assertRaisesRegex(UmbraError, "token continuity mismatch"):
            validate_umbra_build(
                payload, 5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
            )

    def test_rejects_path_allocation_not_equal_to_ten_thousand_bps(self):
        bad_path = (9999, ((0, "0xA1077a294dDE1B09bB078844df40758a5D0f9a27",
                            self.token_out, 0, bytes(32)),))
        with self.assertRaises(UmbraError):
            validate_umbra_build(
                self.build(calldata=self.calldata(paths=[bad_path])),
                5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
            )

    def test_rejects_path_that_terminates_at_wrong_token(self):
        bad_path = (10000, ((0, "0xA1077a294dDE1B09bB078844df40758a5D0f9a27",
                            "0x00000000000000000000000000000000000000cc", 0, bytes(32)),))
        with self.assertRaises(UmbraError):
            validate_umbra_build(
                self.build(calldata=self.calldata(paths=[bad_path])),
                5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
            )

    def test_rejects_unexpected_router(self):
        with self.assertRaises(UmbraError):
            validate_umbra_build(
                self.build(router="0x0000000000000000000000000000000000000001"),
                5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
            )

    def test_rejects_wrong_native_value(self):
        with self.assertRaises(UmbraError):
            validate_umbra_build(
                self.build(value=str(4 * 10**18)),
                5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
            )

    def test_rejects_weakened_min_out(self):
        with self.assertRaises(UmbraError):
            validate_umbra_build(
                self.build(minOut="899"),
                5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
            )

    def test_rejects_invalid_calldata(self):
        with self.assertRaises(UmbraError):
            validate_umbra_build(
                self.build(calldata="0x12zz"),
                5 * 10**18, ZERO_ADDRESS, 900, self.recipient, self.token_out
            )

    def test_erc20_build_must_not_attach_native_value(self):
        erc20_input = "0x0000000000000000000000000000000000000010"
        payload = self.build(calldata=self.calldata(token_in=erc20_input), value="0", nativeIn=False)
        parsed = validate_umbra_build(payload, 5 * 10**18, erc20_input, 900, self.recipient, self.token_out)
        self.assertEqual(parsed["value"], 0)
        self.assertFalse(parsed["nativeIn"])


if __name__ == "__main__":
    unittest.main()
