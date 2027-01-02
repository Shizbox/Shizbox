@echo off
setlocal
cd /d "%~dp0"
set "AGENT=https://raw.githubusercontent.com/Shizbox/Shizbox/7054ecb942df576ca6e047595952d55701391dde/hunterx_local_agent.py"
set "DASH=https://raw.githubusercontent.com/Shizbox/Shizbox/7054ecb942df576ca6e047595952d55701391dde/HUNTER_X_LOCAL.html"
set "MULTIDEX=https://raw.githubusercontent.com/Shizbox/Shizbox/7054ecb942df576ca6e047595952d55701391dde/hunterx_multidex.py"
set "REQS=https://raw.githubusercontent.com/Shizbox/Shizbox/7054ecb942df576ca6e047595952d55701391dde/requirements_hunterx.txt"
echo.
echo ==========================================
echo       HUNTER X 2.12.0 - ALIEN FLIGHT DECK · FIXED ONE-SCREEN COCKPIT
echo ==========================================
echo.
echo This installs the HUNTER X 2.12.0 local trading process.
echo ALIEN FLIGHT DECK: one fixed full-screen black-metal 3D cockpit with a native WebGL animated reactor, orbital mechanisms and five glass liquid vials driven by real pool depth, five-minute flow and buy pressure. Wallet, route intelligence, momentum, portfolio P/L and labelled execution controls stay in one viewport with no scrolling or floating cards. FORCE START NORMAL MODE · 90% is an explicit user action: it can upgrade an already-running adaptive loop, uses one tracked position and the normal 5-second cycle, and does not require a visible market candidate to arm. Each buy still needs a fully verified route and after-cost edge.
echo Trade targets: PCOCK, PNS, DEX, LEND and HEX use common PLS/WPLS accounting; PCOCK and pDAI are route hubs.
echo Direct Liberty V3 WPLS/PCOCK/pDAI paths remain independently verified. Umbra challenges native-PLS routes across PulseX, 9mm and other supported DEX liquidity.
echo PulseX v1 and v2 exits are challenged separately with generation-specific Router02/Factory/pair checks, exact allowance and read-only fee-on-transfer output simulation before signing. V1 is legacy; it is only used if the on-chain route and simulation pass.
echo Native PLS above the 250,000 PLS reserve can fund exact native Umbra swaps; direct Liberty routes wrap only the WPLS shortfall. Reserve protection stays active.
echo RPC failover: PublicNode, LibertySwap RPC, PulseChain official RPC.
echo Umbra execution requires full ExecuteSim, exact router/value/minOut validation, and a local eth_call before the signer broadcasts. Non-simulated routes are rejected. Umbra is not externally audited.
echo Route competition compares net round-trip output after fees, gas, approvals and slippage; a more complex route must improve by at least $0.05 USD. FORCE START overrides regime ticket sizing for the whole armed session: 90% of currently available quote inventory per eligible entry, one tracked position at a time, then automatic rotation to the next qualified trade after exit. It remains armed until Stop or a safety halt; it is not a one-time probe. The 90% deployment ceiling and reserve checks remain active. The engine can arm before a candidate is available and keeps scanning. AUTO remains OFF until the user explicitly chooses FORCE START. The 1-hour dip-absorption signal requires at least a 4% hourly decline, 5-minute stabilization (no worse than -0.20%), at least 55% buy pressure, 2 buys and 3 transactions; full liquidity, turnover, route, net-cost, slippage and reserve checks still apply. Auto regime adapts to six-hour market history. LOW_VOLUME uses 30% of remaining spendable inventory per ticket, a 3-second poll and up to 3 tracked assets. NORMAL uses a 5-second poll, 5-second minimum market scan, 3-second position valuation refresh and one tracked position. LOW_VOLUME exits use 2m/3m/6m timing; NORMAL exits retain 10m/15m/30m timing. All lots keep independent net-of-gas exit thresholds. The 90% aggregate exposure cap, 250,000 PLS reserve, 4-bps slippage and route-safety checks remain. No forced loss sale.
echo Each asset has a persistent global ON/OFF switch; OFF blocks automatic and manual new buys but keeps monitoring and position exits active. Schema-8 first migration enables all five assets (PCOCK, PNS, DEX, LEND and HEX); your subsequent ON/OFF choices are saved normally.
echo Optional stop-loss is OFF by default. Manually arm it in the cockpit and choose a 1%-10% net-of-gas threshold; when armed it operates independently of AUTO. PulseX tax routes use exact approvals and receiver-output simulation.
echo A manually armed stop is a trigger, not a guaranteed maximum realized loss; stale/unverified routes are not force-sold.
echo No token is preselected; autopilot ranks only enabled targets. LOW_VOLUME supports up to three distinct open assets; NORMAL supports one. Every lot keeps independent cost, route, gas, recovery, timing, adaptive market cache and exit accounting; the local signer serializes transactions. One lot route failure does not starve others, but any unresolved exit error blocks new entries until a clean check. Cash Out sells only the currently active lot. The 90% exposure ceiling remains aggregate.
echo Existing target-token balances do not block new tracked entries.
echo Evidence-rich HUNTER X 2.12.0 ChatGPT report is capped at 14,000 characters and records actual entry allocation plus staged Cash Out state; no private keys or provider API credentials are included.
echo Saved signer-profile controls and route readiness checks are included.
echo Cash Out queues behind AUTOPILOT_CYCLE, POSITION_EXIT_QUOTE or ROUTE_SCAN; it targets the active tracked lot only and never interrupts a pending/uncertain transaction. Sale completion requires receipt and wallet-delta verification. Other tracked lots remain saved and managed.
echo If another HUNTER X signer is already running at 127.0.0.1:8765, the new signer refuses to start before asking for your keystore. Close the old terminal first.
echo Dashboard and signer must both report version 2.12.0. AUTO remains OFF on launch; verify the live cockpit before arming.
echo Your wallet key and keystore password are entered only in this terminal's hidden prompts.
echo Never paste your key or recovery phrase into a website or chat.
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher was not found.
  echo Install Python 3.14 64-bit from https://www.python.org/downloads/windows/
  pause
  exit /b 1
)
py -3.14 --version >nul 2>nul
if errorlevel 1 (
  echo Python 3.14 64-bit was not found.
  echo Install Python 3.14 from https://www.python.org/downloads/windows/
  echo HUNTER X is pinned to Python 3.14 because its Windows dependencies
  echo are not yet available as compatible wheels for Python 3.15.
  pause
  exit /b 1
)
echo Downloading pinned HUNTER X source files...
curl.exe -fL "%AGENT%" -o "hunterx_local_agent.py" || goto :error
curl.exe -fL "%DASH%" -o "HUNTER_X_LOCAL.html" || goto :error
curl.exe -fL "%MULTIDEX%" -o "hunterx_multidex.py" || goto :error
curl.exe -fL "%REQS%" -o "requirements_hunterx.txt" || goto :error
echo.
echo Installing required Python packages with Python 3.14...
py -3.14 -m pip install --user -r requirements_hunterx.txt
if errorlevel 1 goto :error
echo.
echo Starting HUNTER X local signer with Python 3.14...
py -3.14 hunterx_local_agent.py
if errorlevel 1 goto :error
exit /b 0
:error
echo.
echo Setup failed or the local agent exited. No key was uploaded to GitHub or ChatGPT.
pause
exit /b 1
