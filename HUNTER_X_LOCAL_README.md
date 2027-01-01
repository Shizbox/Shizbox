# HUNTER X 1.11.0 — PLS/WPLS Universal-Quote Adaptive Market Engine

**Status: draft feature branch; validation required. Do not treat this build as proven profitable or production-ready.** The implementation is staged for review and CI. No live transaction or wallet operation was performed while preparing this branch.

## What changes

HUNTER X can evaluate five trade targets with quote-asset-aware accounting:

| Trade target | Entry asset spent | Exit proceeds returned |
|---|---|---|
| PCOCK | WPLS (wrapped from native PLS when needed) | WPLS |
| PNS | WPLS (wrapped from native PLS when needed) | WPLS |
| DEX | WPLS (wrapped from native PLS when needed) | WPLS |
| LEND | WPLS (wrapped from native PLS when needed) | WPLS |
| HEX | WPLS (wrapped from native PLS when needed) | WPLS |

WPLS is the single quote asset for all five trade targets. Where a target has a direct WPLS pool, HUNTER X uses it; where a target is only paired with PCOCK, it can route WPLS → PCOCK → target and sell back along the reverse path. PCOCK is only an intermediate hop in that case; no PCOCK wallet balance is required. Native PLS above the protected 250,000 PLS reserve is counted as quote inventory at the 1:1 WPLS wrapping ratio. Before an entry, the signer wraps only the shortfall needed for that exact ticket, verifies the WPLS balance, and includes wrap gas in the round-trip cost model. The transaction sender verifies that wrap value plus gas leaves the protected reserve untouched. Returned sale proceeds stay in WPLS as the common quote inventory. Every pool leg must independently pass canonical Liberty V3 token, factory, fee-tier and Quoter checks. PulseX and 9mm are not executable until separate venue adapters are implemented and verified. No automatic unwrapping is performed.

Legacy position files without a `quote_asset` field are interpreted as PCOCK-quoted positions. Their saved quantity, entry cost, route, timestamp, transaction hash and recovery state are retained. A PCOCK target position must explicitly be WPLS-quoted.

## Automatic market regimes

The local signer keeps a six-hour rolling market baseline in `regime-history.json`. It persists both aggregate market observations and per-pool samples: five-minute volume, liquidity, turnover, transaction count, buy count, buy pressure and price.

The classifier has three states:

- **CALIBRATING:** it waits for at least 20 usable rolling observations. New entries are disabled while calibrating.
- **NORMAL:** normal configured allocation and existing adaptive profit targets apply.
- **LOW_VOLUME:** a sustained low-volume signal switches to smaller sequential entries. The state transition uses a three-scan confirmation streak and a higher recovery threshold to reduce mode-flapping.

Low-volume mode uses an 18% quote-inventory ticket, one tracked position at a time. Five completed low-volume round trips form the cycle/cadence objective; they are not five simultaneous positions and are not guaranteed to occur. The next ticket is opened only after the prior position has been fully exited and the next opportunity independently passes every gate.

The low-volume candidate filters currently require at least $10 five-minute pool volume, two transactions, at least one target-side buy, at least 55% target-side buy pressure, at least 0.005% five-minute turnover and the existing $1,500 liquidity floor. The code normalizes buy/sell counts to the target token side of the pair.

## What the learning layer does — and does not do

The current learner retains rolling market-state observations and uses the aggregate history to switch between CALIBRATING, NORMAL and LOW_VOLUME. Per-pool observations are retained for later comparison and research. This version does **not** yet train its thresholds or strategy weights from realized win/loss outcomes, and it does not contain a full historical replay/backtest engine. The live P/L journal and replay validation are still required before calling this a self-improving, evidence-proven trading strategy. A longer memory file is not, by itself, proof of a profitable edge.

## Execution and cost controls

Normal configured entry allocation remains 90% of the selected quote-asset balance, subject to the existing 90% deployment ceiling. Low-volume entries use 18%. Only one open tracked position is allowed, and a new order is blocked while an earlier transaction is uncertain.

Before a route is eligible for ranking, the engine estimates the exact-size entry and reverse exit, approval gas, swap gas and PLS gas converted into the position's quote asset. It then measures flat-price round-trip friction after the configured slippage allowance. Current maximum flat-price friction limits are 250 bps in normal mode and 100 bps in low-volume mode. A route that cannot produce a verified quote-denominated gas estimate is rejected.

Low-volume adaptive exit goals are +0.50% or +1.00% **net of the estimated entry and exit gas burden**, depending on measured market strength. The configured normal-mode adaptive targets remain separate. These are thresholds, not promised profits. A position is sold only when the fresh reverse quote satisfies its after-cost threshold and the signer rechecks it before broadcast.

Confirmed transaction receipts record actual PLS gas paid. New positions preserve entry gas in quote units at entry time. Legacy positions attempt to recover the entry receipt; when conversion is unavailable, automatic profit-exit eligibility stays locked rather than showing invented net profit. Exit estimates are clearly labelled estimates. Realized gross and net proceeds are recorded separately after a confirmed sale.

The protected **250,000 PLS** reserve remains reserved for gas. The signer independently checks the reserve before broadcast. Slippage remains a user profile setting; the default profile is 4 bps (0.04%).

## Dashboard

The five-asset cockpit uses one WPLS quote inventory across PCOCK, PNS, DEX, LEND and HEX, with quote-aware position and P/L labels, the automatic market-regime instrument, rolling-regime confidence, next 18% ticket, completed low-volume cycle count and five sequential ticket indicators. Reduced-motion preferences disable the decorative regime animation.

The compact ChatGPT report identifies WPLS as the common quote asset, available native-plus-wrapped quote inventory, regime state, sample counts, candidate route, estimated flat-round-trip friction, gas-conversion readiness and realized gross/net quote-denominated P/L.

## Local install

Run `START_HUNTER_X_LOCAL.bat` on Windows. The launcher pins the backend and dashboard source versions, checks for Python 3.14, installs the requirements, and starts the local signer. Enter the wallet key only into the local terminal's hidden prompt. It is not sent to GitHub or ChatGPT.

The user must separately hold:
- Native PLS above the protected reserve as the common trading inventory; the signer wraps only each required ticket into WPLS.
- Existing saved PCOCK-quoted positions retain their original quote accounting and verified reverse route until closed.
- At least 250,000 native PLS must remain untouched for gas.

Do not send private keys, recovery phrases or API credentials to chat, commit them to the repository, or put them in browser code.

## Validation still required before live use

This is the first 1.11.0 universal-quote implementation candidate. The branch still requires passing CI, regression testing against current PulseChain contracts and fresh pool state, paper/replay testing that models WPLS as the shared quote asset and legacy PCOCK-quoted position exits, and measured forward observation. This branch does not yet include a full historical replay engine or proof of a repeatable positive edge.

Keep autopilot off until code review and paper/replay evidence are complete. Even after that, begin with a small controlled amount. Never lower route verification, liquidity, volume, buy-flow, gas-conversion or friction gates just to force trade frequency.

HUNTER X is a research and execution tool, not a guarantee of profit or a financial adviser.
