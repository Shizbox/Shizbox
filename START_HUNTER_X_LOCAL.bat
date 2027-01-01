@echo off
setlocal
cd /d "%~dp0"
set "AGENT=https://raw.githubusercontent.com/Shizbox/Shizbox/0f0340059e44ab44ecd2d414964161fe07fffde3/hunterx_local_agent.py"
set "DASH=https://raw.githubusercontent.com/Shizbox/Shizbox/0f0340059e44ab44ecd2d414964161fe07fffde3/HUNTER_X_LOCAL.html"
set "MULTIDEX=https://raw.githubusercontent.com/Shizbox/Shizbox/0f0340059e44ab44ecd2d414964161fe07fffde3/hunterx_multidex.py"
set "REQS=https://raw.githubusercontent.com/Shizbox/Shizbox/0f0340059e44ab44ecd2d414964161fe07fffde3/requirements_hunterx.txt"
echo.
echo ==========================================
echo       HUNTER X 2.0.1 - LIQUID GLASS AUTOPILOT
echo ==========================================
echo.
echo This installs the HUNTER X 2.0.1 local trading process.
echo Trade targets: PCOCK, PNS, DEX, LEND and HEX use common PLS/WPLS accounting; PCOCK and pDAI are route hubs.
echo Direct Liberty V3 WPLS/PCOCK/pDAI paths remain independently verified. Umbra challenges the best market with native PLS routes across PulseX, 9mm and other supported DEX liquidity.
echo Native PLS above the 250,000 PLS reserve can fund exact native Umbra swaps; direct Liberty routes wrap only the WPLS shortfall. Reserve protection stays active.
echo RPC failover: PublicNode, LibertySwap RPC, PulseChain official RPC.
echo Umbra execution requires full ExecuteSim, exact router/value/minOut validation, and a local eth_call before the signer broadcasts. Non-simulated routes are rejected. Umbra is not externally audited.
echo Route competition compares net round-trip output after fees, gas, approvals and slippage; a more complex route must improve by at least $0.05 USD. Auto regime adapts to six-hour market history; low-volume entries use sequential 18% tickets. Normal entries use up to 90% of available PLS/WPLS quote inventory, subject to the 90% aggregate deployment cap. Default profit ceiling +3.00%; adaptive +1.50% to +2.50% targets, with a +1.50% trailing net-profit lock after a +3.00% peak and a 1.00% giveback.
echo No token is preselected; autopilot ranks five targets. This release still tracks one open position at a time; multi-token concurrent positions are not enabled. The 90% ceiling applies to the single active entry, not 90% per asset.
echo Existing target-token balances do not block new tracked entries.
echo Evidence-rich HUNTER X 2.0.1 ChatGPT report is capped at 7,200 characters and records the actual entry regime/allocation and Cash Out queue state; no private keys or provider API credentials are included.
echo Saved signer-profile controls and route readiness checks are included.
echo Manual Cash Out can queue behind a safe autopilot read/quote cycle; it never interrupts a pending or uncertain transaction. Autopilot cannot arm until a fresh, verified route passes quote inventory, reverse quote, gas conversion and flat-round-trip friction checks.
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
