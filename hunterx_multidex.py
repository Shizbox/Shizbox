"""Strict best-execution helpers for HUNTER X 1.12.0.

The module deliberately treats Umbra as an optional route challenger. It never
signs or broadcasts transactions; the local HUNTER X signer remains in control.
"""
from __future__ import annotations

import time
from decimal import Decimal, InvalidOperation
from typing import Any

import requests
from eth_abi import decode as abi_decode
from web3 import Web3

ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
WPLS_ADDRESS = "0xA1077a294dDE1B09bB078844df40758a5D0f9a27"
UMBRA_ROUTER = "0xEBdA883Db5E1157A1E6dBEa8Dc80F90B727c0fb0"
UMBRA_API = "https://umbra.finance"
ROUTE_TOLERANCE_USD = Decimal("0.05")
QUOTE_TIMEOUT_SECONDS = 7
BUILD_TIMEOUT_SECONDS = 7
BACKOFF_SECONDS = 20
EXECUTE_TUPLE_TYPE = (
    "(address,address,uint256,uint256,uint256,uint256,address,uint256,uint8,"
    "(uint16,(uint8,address,address,uint256,bytes32)[])[],bytes,bytes,uint256,uint256)"
)
EXECUTE_SELECTOR = Web3.keccak(text="execute(" + EXECUTE_TUPLE_TYPE + ")")[:4]


class UmbraError(RuntimeError):
    """A quote or build failed a safety or freshness check."""


def route_tolerance_pls_raw(pls_usd: Any, decimals: int = 18) -> int | None:
    """Convert the user's $0.05 route tolerance into native PLS base units."""
    try:
        price = Decimal(str(pls_usd))
        if not price.is_finite() or price <= 0 or decimals < 0 or decimals > 36:
            return None
        raw = (ROUTE_TOLERANCE_USD / price) * (Decimal(10) ** decimals)
        return max(1, int(raw))
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        return None


def choose_route_candidate(
    candidates: list[dict[str, Any]],
    pls_usd: Any,
    net_field: str = "netRoundtripRaw",
    tolerance_raw: int | None = None,
) -> dict[str, Any] | None:
    """Maximize net return, preferring simpler verified routes within five cents."""
    if not candidates:
        return None

    direct = [c for c in candidates if (c.get("route") or {}).get("kind") != "umbra"]
    aggregate = [c for c in candidates if (c.get("route") or {}).get("kind") == "umbra"]
    get_net = lambda c: int(c.get(net_field, 0) or 0)
    best_direct = max(direct, key=get_net, default=None)
    best_aggregate = max(aggregate, key=get_net, default=None)
    if best_direct is None:
        return best_aggregate or max(candidates, key=get_net)
    tolerance = tolerance_raw if tolerance_raw is not None else route_tolerance_pls_raw(pls_usd)

    def prefer_simple_near_best(group: list[dict[str, Any]]) -> dict[str, Any]:
        best = max(group, key=get_net)
        if tolerance is None or int(tolerance) <= 0:
            return best
        best_net = get_net(best)
        near = [c for c in group if best_net - get_net(c) < int(tolerance)]
        def route_cost(c: dict[str, Any]) -> tuple[int, int, int]:
            route = c.get("route") or {}
            tokens = route.get("tokens") or []
            hops = max(0, len(tokens) - 1) if tokens else int(route.get("hops", 999))
            gas = c.get("gasEstimate", c.get("totalGasEstimate", c.get("estimatedGas", 2**63 - 1)))
            try:
                gas_value = int(gas)
            except (TypeError, ValueError, OverflowError):
                gas_value = 2**63 - 1
            return hops, gas_value, -get_net(c)
        return min(near, key=route_cost)

    direct_choice = prefer_simple_near_best(direct)
    if best_aggregate is None:
        return direct_choice
    if tolerance is None or int(tolerance) <= 0:
        return best_direct
    # Switch away from the simpler direct execution path only for a material
    # (>= $0.05 USD) net round-trip improvement.
    return best_aggregate if get_net(best_aggregate) - get_net(best_direct) >= int(tolerance) else direct_choice


def _int_field(payload: dict[str, Any], key: str, *, positive: bool = True) -> int:
    try:
        value = int(payload.get(key))
    except (TypeError, ValueError, OverflowError):
        raise UmbraError("Umbra response is missing a valid " + key + ".")
    if positive and value <= 0:
        raise UmbraError("Umbra response " + key + " must be positive.")
    if not positive and value < 0:
        raise UmbraError("Umbra response " + key + " cannot be negative.")
    return value


def validate_umbra_quote(payload: Any) -> dict[str, Any]:
    """Accept only a full transaction simulation with no fatal token warning."""
    if not isinstance(payload, dict):
        raise UmbraError("Umbra quote response is not a JSON object.")
    verification = payload.get("verification")
    if not isinstance(verification, dict):
        raise UmbraError("Umbra quote has no verification result.")
    status = str(verification.get("status") or "")
    if status != "ExecuteSim":
        raise UmbraError("Umbra route rejected · verification status " + (status or "missing") +
                         "; a full ExecuteSim is required.")
    if verification.get("reasonRefuses") is True:
        raise UmbraError("Umbra explicitly refused this route: " +
                         str(verification.get("reason") or "unknown reason")[:120])
    tax_bps = verification.get("taxBps")
    if verification.get("feeOnTransfer") is True:
        # Taxed tokens are only eligible when Umbra measured the tax and the
        # complete execute() simulation included that tax in expectedOut.
        if tax_bps is None or verification.get("taxProbe") != "measured":
            raise UmbraError("Umbra flagged transfer tax but did not measure it; route excluded.")
    if tax_bps is not None:
        try:
            measured_tax = Decimal(str(tax_bps))
            if not measured_tax.is_finite() or measured_tax < 0 or measured_tax > 10000:
                raise UmbraError("Umbra returned an invalid transfer-tax measurement.")
        except (InvalidOperation, TypeError, ValueError):
            raise UmbraError("Umbra returned an invalid transfer-tax measurement.")
    expected_out = _int_field(payload, "expectedOut")
    gas = _int_field(payload, "gas")
    legs = payload.get("legs")
    if not isinstance(legs, list) or not legs:
        raise UmbraError("Umbra route has no priced execution legs.")
    venues: list[str] = []
    for leg in legs:
        if not isinstance(leg, dict):
            continue
        values = leg.get("venues")
        if isinstance(values, list):
            for venue in values:
                name = str(venue).strip()
                if name and name not in venues:
                    venues.append(name)
    pls_usd = payload.get("plsUsd")
    try:
        if pls_usd is not None and Decimal(str(pls_usd)) <= 0:
            pls_usd = None
    except (InvalidOperation, TypeError, ValueError):
        pls_usd = None
    return {
        "expectedOut": expected_out,
        "gas": gas,
        "verification": verification,
        "venues": venues,
        "plsUsd": pls_usd,
        "priceImpactBps": payload.get("priceImpactBps"),
        "legs": legs,
        "quotedAtMonotonic": time.monotonic(),
    }


def validate_umbra_build(
    payload: Any,
    amount: int,
    token_in: str,
    reviewed_min_out: int,
    recipient: str,
    token_out: str,
) -> dict[str, Any]:
    """Validate single-use signed calldata before the local signer simulates it."""
    if not isinstance(payload, dict):
        raise UmbraError("Umbra build response is not a JSON object.")
    router = str(payload.get("router") or "")
    if router.lower() != UMBRA_ROUTER.lower():
        raise UmbraError("Umbra build returned an unexpected router address.")
    calldata = payload.get("calldata")
    if not isinstance(calldata, str) or not calldata.startswith("0x"):
        raise UmbraError("Umbra build calldata is missing.")
    raw_data = calldata[2:]
    if not raw_data or len(raw_data) % 2 or any(ch not in "0123456789abcdefABCDEF" for ch in raw_data):
        raise UmbraError("Umbra build calldata is not valid hex.")
    calldata_bytes = bytes.fromhex(raw_data)
    if calldata_bytes[:4] != EXECUTE_SELECTOR:
        raise UmbraError("Umbra build is not the verified UmbraRouterV7 execute() call.")
    try:
        params = abi_decode([EXECUTE_TUPLE_TYPE], calldata_bytes[4:])[0]
    except Exception as exc:
        raise UmbraError("Umbra execute() calldata could not be decoded.") from exc
    encoded_token_in, encoded_token_out, encoded_amount, encoded_min_out = params[:4]
    encoded_recipient = params[6]
    encoded_flags = int(params[8])
    encoded_paths = params[9]
    if not encoded_paths:
        raise UmbraError("Umbra calldata contains no executable paths.")
    # Umbra uses address(0) for native PLS at the transaction boundary,
    # but the router normalizes native assets to WPLS inside each execution hop.
    normalized_token_in = (
        WPLS_ADDRESS if str(encoded_token_in).lower() == ZERO_ADDRESS.lower()
        else str(encoded_token_in)
    )
    normalized_token_out = (
        WPLS_ADDRESS if str(encoded_token_out).lower() == ZERO_ADDRESS.lower()
        else str(encoded_token_out)
    )
    portions = 0
    for path in encoded_paths:
        try:
            portion_bps, hops = path
        except (TypeError, ValueError):
            raise UmbraError("Umbra calldata contains a malformed split path.")
        if int(portion_bps) <= 0 or not isinstance(hops, (list, tuple)) or not hops:
            raise UmbraError("Umbra calldata contains an empty or zero-allocation path.")
        portions += int(portion_bps)
        expected_hop_input = normalized_token_in
        for hop_index, hop in enumerate(hops):
            if not isinstance(hop, (list, tuple)) or len(hop) != 5:
                raise UmbraError("Umbra calldata contains a malformed execution hop.")
            hop_token_in = str(hop[1])
            hop_token_out = str(hop[2])
            if hop_token_in.lower() != expected_hop_input.lower():
                raise UmbraError(
                    "Umbra path token continuity mismatch at hop " + str(hop_index) + "."
                )
            expected_hop_input = hop_token_out
        if expected_hop_input.lower() != normalized_token_out.lower():
            raise UmbraError(
                "Umbra path does not terminate at the reviewed output token "
                "(native PLS paths must terminate at WPLS)."
            )
    if portions != 10000:
        raise UmbraError("Umbra split-path allocations do not sum to 10000 bps.")
    if str(encoded_recipient).lower() != str(recipient).lower():
        raise UmbraError("Umbra calldata recipient does not match the local wallet.")
    if str(encoded_token_in).lower() != str(token_in).lower():
        raise UmbraError("Umbra calldata input token does not match the reviewed route.")
    if str(encoded_token_out).lower() != str(token_out).lower():
        raise UmbraError("Umbra calldata output token does not match the reviewed route.")
    if int(encoded_amount) != int(amount):
        raise UmbraError("Umbra calldata amount does not match the exact reviewed input.")
    if int(encoded_min_out) < int(reviewed_min_out):
        raise UmbraError("Umbra calldata weakens the locally reviewed minOut.")
    value = _int_field(payload, "value", positive=False)
    native_in = str(token_in).lower() == ZERO_ADDRESS.lower()
    native_out = str(token_out).lower() == ZERO_ADDRESS.lower()
    if bool(encoded_flags & 2) != native_in:
        raise UmbraError("Umbra calldata native-input flag does not match the input token.")
    if bool(encoded_flags & 4) != native_out:
        raise UmbraError("Umbra calldata native-output flag does not match the output token.")
    if native_in and value != int(amount):
        raise UmbraError("Umbra native-input value does not equal the exact reviewed PLS amount.")
    if not native_in and value != 0:
        raise UmbraError("Umbra ERC-20 input unexpectedly includes native PLS value.")
    if bool(payload.get("nativeIn")) != native_in:
        raise UmbraError("Umbra build nativeIn flag does not match the input token.")
    min_out = _int_field(payload, "minOut")
    _int_field(payload, "expectedOut")
    if min_out < int(reviewed_min_out) or min_out != int(encoded_min_out):
        raise UmbraError("Umbra build response minOut does not match the protected calldata floor.")
    return {
        "router": router,
        "calldata": calldata,
        "value": value,
        "minOut": min_out,
        "expectedOut": int(payload["expectedOut"]),
        "encodedRecipient": Web3.to_checksum_address(encoded_recipient),
        "encodedTokenIn": Web3.to_checksum_address(encoded_token_in),
        "encodedTokenOut": Web3.to_checksum_address(encoded_token_out),
        "encodedAmount": int(encoded_amount),
        "encodedMinOut": int(encoded_min_out),
        "gas": payload.get("gas"),
        "nativeIn": native_in,
        "nativeOut": native_out,
    }


class UmbraClient:
    """Rate-aware HTTP client for strict quote + fresh one-shot build calls."""

    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.blocked_until = 0.0
        self.last_status = "NOT_CHECKED"
        self.last_error = ""
        self.last_quote: dict[str, Any] | None = None
        self.quote_count = 0
        self.build_count = 0

    def _post(self, endpoint: str, body: dict[str, Any], timeout: int) -> dict[str, Any]:
        now = time.monotonic()
        if now < self.blocked_until:
            raise UmbraError("Umbra API backoff active after a rate-limit or service response.")
        try:
            response = self.session.post(
                UMBRA_API + endpoint,
                json=body,
                timeout=timeout,
                headers={"Content-Type": "application/json", "User-Agent": "HUNTER-X/1.12.0"},
            )
            if response.status_code in (429, 503):
                self.blocked_until = time.monotonic() + BACKOFF_SECONDS
                self.last_status = "BACKOFF_" + str(response.status_code)
                self.last_error = "Umbra API rate-limited or temporarily overloaded."
                raise UmbraError(self.last_error)
            if response.status_code >= 400:
                detail = (getattr(response, "text", "") or "")[:240]
                raise UmbraError("Umbra HTTP " + str(response.status_code) + (": " + detail if detail else "."))
            result = response.json()
            if not isinstance(result, dict):
                raise UmbraError("Umbra API returned an invalid JSON body.")
            return result
        except UmbraError:
            raise
        except requests.RequestException as exc:
            self.last_status = "NETWORK_ERROR"
            self.last_error = type(exc).__name__
            raise UmbraError("Umbra API request failed · " + type(exc).__name__) from exc
        except ValueError as exc:
            self.last_status = "INVALID_JSON"
            self.last_error = "Invalid JSON"
            raise UmbraError("Umbra API response was not valid JSON.") from exc

    def quote(self, token_in: str, token_out: str, amount: int) -> dict[str, Any]:
        amount = int(amount)
        if amount <= 0:
            raise UmbraError("Umbra quote amount must be positive.")
        raw = self._post("/quote", {
            "tokenIn": str(token_in),
            "tokenOut": str(token_out),
            "amount": str(amount),
        }, QUOTE_TIMEOUT_SECONDS)
        quote = validate_umbra_quote(raw)
        self.last_quote = quote
        self.last_status = "EXECUTE_SIM"
        self.last_error = ""
        self.quote_count += 1
        return quote

    def build(
        self,
        token_in: str,
        token_out: str,
        amount: int,
        recipient: str,
        slippage_bps: int,
        reviewed_min_out: int,
    ) -> dict[str, Any]:
        amount = int(amount)
        reviewed_min_out = int(reviewed_min_out)
        if amount <= 0 or reviewed_min_out <= 0:
            raise UmbraError("Umbra build amount and minimum output must be positive.")
        raw = self._post("/build", {
            "tokenIn": str(token_in),
            "tokenOut": str(token_out),
            "amount": str(amount),
            "recipient": str(recipient),
            "slippageBps": int(slippage_bps),
            "minOut": str(reviewed_min_out),
        }, BUILD_TIMEOUT_SECONDS)
        build = validate_umbra_build(raw, amount, token_in, reviewed_min_out, recipient, token_out)
        self.build_count += 1
        self.last_status = "BUILD_VALIDATED"
        self.last_error = ""
        return build
