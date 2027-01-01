@echo off
setlocal
cd /d "%~dp0"
set "AGENT=https://raw.githubusercontent.com/Shizbox/Shizbox/54e1d9f17ef4a6691b399f52c6a7ca4d9902bf97/hunterx_local_agent.py"
set "DASH=https://raw.githubusercontent.com/Shizbox/Shizbox/54e1d9f17ef4a6691b399f52c6a7ca4d9902bf97/HUNTER_X_LOCAL.html"
set "REQS=https://raw.githubusercontent.com/Shizbox/Shizbox/1df408a446c593ce9215da4e747afceb808ac742/requirements_hunterx.txt"
echo.
echo ==========================================
echo       HUNTER X 1.11.0 - PLS/WPLS UNIVERSAL QUOTE ENGINE
echo ==========================================
echo.
echo This installs the local trading process.
echo Trade targets: PCOCK, PNS, DEX, LEND and HEX all use WPLS as the common quote asset.
echo Direct WPLS pools are preferred; pools quoted in PCOCK can use a verified WPLS -> PCOCK -> target route. PCOCK is never required as wallet inventory.
echo Native PLS above the 250,000 PLS reserve is wrapped only for the exact required WPLS ticket. Keep the protected reserve untouched.
echo RPC failover: PublicNode, LibertySwap RPC, PulseChain official RPC.
echo Every pool leg must pass canonical Liberty V3 token, factory, fee-tier and fresh Quoter verification. PulseX and 9mm remain unsupported until separate venue adapters pass verification.
echo Auto regime adapts to six-hour market history; low-volume entries use sequential 18% tickets and +0.50% to +1.00% net targets only when costs allow. P&L is quote-asset denominated.
echo No token is preselected; autopilot ranks five targets. One position at a time; 90% is the aggregate deployment ceiling, never 90% per lane.
echo Existing target-token balances do not block new tracked entries.
echo Evidence-rich ChatGPT report is capped at 7,200 characters; no private keys or provider API credentials are included.
echo Saved signer-profile controls and route readiness checks are included.
echo Autopilot cannot arm until a fresh, verified route passes quote inventory, reverse quote, gas conversion and flat-round-trip friction checks.
echo Your wallet key is entered only in this terminal's hidden prompt.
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
