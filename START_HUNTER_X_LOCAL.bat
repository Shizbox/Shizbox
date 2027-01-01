@echo off
setlocal
cd /d "%~dp0"
set "AGENT=https://raw.githubusercontent.com/Shizbox/Shizbox/27db2c6ef1b8d6dfaa564e630e6cdd7a3b37a173/hunterx_local_agent.py"
set "DASH=https://raw.githubusercontent.com/Shizbox/Shizbox/27db2c6ef1b8d6dfaa564e630e6cdd7a3b37a173/HUNTER_X_LOCAL.html"
set "MULTIDEX=https://raw.githubusercontent.com/Shizbox/Shizbox/27db2c6ef1b8d6dfaa564e630e6cdd7a3b37a173/hunterx_multidex.py"
set "REQS=https://raw.githubusercontent.com/Shizbox/Shizbox/27db2c6ef1b8d6dfaa564e630e6cdd7a3b37a173/requirements_hunterx.txt"
echo.
echo ==========================================
echo       HUNTER X 2.0.0 - LIQUID GLASS AUTOPILOT
echo ==========================================
echo.
echo This installs the HUNTER X 2.0 local trading process.
echo Trade targets: PCOCK, PNS, DEX, LEND and HEX use common PLS/WPLS accounting; PCOCK and pDAI are route hubs.
echo Direct Liberty V3 WPLS/PCOCK/pDAI paths remain independently verified. Umbra challenges the best market with native PLS routes across PulseX, 9mm and other supported DEX liquidity.
echo Native PLS above the 250,000 PLS reserve can fund exact native Umbra swaps; direct Liberty routes wrap only the WPLS shortfall. Reserve protection stays active.
echo RPC failover: PublicNode, LibertySwap RPC, PulseChain official RPC.
echo Umbra execution requires full ExecuteSim, exact router/value/minOut validation, and a local eth_call before the signer broadcasts. Non-simulated routes are rejected. Umbra is not externally audited.
echo Route competition compares net round-trip output after fees, gas, approvals and slippage; a more complex route must improve by at least $0.05 USD. Auto regime adapts to six-hour market history; low-volume entries use sequential 18% tickets and +0.50% to +1.00% net targets only when costs allow. P&L is quote-asset denominated.
echo No token is preselected; autopilot ranks five targets. One position at a time; 90% is the aggregate deployment ceiling, never 90% per lane.
echo Existing target-token balances do not block new tracked entries.
echo Evidence-rich HUNTER X 2.0 ChatGPT report is capped at 7,200 characters; no private keys or provider API credentials are included.
echo Saved signer-profile controls and route readiness checks are included.
echo Autopilot cannot arm until a fresh, verified route passes quote inventory, reverse quote, gas conversion and flat-round-trip friction checks.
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
