@echo off
setlocal
cd /d "%~dp0"
set "AGENT=https://raw.githubusercontent.com/Shizbox/Shizbox/7b2d27f4fd0e8ff3f240335ed8000ff502e562a7/hunterx_local_agent.py"
set "DASH=https://raw.githubusercontent.com/Shizbox/Shizbox/1219911a7ae83e10daf20f95d5268cf4bd9f9f37/HUNTER_X_LOCAL.html"
set "REQS=https://raw.githubusercontent.com/Shizbox/Shizbox/1df408a446c593ce9215da4e747afceb808ac742/requirements_hunterx.txt"
echo.
echo ==========================================
echo       HUNTER X 1.8.2 - LOCAL AUTO SIGNER
echo ==========================================
echo.
echo This installs the local trading process.
echo Targets: PNS, DEX, LEND and HEX, using PCOCK inventory.
echo Direct PCOCK and PCOCK-to-WPLS-to-target routes are compared.
echo WPLS is an intermediate route asset; PLS remains gas-only.
echo Exit goals adapt to live market flow; maximum hold is 30 minutes.
echo Compact ChatGPT report copy is capped at 3,600 characters.
echo Saved signer-profile controls and route readiness checks are included.
echo Autopilot cannot arm until a fresh fully verified route is available.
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
