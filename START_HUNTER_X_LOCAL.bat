@echo off
setlocal
cd /d "%~dp0"
set "AGENT=https://raw.githubusercontent.com/Shizbox/Shizbox/0756825a1b8c1c87c640cee1835d66699b1caed0/hunterx_local_agent.py"
set "DASH=https://raw.githubusercontent.com/Shizbox/Shizbox/0756825a1b8c1c87c640cee1835d66699b1caed0/HUNTER_X_LOCAL.html"
set "MULTIDEX=https://raw.githubusercontent.com/Shizbox/Shizbox/0756825a1b8c1c87c640cee1835d66699b1caed0/hunterx_multidex.py"
set "REQS=https://raw.githubusercontent.com/Shizbox/Shizbox/0756825a1b8c1c87c640cee1835d66699b1caed0/requirements_hunterx.txt"
echo.
echo ==========================================
echo       HUNTER X 2.6.0 - NEXUS COCKPIT / DUAL-GENERATION TAX-AWARE CASH OUT
echo ==========================================
echo.
echo This installs the HUNTER X 2.6.0 local trading process.
echo NEXUS cockpit: animated interactive five-node orbital market field plus a 25-minute normalized five-asset Pulse Matrix using local pool history; nodes only stage manual selection.
echo Trade targets: PCOCK, PNS, DEX, LEND and HEX use common PLS/WPLS accounting; PCOCK and pDAI are route hubs.
echo Direct Liberty V3 WPLS/PCOCK/pDAI paths remain independently verified. Umbra challenges native-PLS routes across PulseX, 9mm and other supported DEX liquidity.
echo PulseX v1 and v2 exits are challenged separately with generation-specific Router02/Factory/pair checks, exact allowance and read-only fee-on-transfer output simulation before signing. V1 is legacy; it is only used if the on-chain route and simulation pass.
echo Native PLS above the 250,000 PLS reserve can fund exact native Umbra swaps; direct Liberty routes wrap only the WPLS shortfall. Reserve protection stays active.
echo RPC failover: PublicNode, LibertySwap RPC, PulseChain official RPC.
echo Umbra execution requires full ExecuteSim, exact router/value/minOut validation, and a local eth_call before the signer broadcasts. Non-simulated routes are rejected. Umbra is not externally audited.
echo Route competition compares net round-trip output after fees, gas, approvals and slippage; a more complex route must improve by at least $0.05 USD. Auto regime adapts to six-hour market history; low-volume entries use 30% tickets and a 3-second cycle interval. LOW_VOLUME exits use a 2m base, 3m half-target and 6m breakeven-recovery checkpoint; normal exits retain the 10m/15m/30m schedule. Normal entries use up to 90% of available PLS/WPLS quote inventory, subject to the 90% aggregate deployment cap. Profit ceiling +2.25%; low-volume net targets +0.50%/+0.75% taper to +0.38%. No forced loss sale.
echo Each asset has a persistent global ON/OFF switch; OFF blocks automatic and manual new buys but keeps monitoring and position exits active. Schema-7 upgrade re-enables PCOCK for its active-market lane, while preserving saved PNS and HEX OFF states.
echo Optional stop-loss is OFF by default. Manually arm it in the cockpit and choose a 1%-10% net-of-gas threshold; when armed it operates independently of AUTO. PulseX tax routes use exact approvals and receiver-output simulation.
echo A manually armed stop is a trigger, not a guaranteed maximum realized loss; stale/unverified routes are not force-sold.
echo No token is preselected; autopilot ranks only enabled targets. This release still tracks one open position at a time; multi-token concurrent positions are not enabled. The 90% ceiling applies to the single active entry, not 90% per asset.
echo Existing target-token balances do not block new tracked entries.
echo Evidence-rich HUNTER X 2.6.0 ChatGPT report is capped at 14,000 characters and records actual entry allocation plus staged Cash Out state; no private keys or provider API credentials are included.
echo Saved signer-profile controls and route readiness checks are included.
echo Cash Out queues behind AUTOPILOT_CYCLE, POSITION_EXIT_QUOTE or ROUTE_SCAN; it is tied to the original position and never interrupts a pending/uncertain transaction. Sale completion requires receipt and wallet-delta verification.
echo If another HUNTER X signer is already running at 127.0.0.1:8765, the new signer refuses to start before asking for your keystore. Close the old terminal first.
echo Dashboard and signer must both report version 2.6.0 before Arm, Force Buy or Cash Out can be enabled.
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
