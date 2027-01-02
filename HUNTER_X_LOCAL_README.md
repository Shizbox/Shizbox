# HUNTER X 2.9.0 — STARSHIP FLIGHT DECK

**Status: 2.9.0 candidate on draft PR #8.** Final PR-head CI run #756 passed all checks and **88 unit tests**. Runtime source revision: `9c5df3a683000053b69308c09314abe8611f7271`. The Windows launcher pins all four downloaded runtime files to that exact source revision, and the file hashes were verified against it.

## 2.9.0 — full application redesign

HUNTER X is now presented as one immersive flight console, not a page of stacked cards. The header, wallet equity, realized trade ledger, portfolio, live market field, price traces, intelligence, animated liquid vials, profit gauges, controls, pair details, pool map, activity, dedicated wallet, route readiness and signer profile all live inside the same scrollable cockpit hull.

- Single beveled black-metal hull with smoked transparent glass, reflective chrome edges, neon cyan/lime/violet instrument lighting, 3D perspective tilt and pointer-responsive parallax.
- The old separate Advanced drawer is removed. Market, wallet, route and signer systems are permanently part of the same instrument surface.
- The former NEXUS-branded panel is now a tactical route projection. The five-asset live market plot and liquid-vial instruments are embedded directly in the flight deck.
- The five animated vials continue to reflect current pool liquidity, five-minute volume and buy pressure. Canvas animation and CSS depth respect reduced-motion settings.
- All existing interactive controls remain live: PCOCK/PNS/DEX/LEND/HEX selection and switches, target adjustment, slippage, Force Buy, Cash Out, autopilot, portfolio tracking and signer retry. No control has been replaced with a static mockup.
- The entire dashboard is contained in one shell with a single internal scroll surface; there are no separate page-level dashboard cards.

## Reliability carried into 2.9.0

- The reported `p is not defined` runtime bug is corrected. CI now checks extracted dashboard JavaScript for undefined names with ESLint `no-undef`.
- Browser and signer market feeds fail independently by symbol; a broken feed no longer discards successful market data. Failed assets retry on the next scan and render errors are distinguished from feed errors.
- Local signer status retries with exponential backoff from 2 to 30 seconds, single-flight status requests, manual retry and a reconnect attempt when the tab becomes visible. A browser cannot start a stopped Windows process; launch the local terminal again if it was closed.
- Settings schema 8 enables PCOCK, PNS, DEX, LEND and HEX once on first migration; user selections are persisted after that.

## Verification

[Final PR CI run #756](https://github.com/Shizbox/Shizbox/actions/runs/53267317027) passed Python compilation, pyflakes, **88 unit tests**, route-safety/$0.05 checks, JavaScript syntax, ESLint no-undef, optional market-tile DOM test and import/strategy/reserve smoke tests.

Launcher: [START_HUNTER_X_LOCAL.bat](https://github.com/Shizbox/Shizbox/blob/hunterx-2.1.2-native-pls-cashout-fix/START_HUNTER_X_LOCAL.bat)

PR #8 remains open as a draft and is not merged. AUTO remains OFF by default. No live transaction was sent by this UI change. Start 2.9.0, verify both agent and dashboard show 2.9.0, confirm the five enabled assets and feeds, and inspect wallet, positions, Cash Out and the new cockpit before arming.

---

## What changed in 2.9.0

- **Fixed the reported `p is not defined` error.** `renderAutonomyBoard()` referenced an undeclared local `p` when choosing the LOW_VOLUME/NORMAL cycle schedule. It now reads the active tracked position from `state.position`. CI runs ESLint `no-undef` against the extracted dashboard JavaScript so another undefined reference is caught.
- **Market feed recovery:** browser and signer feed requests are handled per symbol. A failed PCOCK/PNS/DEX/LEND/HEX/WPLS request is recorded by symbol; successful symbols remain available and the failed symbol is retried on the next scan. Dashboard-render exceptions are reported separately from network/feed failures.
- **Signer retry:** the dashboard retries `127.0.0.1:8765` with exponential backoff from 2 to 30 seconds, prevents overlapping status requests, supports a manual “Retry signer now” button, and retries when the tab becomes visible again. The browser cannot restart a stopped Windows process; when the signer terminal is closed, start the launcher again.
- **All assets ON once:** settings schema 8 enables PCOCK, PNS, DEX, LEND and HEX on the first migration from any earlier schema. Later schema-8 settings preserve the user's saved choices, so the user can choose the asset universe in the cockpit.
- **Obsidian Liquid Core:** the cockpit is contained in one continuous black-metal shell with optical-glass panels, polished chrome highlights, neon accents and the existing interactive live market orbit, P/L instrument, portfolio matrix and animated liquid-vial canvas. The vial fluid height, wave motion, glow and bubbles are driven by live liquidity, five-minute volume and buy pressure; reduced-motion preference is respected.
- The single-module controls retain version gating, market selection, per-asset switches, Force Buy, target adjustment, slippage, active-lot Cash Out, portfolio tracking and the existing signer protections.

## Preserved trading constraints

LOW_VOLUME still allows up to three distinct tracked assets; NORMAL remains one. The 90% aggregate exposure cap, 250,000 PLS reserve, 0.04% slippage, route-quality/friction filters, exact approvals and receipt/balance-delta confirmation remain. AUTO remains OFF after launch; no live trade is sent by a code update. A feed retry or prettier cockpit does not guarantee that an eligible profitable route exists.

## Validation and activation

The latest green complete checkpoint is [PR CI run #741](https://github.com/Shizbox/Shizbox/actions/runs/53265298717): Python compilation, pyflakes, **88 unit tests**, dashboard syntax, ESLint no-undef, optional market-tile DOM test and import/strategy smoke test all passed. A new CI run is triggered by the final tab-focus guard; the launcher should not be used as a live-trading release until the updated PR-head run is green.

Launcher: [START_HUNTER_X_LOCAL.bat](https://github.com/Shizbox/Shizbox/blob/hunterx-2.1.2-native-pls-cashout-fix/START_HUNTER_X_LOCAL.bat)

PR #8 remains a draft. Start 2.9.0 with AUTO OFF and confirm agent/dashboard version agreement, all five asset switches, live feeds, signer retry, copied report, and portfolio/Cash Out UI before explicitly arming.

---

# HUNTER X 2.7.0 — Faster NORMAL cadence + three-position LOW_VOLUME portfolio

**Status: 2.7.0 draft; GitHub Actions PR run #717 PASSED all checks and all 86 unit tests.** The launcher pins its four runtime files to tested source commit `8d95f30aae4fc73dd95aa64d80abf702bfa2ec5f`; all four runtime-file blob hashes match that exact revision. Keep AUTO OFF for the first local observation; verify agent/dashboard 2.7.0, each restored lot, token balances, reverse routes and active-lot Cash Out before explicitly arming. No live trade was sent by these code changes.

## HUNTER X 2.7.0 — faster decision loop and tracked portfolio

Final PR CI run #717: https://github.com/Shizbox/Shizbox/actions/runs/53263600870

Final push CI run #716: https://github.com/Shizbox/Shizbox/actions/runs/53263595990

Launcher: [START_HUNTER_X_LOCAL.bat](https://github.com/Shizbox/Shizbox/blob/hunterx-2.7.0-three-position-engine/START_HUNTER_X_LOCAL.bat)


- NORMAL polling moves from 15 seconds to **5 seconds**; market-board scan minimum is **5 seconds**, position valuation refresh is **3 seconds**, and adaptive exit-market cache is **5 seconds**. LOW_VOLUME keeps **3-second** polling.
- LOW_VOLUME can hold **up to three distinct target assets concurrently**. Duplicate target lots are blocked so wallet-balance deltas remain attributable to a single position per token. NORMAL remains capped at one open position.
- Every lot has its own route, entry hash, actual amount and cost, entry regime, gas basis, age and exit checks. The local EOA signer still serializes transactions; this is three tracked positions, not three simultaneous transactions.
- The saved position file now supports a schema-2 portfolio. It reads the previous single-position format and migrates it in memory, then persists a portfolio list. Startup preflight re-verifies every saved lot's token balance, route identity and reverse quote before AUTO can be armed.
- Autopilot evaluates every open lot for exit independently. Cash Out remains an explicit sale of the **currently active lot only**; its receipt and wallet deltas must be confirmed before that lot is removed. Remaining lots stay saved and managed. Re-arm or use Cash Out again for the next active lot.
- LOW_VOLUME tickets remain 30% of then-available quote inventory, with the 90% aggregate exposure ceiling, 100-bps flat round-trip friction ceiling, 4-bps slippage setting, route simulations, exact approvals and 250,000 PLS reserve intact. The three tickets draw from the remaining spendable balance rather than each receiving 30% of the original balance.
- The dashboard and copied report identify the 2.7.0 backend, show the current open-lot count and maximum, display the tracked target symbols and expose the faster operating cadence. The visible position panel and Cash Out button identify the currently active lot.
- Each lot's exit calculation now receives its own position record: quote asset, cost basis, entry gas, age, regime, recovery latch, peak-profit trail and last exit status are not borrowed from the selected lot. Exact approval and measured exit preparation gas are persisted against the matching lot.
- Adaptive exit-market caching is keyed per asset, so a three-position cycle retains independent five-second market-analysis caches.
- If one lot's exit check fails, its error is stored and displayed in its portfolio slot while the signer still checks the other lots. New entries are blocked for that degraded cycle, and manual Force Buy is also blocked while any lot has an unresolved exit error; a clean exit valuation clears the error.
- The copied report now receives the actual NORMAL/LOW_VOLUME polling, scan, valuation-refresh and adaptive-cache values. The 2.7.0 cadence line should no longer report these values as n/a.
- The live cockpit includes a new animated three-slot portfolio orbit array. It shows each tracked asset, quote cost and hold age without inventing a current P/L mark; empty slots clearly distinguish eligible LOW_VOLUME capacity from slots locked by the NORMAL one-position cap.
- AUTO still defaults OFF. A faster polling rate and a larger number of tracked opportunities do not establish a profitable edge, guarantee fills or guarantee the $1,000 goal. The bot must still reject routes whose after-gas edge is insufficient or whose output cannot be validated.

**Activation checklist:** wait for the complete CI workflow; confirm the Windows launcher pins the exact tested agent and dashboard commit; start with AUTO OFF; verify 2.7.0 agent/dashboard version agreement, restored portfolio count, balances, route checks, the three-position cap, and active-lot Cash Out in a local observation session. Do not infer live readiness from CI alone.

## HUNTER X 2.6.0 — previous release details

## HUNTER X 2.6.0 · faster capital rotation and manual stop-loss

### Corrected global asset switches
The five global trade-universe controls (PCOCK, PNS, DEX, LEND and HEX) now use explicit click listeners attached inside the dashboard's private JavaScript scope. The old inline `onclick` handlers could not resolve the IIFE-scoped toggle function, so clicks did nothing. The listeners update the persistent signer setting through the local API. OFF continues to mean monitoring ON / new buys OFF; tracked-position exit and Cash Out remain available. CI asserts all five listeners exist and the old inline handler is absent.

### Profit schedule scaled 25% lower
- Default configured ceiling: **+2.25%** (from +3.00%).
- Adaptive floor / middle: **+1.13% / +1.88%**.
- LOW_VOLUME exit targets: **+0.50% / +0.75% net**.
- Trailing activation: **+2.25% peak**, 0.75% giveback, +1.13% net lock.
- Thirty-minute recovery floor: **+0.38%**.
- Target controls now adjust in 0.01% increments and accept +0.38% through +11.25%.

Saved user take-profit values from schema v4 and earlier are proportionally reduced by 25% in schema v5. The schema v6 stop-loss update preserved existing schema-v5 take-profit values without scaling them a second time; schema v7 adds the fast-rotation PCOCK-lane restore while preserving other saved asset OFF selections. Legacy pre-v4 +0.50% / +1.00% ceilings retain the prior migration behavior first, then are scaled. Existing 0.04% slippage and all low-volume route/friction rejection gates remain intact.

### Optional manual net-of-gas stop-loss · OFF by default
The stop-loss is now **disabled by default**, including when a 2.5.0 schema-v5 settings file is migrated. It cannot trigger an automatic loss exit unless the user explicitly arms the **MANUALLY ARM STOP-LOSS** control in the cockpit. This setting is independent of AUTO: when the user has manually armed the guard, the signer can execute the configured stop-loss even with AUTO profit exits off.

The slider selects a net loss threshold from **1% through 10% in 1% increments**. The threshold and enable state are persisted by the local signer. The signer re-reads the saved settings for every exit check and validates the fresh reverse route, configured slippage, entry gas and estimated exit/preparation gas before it can trigger. If the route or transfer-tax result cannot be verified, the bot does not invent a measured loss or sell using gross-only output.

PulseX v1/v2 fee-on-transfer exits still require a confirmed exact allowance for the saved position size before receiver output is measured. The local signer uses a position-sized approval (never unlimited), then simulates recipient output. Actual approval gas is saved separately in the position and included in realized net P/L.

A manually selected stop threshold is a trigger, **not a guaranteed maximum realized loss**: the market can move between quote and confirmation, and a transaction can fail its slippage/minimum-output check. Exact approvals may require one or two on-chain approval transactions and gas when a route has no sufficient allowance. Turning an asset OFF never disables Cash Out or other tracked-position reconciliation.

### Reporting / execution audit
The exit report now identifies whether the manual stop-loss is armed, its selected threshold and any trigger reason, measured exit route, exact pool/fee legs, entry and exit gas, separate exit-approval preparation gas, and proceeds. Cash Out net P/L includes pre-existing exact-approval gas as well as entry and sell gas. The copied report continues to show partial USD mark coverage rather than presenting a partial USD sum as a complete ledger value.

This is software risk control, not proof of profitable trading. The 117-bps PNS route remains blocked against the 100-bps LOW_VOLUME friction ceiling; that guard was deliberately not loosened. A stale wallet-shortfall valuation warning is cleared once the tracked position is confirmed closed, while a genuine shortfall on an open position still blocks selling until reconciliation. AUTO remains OFF by default.


### Five-times-faster LOW_VOLUME rotation
- Low-volume exit timing is **2 minutes at base, 3 minutes at half-target, and a 6-minute breakeven-recovery checkpoint**, five times shorter than the former 30-minute recovery window.
- Low-volume targets are **+0.50% / +0.75% net** before the time taper reaches the +0.38% floor. At the 6-minute checkpoint, underwater positions seek net breakeven; the bot does not force a loss sale.
- Normal-regime positions retain the existing 10 / 15 / 30-minute schedule.
- Low-volume tickets increase from **18% to 30%** of available quote inventory, bounded by the 90% aggregate cap. The existing 100-bps low-volume flat-round-trip friction ceiling, route simulation, gas conversion, and slippage checks are unchanged.
- The low-volume loop interval is **3 seconds** (normal remains 15 seconds). While a position is open, the signer no longer spends each exit cycle scanning unrelated entry routes; entry discovery resumes after the position closes.
- Faster polling and target/recovery logic do not guarantee that a market will reach a target within six minutes. If a position is underwater at the checkpoint, it can remain open while it waits for breakeven because automatic stop-loss remains OFF unless manually armed.

### $1,000 goal and current evidence
The report marks the portfolio at about **$48.50**. Reaching $1,000 profit from that value requires roughly **21.6× total value** (about $1,048.50), before price changes or additional deposits. The retained trade ledger is net negative and its USD coverage is partial. Faster cycling cannot manufacture an edge; compare complete USD marks and net-of-gas fills over a meaningful sample before taking more risk.

The supplied report has PCOCK, PNS and HEX disabled. PCOCK was the only target showing meaningful five-minute volume in that snapshot, so the saved asset filters can exclude the strongest active lane. The signer continues to respect those switches; enable the markets you intend it to trade in the cockpit.

## HUNTER X 2.4.0 · global asset controls and evidence-grade trade reporting

The cockpit now exposes one global ON/OFF switch for each trade target: PCOCK, PNS, DEX, LEND and HEX. All five default ON for a fresh install or a legacy settings migration. The selection is persisted by the local signer in the existing settings file and restored after restart. Turn four assets OFF to focus the autonomous ranking on one asset, or use any combination.

An OFF asset is excluded from automatic route construction and manual Force Buy. The dashboard continues monitoring it and retaining market history for comparison and the Pulse Matrix. Switching an asset OFF does not close an existing position and does not disable its Cash Out, adaptive exit or reconciliation path. The signer checks the setting again immediately before a new buy is broadcast. A toggle made after a transaction has already been broadcast cannot cancel that transaction.

Market observations now carry a local observation timestamp and source through the entry-market snapshot and signer candidate report. The copied report prints the historical entry observation time/age separately from the latest market-scan time/age, so different readings at entry and report time are not mistaken for simultaneous data. Pulse Matrix report diagnostics include sample count, relative change, observation age and FRESH/STALE/INSUFFICIENT status for each of the five assets.

Trade-report accounting now labels aggregate USD P/L as unavailable unless every trade in that quote-asset total has a fresh USD mark. Any partial USD sum is shown separately with its priced-trade coverage, avoiding the appearance that one marked trade represents a fully marked ledger. Detailed rows add settlement asset, proceeds, entry/exit routes, pool addresses, fees and recorded gas fields.

No entry/exit strategy threshold or execution tolerance was loosened in this update: the +3.00% ceiling, age taper, 0.04% slippage, 250,000 PLS reserve, current route comparison and single-position limit remain intact. AUTO remains OFF by default. Software regression tests do not prove live fills or profitable trading.


## HUNTER X 2.3.1 · NEXUS live Pulse Matrix

The cockpit adds a five-lane relative-price trace for PCOCK, PNS, DEX, LEND and HEX. It uses only the dashboard's existing locally sampled, pool-address-keyed price history. Each lane is normalized to its own first sample within the rolling 25-minute view (index 100), so assets with different nominal prices can be compared by relative movement. The readout shows coverage, sample counts and freshness; a lane with fewer than two valid local observations is not drawn, and the latest point is labelled stale when its age exceeds 45 seconds. The display identifies its source as the best currently indexed pool for each watched asset.

The chart makes no OHLCV reconstruction, does not infer missing samples, and does not create an entry/exit signal. It reuses existing DexScreener market refreshes and localStorage history; it adds no API/RPC request and makes no changes to the signer, route optimizer, PLS/WPLS quote selection, PCOCK bridge routing, position sizing, 0.04% slippage, take-profit taper, Cash Out or protected 250,000 PLS gas reserve. Reduced-motion users still receive an updated chart when new market data is rendered.

## Clipboard hotfix · report length guard and visible fallback

The dashboard report builder supports a 14,000-character output, and the Copy Report path now uses the same 14,000-character cap with a 64-character footer reserve. Previously, the copy handler still rejected reports above 7,200 characters before filling the fallback text area, which could open an empty panel and copy nothing. The fallback now displays a diagnostic if report construction itself fails. CI exercises a report longer than 7,200 characters while clipboard permission is denied, and verifies that the full report remains visible and selected for manual copying.

## HUNTER X 2.3.0 · faster, age-aware profit realization

The configured default take-profit ceiling is +3.00%. A position keeps its market-adjusted target for the first 10 minutes, then tapers linearly to 50% of that target by minute 15. From minute 15 to minute 30, the target tapers linearly toward a +0.50% net-of-gas floor. The target is applied to gas-adjusted economics and requires a fresh verified reverse quote; it does not weaken entry route/friction limits or turn an estimate into a fill. At 30 minutes, the existing policy applies: a position that is profitable after gas may exit at breakeven, while an underwater position enters +0.50% net recovery mode. There is no forced loss sale.

The dashboard shows the live target, timer phase and hold age. The copied ChatGPT report keeps the all-time completed-trade count and quote-denominated realized P/L totals, and includes the 12 newest detailed trade rows so a growing journal remains practical to paste into chat. The full local cockpit ledger still retains up to 50 detailed trades.

## HUNTER X 2.2.0 · Aurelion liquid-metal cockpit and verified portfolio ledger

Version 2.2.0 introduced a continuous obsidian-glass instrument-panel design with brushed champagne-metal edges, restrained gold reflections, animated market/portfolio telemetry, and a dedicated holdings / completed-trade ledger. The structure avoids repeated card grids and adapts to narrower screens.

The wallet section marks each non-zero holding in USD from the best available live PulseChain spot pool. PLS and WPLS use a WPLS market price proxy; target assets use a live PulseChain token/pool mark. Each mark records its source pool, venue, liquidity and timestamp. Prices older than three minutes are labelled stale; missing prices are not fabricated. Portfolio equity shows a partial/stale qualifier when not every non-zero balance can be marked.

The local trade journal now stores a wallet-scoped cumulative completed-round-trip count and realized quote/USD P/L aggregates, plus the latest 50 detailed trade records. The all-time count and aggregates are persisted independently of the rolling detail rows. Each completed sale records trade size, quote spent/received, gross/net quote P/L, execution-time USD mark (when fresh), entry regime/allocation, entry route/market evidence, exit route and transaction references. If a legacy journal has already rolled past its retained window, the UI/report labels the count as a lower bound and P/L detail as partial. Trades from before the journal existed are not inferred; a missing historical USD mark remains unavailable rather than being backfilled at today's price.

The copied ChatGPT report includes exact/partial completed round-trip count, all-time per-quote realized P/L aggregates, the 12 newest detailed trades, wallet holdings with USD values and source/age, total marked wallet equity, reserve vs. spendable inventory, and data-coverage flags. It is capped at 14,000 characters with a clear end marker.

No strategy or transaction safety settings were loosened: the 250,000 PLS reserve, 4-bps slippage, execution simulations, exact-approval rules, strict router/pool verification, one-position limit, and AUTO OFF startup default remain unchanged. This release has not been live-trade validated; CI only validates code and test behavior.

## HUNTER X 2.1.4 · trade audit, recovery clarity and Windows persistence

The 2.1.3 live report confirmed that Cash Out had completed on-chain, but exposed presentation and reliability gaps. Version 2.1.4 maps the backend position fields into dashboard state without dropping entry regime, percentage, gas basis, route and market evidence. The copied report includes the verified wallet token balance and shortfall. New entries persist an audit envelope containing trigger type, whether autopilot was armed, the regime, actual allocation, quote inventory before entry, venue/pool, liquidity, five-minute volume, transaction counts, momentum, pressure, score, and route legs. Legacy positions that lack these fields are explicitly reported as not recorded; the release does not invent missing historical facts.

The exit display distinguishes the adaptive market target from the threshold actually controlling an exit. After the 30-minute hold threshold, an underwater position enters recovery mode and the +0.50% net-of-gas recovery floor is shown as the operative rule; a position at or above entry economics is shown with its breakeven-after-gas rule. There is no forced loss liquidation. Confirmed manual Cash Out is reported as a realized result, not as a stale live quote.

Market-history files use unique temporary names, in-process writer locks, atomic replacement retries and a 30-second retry backoff after file-lock failures. This prevents same-process threads from colliding on a shared temporary file and reduces transient Windows/OneDrive sharing-lock failures; persistent external locks still produce a visible warning and a later retry. Local HTTP responses tolerate normal browser navigation/refresh disconnects without printing server tracebacks. PulseX pair-generation mismatches remain strictly rejected, but are reported as a candidate not belonging to that factory generation, with the factory-returned pair address for diagnosis.

Completed trades now retain entry audit metadata in a local `trade-history.json` journal (up to 50 records), restored after agent restart and included in the copied chat report. This journal contains only public market/trade metadata and transaction hashes, never private keys or keystore credentials.

AUTO remains explicitly OFF unless the user arms it. A disarmed instance may refresh markets and value a restored position, but it does not autonomously open trades. The successful 2.1.3 Cash Out in the user's supplied report is historical confirmation only; 2.1.4 does not submit any transaction during build or CI.

HUNTER X 1.12.0 extends the 1.11.0 local signer with a cross-DEX route challenger, pDAI/PCOCK hub discovery, native-PLS settlement through Umbra, and a net round-trip route tournament. It is not proof of a profitable strategy and is not yet production-approved.

## Funding and route graph

Native PLS is the primary wallet funding and gas asset. The signer protects the existing **250,000 PLS reserve**. For direct Liberty V3 paths, PLS above that reserve is treated as WPLS-equivalent inventory and the signer wraps only the exact shortfall required for the ticket. For Umbra routes, the signer can send native PLS directly using the zero-address native-token convention, without first wrapping the entry amount.

The configured trade targets remain **PCOCK, PNS, DEX, LEND and HEX**. For direct Liberty V3 execution, HUNTER X discovers eligible target pools quoted in WPLS, PCOCK or pDAI and also discovers WPLS/PCOCK and WPLS/pDAI bridge pools. Each direct Liberty leg must pass the existing canonical token, factory, fee-tier and Quoter verification. pDAI is treated as a route hub, not as a required wallet holding.

Umbra is added as a route challenger. Its routing engine can search supported PulseChain venues and intermediate assets, including PulseX, 9mm, LibertySwap and other supported sources. HUNTER X asks Umbra for a native-PLS-to-target quote for the strongest eligible market on each scan; the aggregator chooses its own full path and any supported split allocation. This is not a separate in-house adapter for each venue: direct execution remains Liberty V3, while non-Liberty venue coverage is supplied through Umbra. Unsupported or unverified routes stay unavailable.

**This version still trades only the five configured targets. It does not automatically import every new LibertyLaunch token address into the trading universe.** A new token must first be added to the configured/verified target set. The direct pool scanner recognizes WPLS, PCOCK and pDAI quote hubs for those targets.

## $0.05 route tournament

For a given target, HUNTER X compares up to three strongest direct Liberty candidates with the Umbra challenger at the same input size. The comparison uses estimated reverse round-trip output after configured slippage, swap gas, token approval gas, and any required WPLS wrapping gas. Umbra's returned expected output is used as quoted net output after its own protocol fee; HUNTER X compares that with the direct route and separately accounts for gas.

The route selector converts **$0.05 USD** into native PLS base units using the latest PLS/USD value. If Umbra's net round-trip advantage is below five cents, the simpler direct route wins. At or above five cents, the higher net-return Umbra route may win. If the PLS/USD conversion is unavailable, the direct verified route wins. The threshold is only a route-complexity tie-breaker; it is not a minimum-profit target and does not make an otherwise unprofitable trade eligible.

The existing market gates and risk settings are preserved. The 90% configured entry allocation remains subject to the 90% aggregate ceiling; low-volume mode now uses 30% tickets and a 3-second cycle interval; only one tracked position can be open. The liquidity, turnover, score, buy-flow, slippage, gas-conversion and flat-round-trip-friction controls are not loosened to create more trades.

## Umbra execution safety

The local agent verifies PulseChain chain ID 369 and non-empty bytecode at the configured UmbraRouterV7 address. A quote is eligible only when Umbra reports a full ExecuteSim result; per-leg-only, quote-only or unverifiable statuses are rejected.

For each swap the agent obtains a fresh quote, requests a fresh single-use build, and independently validates:

- The exact Umbra router address and calldata selector.
- The ABI-decoded execute() parameters: recipient, input token, output token, exact amount, and minimum output.
- Native PLS input/output flags, and exact transaction value for native PLS input.
- A non-empty route path and equality between the response minimum output and the minimum embedded in signed calldata.
- A local eth_call from the wallet immediately before the local signer broadcasts.

The private key remains in the local signer. It is not sent to Umbra, GitHub, the browser, or ChatGPT. Token approvals are spender-specific and limited to the selected router. The sender checks transaction value plus estimated gas against the protected PLS reserve.

**Important aggregator risk:** Umbra's published documentation describes a 0.25% protocol fee per swap, in addition to underlying pool fees. The returned quote is expected to include the fee; HUNTER X compares the returned net amount and separately accounts for gas. Umbra's published materials state that a professional external audit has not been completed. Its documentation also describes a possible concentrated-liquidity edge case where unspent input may remain in the router if a leg runs dry. The full simulation, minOut, fresh build and local call reduce risk but do not eliminate contract or execution risk. Keep AUTO OFF during paper verification and review the current Umbra contract/documentation before any live use.

## Entry, exits and legacy positions

New Umbra entries can be funded directly with native PLS. The principal recorded for a native entry is measured from the wallet's actual PLS balance delta after subtracting gas paid. PLS and WPLS are treated 1:1 for position accounting, while the actual settlement asset is recorded in the trade journal.

The saved route is retained with the position. On exit, HUNTER X compares current direct Liberty WPLS/PCOCK/pDAI paths with an Umbra token-to-native-PLS path, includes the selected router's approval and swap gas in the estimate, rechecks the chosen spender, obtains a fresh quote/build and locally simulates before signing. Manual cash-out uses the same route validation and leaves autopilot OFF.

Existing legacy positions with PCOCK quote accounting retain that accounting and their saved reverse-route behavior. They are not silently converted to WPLS or PLS accounting.

## Market research and learning status

The six-hour market-regime history and current market filters continue to operate. Market-board refreshes use a single background scan worker so HTTP status polling stays responsive; the dashboard reports scan activity, last duration and scan error. Direct on-chain pool verification is limited to Liberty V3; other DEX pools remain candidates for the Umbra route challenger. This release does **not** add an in-house WebSocket event indexer or a local Multicall implementation. Umbra uses its own route discovery/aggregation internally, which is separate from those local engine features.

The market learner still classifies the current regime from rolling observations; 1.12.0 does **not** train strategy weights from a completed realized-profit journal, and does not include a full historical replay/backtest engine. Realized net PLS feedback, WSS-driven pool updates, local Multicall batching, split-route comparison against in-house venue adapters, and automated LibertyLaunch token-list discovery remain future engineering work. A full sample buffer is not a probability of winning, and longer observation history is not evidence of a positive edge by itself.

## Configuration and local run

The 1.12.0 launcher downloads the pinned agent, helper, dashboard and requirements. Run START_HUNTER_X_LOCAL.bat on Windows. Use the hidden terminal prompt to unlock the dedicated local wallet. Never paste a private key or recovery phrase into chat, the browser, a website, or a repository.

The default profile retains the existing 4 bps (0.04%) slippage setting and 250,000 PLS reserve. Confirm the actual saved profile in the local dashboard before testing. Keep **AUTO OFF** until the 1.12.0 branch passes CI, the 1.12.0 launcher is pinned to the tested commit, and the local report shows fresh verified routes and successful quote/simulation checks.

A local paper observation should establish that the agent sees correct PulseChain router code, gets full Umbra ExecuteSim quotes, calculates net route differences in PLS units using a fresh USD price, preserves the gas reserve, and can simulate entry and reverse exit. Do not regard a quote or an API-level simulation as proof of an on-chain fill or a profitable round trip.

HUNTER X is software for market research and local execution. It does not guarantee returns.


## HUNTER X 2.0.0 interface and scan update

The 2.0 dashboard replaces the crowded first-screen layout with a compact obsidian/glass command deck. Its five live liquid-glass vials visualize the five configured target assets:

- Vial fill represents relative pool liquidity (depth).
- Liquid movement is driven by five-minute market volume.
- Bubble activity follows transaction flow; the nearby readout reports buy pressure.
- The visual uses native high-DPI Canvas 2D, CSS glass/backdrop effects and live DOM telemetry. Animation is capped at 30 frames per second, pauses when the tab is hidden, and respects the browser's reduced-motion preference.

Detailed pool rows, balances, wallet state and signer-profile inputs remain available in the collapsed **Advanced Intelligence** drawer. The main screen retains the current position/P&L display, selected asset, force-buy selector, take-profit +/- controls, slippage control, cash-out, and explicit Autopilot start/stop controls.

### Bounded feed concurrency

The local agent now fetches the WPLS bridge feed and five target feeds concurrently using up to six independent \`requests.Session\` instances. This removes the six-request serial wait while keeping feed count, timeouts, market eligibility, direct-pool verification, Umbra ExecuteSim checks, route selection, gas conversion and round-trip friction gates unchanged. Feed-fetch duration is exposed as telemetry. It is a measurable latency improvement, not a promise of a 5x speed-up; full scan latency still depends on RPC verification and route quotes.

### Strategy and activation boundary

The market scoring model remains version 3.0 and continues using its six-hour local regime history. The 2.0 release does **not** claim a fivefold profit increase or an independently validated new predictive model. Any adaptive-learning improvement must be judged against timestamped, out-of-sample outcomes, net of fees and gas, before changing weights or risk limits.

The existing protections remain in force: local dedicated EOA signer; encrypted local keystore; hidden terminal key/password prompts; dashboard bound to \`127.0.0.1\`; PulseChain chain ID 369; 250,000 PLS reserve; one tracked position; 90% aggregate exposure cap; low-volume sequential 18% tickets; configured 4-bps slippage; current regime-specific round-trip friction ceiling; exact approvals; fresh quote/minimum-output checks; and transaction-uncertainty lockout. AUTO remains OFF after launch and can only be armed explicitly after fresh preflight checks. Manual Force Buy and Cash Out remain explicit user actions.

**Privacy note:** the private key and keystore password remain local and are never sent to Umbra. When the Umbra route-build service is used, it receives the public wallet recipient address; that can associate a request with the public on-chain address. Direct Liberty routes do not require the Umbra build service.

The 2.0 visual and feed changes do not establish profitability or production readiness. The updated CI suite and at least one local AUTO-OFF observation run are required before the launcher is considered ready for live activation.


## HUNTER X 2.0.1 · Cash Out reliability and profit chasing

### Manual Cash Out handoff
Cash Out is no longer disabled merely because the autopilot owns its normal read/quote cycle. A request made during the `AUTOPILOT_CYCLE` is queued; the engine turns autopilot OFF, lets the current cycle release the signer, then takes the same exclusive lock used for transactions and executes a fresh reverse-route check. The queue is cancelled if the position has already closed, if the queue expires, or if transaction status becomes uncertain. It never interrupts an already-broadcast or uncertain transaction, a force-buy, a current cash-out, or another non-cycle signer operation. The dashboard reports queued/in-progress state and continues polling until it sees completion.

A queued response means **queued, not sold**. A confirmed sale is only reported after the signer confirms the receipt and verifies both the token balance decrease and quote proceeds. If post-transaction verification fails, the saved position is retained for manual reconciliation; do not submit a second sale blindly.

### More responsive exit logic
Entry selection and exit-market reading now use separate filters. An exit-market row can inform sell timing when it has a valid price and adequate depth, even if recent buy count, transaction count or turnover would disqualify it as a new entry. Missing/stale exit metrics no longer silently lower the user-configured profit ceiling; the agent keeps the configured ceiling until it has meaningful live exit data.

The configured target ceiling is **+3.00%**. In NORMAL mode, the market-adaptive base can step down to +2.50% for building flow or +1.50% for mixed flow; LOW_VOLUME mode selects +1.00% to +1.50%. HUNTER X 2.3.0 then applies the age-based 10/15/30-minute taper described at the top of this file. The separate trailing-profit rule remains: after a net-of-gas peak of at least +3.00%, a 1.00% pullback can activate a +1.50% net lock. These are heuristic exit controls, not guarantees of execution price or profit.

Legacy settings migration to +3.00% remains in place for older schema versions; higher user-set custom ceilings are preserved. The existing 0.04% slippage configuration is preserved, and the 250,000 PLS gas reserve remains untouched by trade sizing.

### Capital allocation and position count
The normal regime uses up to 90% of available PLS/WPLS quote inventory for a single entry, bounded by the 90% aggregate-deployment ceiling. LOW_VOLUME mode deliberately uses sequential 18% tickets. The remaining amount is not silently invested in multiple concurrent positions: **this engine still tracks one open position at a time**. It can rotate into another asset only after the current lot is fully closed and its wallet balance/cost accounting is reconciled. Multi-position / multi-token concurrent accounting is not supported in 2.0.1, so it must not be described as live or enabled.

### Interface changes
The full dashboard—not only the liquidity vials—now shares the obsidian/liquid-glass palette, glass panels, edge lighting, refined cards and controls. A low-cost, high-DPI ambient Canvas field sits behind the whole page, runs at a capped frame rate, pauses on hidden tabs, and respects reduced-motion settings. The ambient effect is decorative only; it does not control trading decisions.

The copied report includes the queued-Cash-Out state and the engine reports version 2.0.1. Tests cover the new queue lockout, entry-independent exit-market analysis, adaptive target selection, trailing-profit trigger and prior route-safety protections.

**Activation boundary:** this is still a draft branch. A green CI run only establishes that the automated code checks pass. The launcher must be pinned to the final tested commit, then the user should perform an AUTO-OFF observation run and verify the button/queue on their own machine before any explicit live arming. Do not merge or replace the working launcher based on CI alone.


## HUNTER X 2.1.0 — NEXUS and Cash Out repair

### Why Cash Out was unavailable
The observed local report reported `AGENT=2.0.0`, even though the copied report's heading said 2.0.1. The old dashboard also disabled Cash Out for `POSITION_EXIT_QUOTE`, the exact busy stage in the report. The old Umbra reverse route had been excluded because Umbra flagged transfer tax without measuring it. Its exact-token approval succeeded, but the logs contained no subsequent sale transaction. Approval is not a sell.

The 2.1.0 dashboard verifies `agentVersion === "2.1.0"` before enabling any trade controls. If a stale signer process is still running, a prominent version mismatch banner is shown and the order controls remain locked. The new backend checks whether port 8765 is already occupied before prompting for the keystore; it refuses to start a second signer on the same local dashboard port.

The local HTTP server is already a `ThreadingHTTPServer`. The actual lock path is at the engine level: Cash Out now queues behind `AUTOPILOT_CYCLE`, `POSITION_EXIT_QUOTE` and `ROUTE_SCAN`, while leaving pending transactions and other signing operations uninterrupted. Queue requests are idempotent and bind to the original position's `entry_tx`; if that position changes before the signer is free, the request is cancelled rather than selling a different lot.

### PulseX v1 and v2 transfer-tax-aware exits
The PCOCK/WPLS pool shown in the user's report (`0x03250E1f707E9Fb1CD41B8C2696c0e8eab5B42De`) is identified by the live pool listing as PulseX v1, not v2. The Cash Out challenger now tries both generations independently for WPLS-quoted target pools; a feed label such as `pulsex` is not trusted to decide the router generation.

PulseX v1 and v2 each have their own Router02 and Factory addresses. Each router's bytecode and `factory()` result is checked on-chain; each candidate pool must be the pair returned by that generation's factory, and the pair's `factory()`, `token0` and `token1` must match. Exact token allowance is checked against the selected generation's router. Then the agent uses that router's fee-on-transfer-supporting swap method in read-only `eth_call` simulations to find a conservative receiver minOut, and simulates the final calldata again immediately before local signing. The selected router is re-verified when the sell is executed. If any check or simulation fails, no swap is broadcast and the Cash Out panel reports the stage and exact failure.

PulseX v1 is a legacy generation documented as superseded due to a liquidity-provider fee-calculation issue. It is considered only as a possible exit route after the same strict router/pair identity and execution simulation checks. This does not make v1 the preferred venue for new entries and does not make any v1 pool safe by assumption.

The Cash Out status and stage are now separate fields: `QUEUED`, `RUNNING`, `CONFIRMED`, `FAILED`, `BLOCKED` or `CANCELLED`, with stages for route discovery, pre-approval quote, exact approval, transfer-tax simulation, local swap simulation, broadcast/receipt and wallet-delta verification. A sale is only recorded as complete when a receipt is confirmed and the full tracked token amount is sold with the output balance change verified. If post-transaction verification fails, the original position record is retained for reconciliation.

### Responsive exit valuation
Position valuation is now performed by a dedicated worker rather than executing the reverse route directly inside the status request. The worker marks `POSITION_EXIT_QUOTE`, snapshots the tracked position, performs RPC/quote work without holding the main state lock, and rechecks the position identity before publishing its result. This leaves the Cash Out API able to receive a request during that read-only valuation.

### HUNTER X 2.1.1 dual-generation exit regression coverage
The test suite now includes an independent v1 spender/allowance simulation test as well as the prior v2 output simulation. The copied report carries separate `PULSEX_V1` and `PULSEX_V2` verification flags. Exit-market snapshots and Cash Out both use the actual selected generation, not a shared spender address.

### NEXUS visual cockpit
The former small ambient field is no longer the primary visual experience. The dashboard now contains a large, high-DPI Canvas NEXUS view: rotating orbital tracks, five independently colored market nodes, animated route particles, score rings, instrument ticks, a reactor core showing the current leader/position and live net estimate, and pointer-reactive parallax. Clicking a node stages that asset for manual entry only; it never submits an order. The rest of the cockpit has a consistent deep-glass/obsidian palette, luminous edges, redesigned stat cards, controls, market tiles and cash-out stage panel. Animations pause when the tab is hidden and respect reduced-motion settings.

### Verification status and boundaries
- GitHub Actions push run **#404** and pull-request run **#405** both passed on the PulseX v1/v2 and NEXUS source revisions. The Windows launcher pins all four runtime files to `cdcdc43a158453075a60478b80c050badb1d00a5`; the exact files at that commit report agent/dashboard version 2.1.1.
- Automated tests include queued Cash Out across `AUTOPILOT_CYCLE`, `POSITION_EXIT_QUOTE` and `ROUTE_SCAN`; original-position identity cancellation; status/stage separation; asynchronous valuation; independent PulseX v1/v2 router and allowance selection; fee-on-transfer output simulation; route safety; market-feed concurrency; dashboard JavaScript syntax; and copied-report fallback.
- CI does not test the live PCOCK position against PulseChain's actual selected pool or wallet state. This release has **not** made a live sale. The local user must verify the displayed 2.1.0 version, existing PCOCK position and actual PulseX route verification before pressing Cash Out. If the actual pool is PulseX v1, not v2, or a non-WPLS pair, the new path will not force it; the engine must prove a verified supported route.
- Keep the protected 250,000 PLS gas reserve, 0.04% configured slippage, local encrypted keystore, local-only signing and 90% normal-mode deployment cap. LOW_VOLUME entries remain sequential 18% tickets. One open position remains the supported accounting model.
- PR #7 remains a draft stacked on the 1.12 branch. No merge, production activation or live trade is implied by passing CI.


## HUNTER X 2.1.3 — native-PLS Umbra Cash Out correction

### Root cause and correction
The 2.1.1 Umbra build validator compared the final execution-hop output address directly with the transaction-level output address. Umbra encodes native PLS as the zero address at the transaction boundary, while its router normalizes native PLS to WPLS for the actual hop graph. A valid native-PLS exit therefore failed local validation before transaction submission. Version 2.1.3 normalizes native PLS to WPLS for both route boundaries, validates every hop's token continuity, and still rejects a route whose final execution asset is incorrect.

### Cash Out stage accuracy
The signer previously labelled the operation BROADCAST_AND_RECEIPT before Umbra refreshed its quote, built calldata and ran the local eth_call. That made local build/simulation errors look like broadcast failures. The label now changes to BROADCAST_AND_RECEIPT only immediately before send_raw_transaction; earlier failures remain identified as LOCAL_SWAP_SIMULATION. Transaction uncertainty, receipt confirmation and wallet-delta checks remain mandatory.

### Regression coverage and activation boundary
Added tests for native-PLS output through a WPLS final hop, rejection of a wrong native output, and discontinuous multi-hop paths. Existing router identity, exact allowance, minOut, native-value and transaction safeguards remain in place. Automated tests do not guarantee a live pool route, tax behavior, a successful wallet sale or profitable execution. Keep AUTO off until the updated local agent and dashboard both report 2.1.3 and a live read-only route check passes. No live transaction was sent by this code change.


## HUNTER X 2.1.3 — position snapshot race and allocation semantics

### Position snapshot safety
The dashboard's balance check now snapshots the open-position identity while holding the engine lock, performs the RPC balance read without holding that lock, and verifies the same entry/amount/cost is still open before applying the result. A concurrent Cash Out that closes the position causes the stale balance result to be discarded instead of indexing a cleared position or raising a false valuation error. A genuine balance-read failure for the same still-open position continues to lock exit valuation and selling.

### Allocation semantics
Normal mode uses up to 90% of spendable WPLS-equivalent quote inventory. Native PLS above the protected 250,000 PLS reserve is included in that inventory; any WPLS already held is added. The 90% allocation is not 90% of gross wallet PLS.

Low-volume mode sizes each new entry at 18% of the spendable quote inventory available at that time. The displayed ticket number is a rotating round-trip counter (1/5 through 5/5 and then back to 1/5), not a hard maximum of five trades. The engine still permits only one tracked open position at a time. A low-volume trade is not guaranteed to close quickly: the 30-minute hold threshold switches underwater positions into recovery rather than forcing a loss-making sale.
