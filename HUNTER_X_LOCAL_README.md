# HUNTER X local signer — version 1.6.0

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

## Runtime resilience and position monitoring

- The agent tries the PublicNode PulseChain RPC first and the PulseChain RPC endpoint as a verified fallback (both must report chain ID 369 and the configured Liberty factory/router/Quoter deployments).
- A recoverable RPC transport failure during reads triggers endpoint failover and a safe retry of the next cycle. If both RPC endpoints fail, the agent pauses.
- The agent does **not** blindly retry when a transaction submission or receipt status is uncertain. It stops and displays the transaction hash for manual reconciliation before re-arming.
- While a position is open, the local signer generates a fresh Liberty V3 Quoter valuation whenever the dashboard polls status (normally about every 7 seconds). It applies the configured live slippage buffer and reports estimated PCOCK proceeds, estimated PCOCK profit/loss, percentage versus actual entry cost and quote timestamp. These are estimates, not guaranteed fills or profit.
- The dashboard also displays the agent build version, active RPC endpoint and most recent completed trading-cycle time.
- All signed transactions use a 10% gas-price premium over the RPC-reported `eth_gasPrice`; the gas limit remains based on the existing 30% estimate margin. The reserve calculation uses the premium-adjusted gas price. This can improve inclusion priority, but does not guarantee a faster block or confirmation.
- The top-centre driver cockpit uses animated electronic-gauge styling, a live P/L instrument, market-strength dial, execution-tolerance readout, selectable PNS/DEX tiles, live position metrics, take-profit controls, slippage controls, Force Buy and Cash Out. Its quoted P/L, percentage return, slippage-adjusted exit value, actual cost, tracked quantity and quote timestamp come from the local signer, not a browser-only price approximation. PLS gas is not included.
- An older running process does not update itself. Stop the old agent and restart it with the latest launcher to load the new agent and dashboard.

On later starts, double-click the same BAT and enter the keystore password. The terminal must remain open while the agent is running. Press Ctrl+C in that terminal to stop it.

## Funding

PLS is gas only. The agent keeps a protected 250,000 PLS reserve and pauses if a transaction could cross it.

PCOCK is the trading asset. You must also transfer PCOCK from your existing wallet into the new dedicated trading wallet. PLS alone cannot fund PCOCK-denominated buys without using PLS as trade capital.

Do not share:
- the private key or recovery phrase
- the local encrypted keystore file
- the keystore password

Only the new wallet's public address is safe to share.

## Strategy

- one tracked position at a time
- PNS/PCOCK and DEX/PCOCK only
- relative five-minute quote volume has the largest ranking weight; upward one- and five-minute price movement and buy pressure add to the rank
- minimum pool liquidity remains $1,500; minimum five-minute turnover remains 0.05% of liquidity
- entry score floor reduced from 45 to 40 to admit somewhat more candidates, while exact pair, canonical factory, fee-tier and active-liquidity verification remain mandatory
- 90% of the available PCOCK balance per entry
- default full-position automatic exit at +5.00% over actual PCOCK cost, using the fresh Liberty V3 sell quote after the configured slippage allowance
- no stop-loss
- the take-profit target is adjustable from the live console using embedded minus/plus controls in +0.50% increments, with a supported range of +0.50% to +15.00%; the default remains +3.00%
- each target change is validated by the Python signer and persisted locally in `%LOCALAPPDATA%\\HunterX\\settings.json`; the live exit threshold uses the same stored value after restart
- the market-flow cue summarizes current 5m relative volume, 1m/5m movement and buy pressure. It advises when flow looks strong, mixed or weak, but it never changes the take-profit target automatically
- live maximum slippage is adjustable from 0.04% to 5.00% in 0.01% increments using the cockpit slider or plus/minus controls. It is persisted by the signer in `%LOCALAPPDATA%\\HunterX\\settings.json` and applies to the next entry, automatic exit and manual cash out; an in-flight quote or transaction is never modified
- increasing slippage permits a greater price deviation and can materially worsen execution. The agent never silently widens the setting; a cap that is too tight can cause a swap to revert
- PLS gas is not included in the estimated PCOCK return or take-profit threshold
- the standard take-profit remains active for the first hour after entry
- at or after 3,600 seconds, if the slippage-adjusted sell quote is at least the actual PCOCK cost, the signer attempts to exit with a break-even minimum output (the actual fill may be higher)
- if the position is underwater at the first one-hour check, the signer latches a recovery mode and waits until the slippage-adjusted sell quote reaches at least +0.50% over actual PCOCK cost. The recovery mode stays latched after price turns positive; it does not exit at a smaller bounce. This exception can extend holding time beyond one hour
- hold-time decisions are based on the saved position `opened_at` timestamp. If that timestamp is missing or invalid, the one-hour rule is not applied and the ordinary take-profit remains in force
- the embedded **Cash out position** control sells the entire tracked open PNS or DEX position at a fresh Liberty V3 quote, without waiting for the current take-profit or timed-exit trigger; it uses the currently configured slippage cap and leaves the autopilot OFF
- **Force Buy** lets you select PNS or DEX and immediately submit one entry using 90% of available PCOCK. It bypasses relative leader/score ranking only; the selected pool must still pass canonical Liberty V3 factory, token composition, fee-tier, active-liquidity, $1,500 pool-liquidity, 0.05% five-minute turnover and transaction-activity checks. It also requires a fresh quote, sufficient gas and a resolved transaction state. After a confirmed fill, the normal automatic exit and rinse/repeat rotation cycle is armed
- Force Buy is disabled while a tracked position is open or a transaction outcome is uncertain. The automatic flow remains single-position only
- LEND (`0xF49f8d574663B04b9510876E82c15eB10e8eE078`) is displayed as a watch-only asset. The currently indexed primary Liberty Swap pair is LEND/WPLS, not LEND/PCOCK, so it is not eligible for this PCOCK-quoted signer. It is excluded from leader ranking, automatic entry and Force Buy until a canonical, independently verified PCOCK execution route and transfer/sell behaviour are confirmed
- the supplied “POCK” address (`0xc10A4Ed9b4042222d69ff0B374eddd47ed90fC1F`) is the existing PCOCK quote-asset address, not a separate token. No duplicate asset is created
- a wallet balance below the saved tracked quantity now locks valuation, Cash Out and re-arming; reconcile the missing tokens before an exit or another entry
- manual cash out can realize a loss; it does not sell unrelated or untracked PNS/DEX token balances

The default 0.04% slippage ceiling is unusually tight: if the route price moves by more than the configured amount between quote and execution, the transaction can revert. The UI permits a user-selected ceiling up to 5.00%; larger tolerances increase execution risk. The agent never silently widens this setting.

The bot pauses on a failed quote, pool verification, balance check, gas-reserve check or reverted transaction. It only operates while this computer and the local agent remain running.

## Security boundary

The new wallet is a dedicated EOA. Its encrypted key is decrypted into process memory while the agent runs. The local code constructs only exact approvals and PNS/DEX-to-PCOCK / PCOCK-to-PNS/DEX swaps through the configured Liberty V3 router. This is a local software restriction, not a formally audited on-chain session-key module. Anyone who compromises this PC or changes the local signer code could still endanger the dedicated wallet. Keep only funds intended for this trading experiment in it, and verify the downloaded source before funding it.

Never type a private key into HUNTER X itself, a GitHub page, this chat, or any online form. The key prompt is only in the local terminal window.
