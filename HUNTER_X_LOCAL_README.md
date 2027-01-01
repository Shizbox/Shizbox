# HUNTER X local signer — version 1.9.2 (autonomous market intelligence; signer 1.9.2)

This local Windows agent signs transactions for a dedicated trading wallet. The web dashboard runs from 127.0.0.1 and does not have access to the wallet key.

## One-time setup

1. Create a NEW dedicated wallet. Do not use your main wallet.
2. Install Python 3.14 (64-bit) for Windows: https://www.python.org/downloads/windows/
   - Use the standard Windows x64 installation or Python install manager.
   - The launcher explicitly uses Python 3.14. Python 3.15 currently triggers a Windows source-build failure for the `ckzg` dependency.
   - You do not need to run the HUNTER X launcher as Administrator.
3. Download the file named START_HUNTER_X_LOCAL.bat from this repository.
4. Double-click it normally.
5. On first run, type the new wallet's private key into the hidden terminal prompt. This is entered locally on your PC; it is never sent to this chat or uploaded to GitHub.
6. Create a strong keystore password of at least 12 characters. The tool encrypts the key under your Windows local app-data folder.
7. The local dashboard opens at http://127.0.0.1:8765/.

## Version 1.9.2 report scope

- Version 1.9.2 is a report/diagnostics improvement over the 1.9.1 RPC-resilience candidate. It does not add new trade venues, WSS execution, Multicall3, cross-DEX graph execution, state overrides, flash loans, or private bundle submission.
- A read-only RPC diagnostic races the four public candidates (PublicNode, LibertySwap, official PulseChain and PulseChainStats) in parallel every 60 seconds. It records per-provider last latency, rolling p50/p95, chain ID, head number/hash, lag, success/error/429/timeout counts and same-height hash conflicts. It does not select or change the signer execution endpoint.
- Version 1.9.2 now exports counted no-trade reasons by target (zero 5m volume/transactions, insufficient turnover/liquidity, pool factory/token/canonical failures, missing bridge and quote failures). DEX IDs are included with market pools, and identical repeated route-rejection warnings are rate-limited to one per five minutes per pool/reason while counts continue accumulating.
- The balance snapshot includes WPLS so the report no longer needs to show WPLS as n/a merely because it was omitted from the old balance list. Optional keyed endpoints may be added through local environment variables `HUNTERX_DWELLIR_RPC_URL` and `HUNTERX_SWIFTNODES_RPC_URL`; only provider aliases/hostnames are reported. Never place API keys in GitHub or ChatGPT.
- WSS delivery/reconnect latency and no-trade rejection counts remain NOT_CAPTURED; Multicall3, multi-DEX graph execution, state overrides, flash loans and private bundle submission remain unimplemented. Do not infer zero rejects or profitability from missing telemetry.

## Runtime resilience and position monitoring

- The agent tries PublicNode first, `rpc.libertyswap.finance` second, and `rpc.pulsechain.com` third. Every candidate must independently pass chain ID 369 plus configured Liberty factory/router/Quoter deployment checks before it can be used; an endpoint that fails verification is skipped.
- A recoverable RPC transport failure during reads triggers endpoint failover and a safe retry of the next cycle. If all configured RPC endpoints fail verification or become unavailable, the agent pauses.
- The agent does **not** blindly retry when a transaction submission or receipt status is uncertain. It stops and displays the transaction hash for manual reconciliation before re-arming.
- While a position is open, the local signer generates a fresh Liberty V3 Quoter valuation whenever the dashboard polls status (normally about every 7 seconds). It applies the configured live slippage buffer and reports estimated PCOCK proceeds, estimated PCOCK profit/loss, percentage versus actual entry cost and quote timestamp. These are estimates, not guaranteed fills or profit.
- The dashboard also displays the agent build version, active RPC endpoint and most recent completed trading-cycle time.
- **Copy chat report** exports a compact plain-text report (hard limit 7,200 characters) with the agent state, public wallet balances, saved profile, target settings, signer-quoted routes, market metrics, open position, last trade, errors and recent events. It is formatted for direct pasting into the ChatGPT message box. The limit is hard-capped at 7,200 characters, includes its exact REPORT_CHARS count, preserves the report end marker, and trims lower-priority sections before risking core position/execution facts. If clipboard permission is denied, only the compact report is selected in the fallback field; it never selects the page.
- Version 1.8.3 fixed the chat-report text cleaner; version 1.9.2 retains those guards and expands the report with route fee/path IDs, score components, momentum, pressure, quote outputs, freshness, and explicit research-module status.
- **Save signer profile** now sends the visible allocation, deployment cap, minimum liquidity, five-minute turnover, score floor and slippage settings to the local Python agent. The agent validates and persists these values in `%LOCALAPPDATA%\\HunterX\\settings.json`; profile edits are blocked while autopilot is armed or the signer is busy. Browser-only profile changes are no longer presented as live signer settings.
- A legacy settings file without a schema marker that contains the previously observed 9 bps (0.09%) slippage value is migrated once to the explicitly requested 4 bps (0.04%). New settings writes include a schema marker, so later user-selected slippage values are preserved.
- The report also exports the saved market-history pool/sample counts, exact tracked entry route tokens/fee tiers/pool addresses, entry transaction hash and starting target balance baseline. The market discovery sample inspects up to 12 eligible target pools per asset and 8 WPLS/PCOCK bridge pools. This increases the chance of finding a valid Liberty pool below the indexer’s highest-volume pools; it does not relax liquidity, activity, canonical-factory, fee-tier, active-liquidity or full-route Quoter checks.
- Autopilot is autonomous after the user explicitly arms it: it selects from the top live-ranked, signer-quoted candidate and ignores the optional manual asset selector. No token is preselected in the manual controls; Force Buy remains disabled until the user deliberately selects an asset. A previous wallet balance in PNS, DEX, LEND or HEX no longer blocks a new entry: only the positive balance delta acquired by that entry becomes the tracked lot, and only that tracked quantity is sold at exit. Existing inventory is left outside the new lot.
- The signer retains up to 30 minutes of per-pool market-price observations in `%LOCALAPPDATA%\\HunterX\\market-history.json`. The adaptive score (0–100) combines relative 5-minute volume (30%), turnover intensity (24%), one-/five-/15-minute momentum plus acceleration (22%), buy pressure (14%), transaction confidence (6%) and liquidity depth (4%). The previous requirement that an asset be the volume leader or already rising was removed; every fully verified, activity-qualified target route can compete on its overall score. The score floor remains user-configurable.
- The dashboard adds a live intelligence board with animated radar, top-ranked opportunity, 5-minute volume, multi-horizon momentum, buy pressure, liquidity and per-route scores. Motion automatically stops when the operating system requests reduced motion.
- The signer status distinguishes a connected wallet from an executable route and labels background route scans separately from position-exit checks and transaction activity. Force Buy and Arm remain locked while a scan or transaction is in progress. Arm remains disabled until a fresh signer-quoted eligible route is available; the local signer independently repeats preflight checks before arming.
- All signed transactions use a 10% gas-price premium over the RPC-reported `eth_gasPrice`; the gas limit remains based on the existing 30% estimate margin. The reserve calculation uses the premium-adjusted gas price. This can improve inclusion priority, but does not guarantee a faster block or confirmation.
- The top-centre driver cockpit uses animated electronic-gauge styling, a live P/L instrument, market-strength dial, execution-tolerance readout, selectable PNS/DEX/LEND/HEX target tiles plus live direct-PCOCK and WPLS-bridge route candidates, separate market references, and adaptive exit telemetry, live position metrics, take-profit controls, slippage controls, Force Buy and Cash Out. Its quoted P/L, percentage return, slippage-adjusted exit value, actual cost, tracked quantity and quote timestamp come from the local signer, not a browser-only price approximation. PLS gas is not included.
- An older running process does not update itself. Stop the old agent and restart it with the latest launcher to load the new agent and dashboard.

On later starts, double-click the same BAT and enter the keystore password. The terminal must remain open while the agent is running. Press Ctrl+C in that terminal to stop it.

## Funding

PLS is gas only. The agent keeps a protected 250,000 PLS reserve and pauses if a transaction could cross it.

PCOCK is the trading inventory and the required entry/exit denomination. You must transfer PCOCK from your existing wallet into the dedicated trading wallet. WPLS is used only as an intermediate Liberty V3 route leg (PCOCK→WPLS→target); the signer does not spend WPLS as starting trading capital. PLS remains reserved for gas.

Do not share:
- the private key or recovery phrase
- the local encrypted keystore file
- the keystore password

Only the new wallet's public address is safe to share.

## Strategy

- one tracked position at a time
- PNS, DEX, LEND and HEX are the four target assets. The signer compares direct PCOCK pools with two-leg PCOCK→WPLS→target routes. A two-leg route requires both the target/WPLS pool and WPLS/PCOCK bridge to pass canonical Liberty V3 factory, fee-tier and active-liquidity checks. PCOCK remains the input and returned-proceeds asset; WPLS is only an intermediate hop and is not spent as starting capital. PCOCK is not a fifth self-quoted target
- the route board exposes the best complete Quoter output for each target across direct PCOCK and PCOCK→WPLS→target paths. Each complete, verified candidate is compared with a transparent multi-factor score: relative 5-minute volume 30%, turnover intensity 24%, 1m/5m/15m momentum and acceleration 22%, buy pressure 14%, transaction confidence 6% and pool depth 4%. An asset does not need to lead raw volume or already be rising to compete. The highest eligible score leads; the score is a heuristic, not a predictive or trained model. Every pool leg is reverified, and the complete route is requoted immediately before signing
- default minimum pool liquidity is $1,500; default minimum five-minute turnover is 0.05% of liquidity. Both are adjustable through **Save signer profile** within the validated ranges; changing them does not bypass pool/factory/Quoter validation
- default entry score floor is 40 (adjustable from 40 to 95); score alone never makes a route executable, and exact pair, canonical factory, fee-tier, active-liquidity and full-route Quoter verification remain mandatory
- default entry allocation is 90% of available PCOCK (user-adjustable from 1% to 90%, bounded by the saved maximum-deployment cap)
- the configured default take-profit ceiling remains +5.00% over actual PCOCK cost. The live exit threshold adapts to market flow: strong volume/momentum keeps the configured ceiling, building flow can reduce it to +3.00%, and weak/mixed flow can reduce it to +2.00%. These are rule-based estimates, not forecasts or guaranteed gains. The signer uses a fresh, complete Quoter quote and selects the best currently verified reverse route back into PCOCK
- no stop-loss
- the take-profit target is adjustable from the live console using embedded minus/plus controls in +0.50% increments, with a supported range of +0.50% to +15.00%; the default remains +5.00%
- each target change is validated by the Python signer and persisted locally in `%LOCALAPPDATA%\\HunterX\\settings.json`; the live exit threshold uses the same stored value after restart
- the adaptive exit model uses current five-minute turnover, one-/five-minute movement and buy pressure. It refreshes during an open position (with a short cache) and may lower the active exit target from the configured +5.00% ceiling to +3.00% or +2.00% when observed flow is weaker. It never raises the active target above the user's configured ceiling
- live maximum slippage is adjustable from 0.04% to 5.00% in 0.01% increments using the cockpit slider or plus/minus controls. The Save signer profile form also persists this value to the same local settings file. It is persisted by the signer in `%LOCALAPPDATA%\\HunterX\\settings.json` and applies to the next entry, automatic exit and manual cash out; an in-flight quote or transaction is never modified
- increasing slippage permits a greater price deviation and can materially worsen execution. The agent never silently widens the setting; a cap that is too tight can cause a swap to revert
- PLS gas is not included in the estimated PCOCK return or take-profit threshold
- the normal maximum holding time is 30 minutes, based on the saved position `opened_at` timestamp
- at or after 1,800 seconds, if the slippage-adjusted sell quote is at least actual PCOCK cost, the signer attempts to exit with a breakeven minimum output (actual fill may be higher)
- if the position is underwater at the first 30-minute check, the signer latches recovery mode and waits until the slippage-adjusted sell quote reaches at least +0.50% over actual PCOCK cost. Recovery stays latched after price turns positive; it will not sell at a smaller bounce. This exception can extend holding time beyond 30 minutes
- if the saved `opened_at` timestamp is missing or invalid, the timed rule is not applied; the configured/adaptive take-profit logic remains in force
- the embedded **Cash out position** control sells the entire tracked open PNS, DEX, LEND or HEX position at the best currently verified direct target→PCOCK or target→WPLS→PCOCK route, freshly quoted before signing. It bypasses the adaptive target and timed-exit triggers, uses the configured slippage cap, and leaves autopilot OFF
- There is no preselected manual target. With autopilot armed, the signer independently selects the strongest current eligible route across PNS, DEX, LEND and HEX. The manual asset tiles are optional: the user must deliberately select a tile before Force Buy is enabled. Force Buy submits one manual entry using the configured allocation and bypasses relative leader ranking only; autopilot does not inherit that manual selection. It does not bypass route selection. The signer independently compares complete fresh Quoter outputs for direct PCOCK and PCOCK→WPLS→target paths, verifies every pool leg, and enforces the $1,500 liquidity, 0.05% turnover, transaction-activity, gas-reserve, slippage and transaction-state checks. After a confirmed fill, normal adaptive exit and rotation management is armed
- Force Buy is disabled while a tracked position is open or a transaction outcome is uncertain. The automatic flow remains single-position only
- LEND (`0xF49f8d574663B04b9510876E82c15eB10e8eE078`) is in the four-target registry. A verified LEND/WPLS pool can be paired with a verified WPLS/PCOCK bridge to execute LEND using PCOCK; it remains non-executable unless both route legs independently pass the normal liquidity, volume, factory, fee-tier, active-liquidity and Quoter checks.
- HEX (`0x2b591e99afe9f32eaa6214f7b7629768c40eeb39`) is in the same route scanner and can be entered through either a qualifying HEX/PCOCK pool or HEX/WPLS plus a verified WPLS/PCOCK bridge.
- The supplied POCK/PCOCK address (`0xc10A4Ed9b4042222d69ff0B374eddd47ed90fC1F`) is exactly the existing PCOCK quote-asset contract. It is not a separate token and cannot be swapped against itself. External PCOCK/WPLS and WPLS/PCOCK pools are used as the intermediate bridge for target swaps; WPLS is never the initial capital asset. PCOCK remains the denomination for entry costs and returned sale proceeds; PLS remains gas-only.
- the supplied “POCK” address (`0xc10A4Ed9b4042222d69ff0B374eddd47ed90fC1F`) is the existing PCOCK quote-asset address, not a separate token. No duplicate asset is created
- a wallet balance below the saved tracked quantity locks valuation, Cash Out, Force Buy and re-arming. When the user confirms an intentional partial disposal, **Reconcile confirmed partial sale** reads the remaining on-chain balance and reduces the tracked quantity to match it, allocating the saved PCOCK entry cost pro rata. It sends no blockchain transaction. The earlier sale proceeds and realized P/L remain unknown unless separately recorded. This calculation assumes there were no additional units of the target token purchased or transferred into the wallet after the original entry; such inflows would make pro-rata allocation inaccurate. Stop autopilot first; the control is disabled while the signer is armed.
- manual cash out can realize a loss; it does not sell unrelated or untracked PNS/DEX token balances

The default 0.04% slippage ceiling is unusually tight: if the route price moves by more than the configured amount between quote and execution, the transaction can revert. The UI permits a user-selected ceiling up to 5.00%; larger tolerances increase execution risk. The agent never silently widens this setting.

The bot pauses on a failed quote, pool verification, balance check, gas-reserve check or reverted transaction. It only operates while this computer and the local agent remain running.

## Security boundary

The new wallet is a dedicated EOA. Its encrypted key is decrypted into process memory while the agent runs. The local code constructs only exact approvals and exact-input direct PCOCK→target or multi-hop PCOCK→WPLS→target entries, plus freshly quoted best reverse target→PCOCK or target→WPLS→PCOCK exits, through the configured Liberty V3 router. Every leg is independently checked against the configured factory and canonical pool address. This is a local software restriction, not a formally audited on-chain session-key module. Anyone who compromises this PC or changes the local signer code could still endanger the dedicated wallet. Keep only funds intended for this trading experiment in it, and verify the downloaded source before funding it.

Never type a private key into HUNTER X itself, a GitHub page, this chat, or any online form. The key prompt is only in the local terminal window.
