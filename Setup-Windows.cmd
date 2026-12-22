@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo J.A.R.V.I.S. - desktop setup
echo Close any running copy of J.A.R.V.I.S. before continuing.
where node.exe >nul 2>&1 || goto :node
where npm.cmd >nul 2>&1 || goto :node
node -e "const [a,b]=process.versions.node.split('.').map(Number); process.exit(a>22 || (a===22 && b>=12) ? 0 : 1)" || goto :node
if exist ".venv\Scripts\python.exe" goto :install
py -3.11 -c "import sys" >nul 2>&1 && goto :py311
py -3.12 -c "import sys" >nul 2>&1 && goto :py312
python -c "import sys; assert sys.version_info[:2] in ((3,11),(3,12))" >nul 2>&1 || goto :python
python -m venv .venv || goto :failed
goto :install
:py311
py -3.11 -m venv .venv || goto :failed
goto :install
:py312
py -3.12 -m venv .venv || goto :failed
:install
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import sys,struct; assert sys.version_info[:2] in ((3,11),(3,12)) and struct.calcsize('P') == 8" || goto :python
if not exist ".env" copy /y ".env.example" ".env" >nul
echo [1/3] Installing Python and local hand tracking dependencies...
"%PY%" -m pip install --upgrade pip || goto :failed
"%PY%" -m pip install -r requirements-desktop.txt || goto :failed
"%PY%" -m pip check || goto :failed
echo [2/3] Installing the locked desktop dependencies...
call npm.cmd ci --include=dev --ignore-scripts --no-audit --no-fund || goto :failed
echo [3/3] Preparing Electron...
call npm.cmd run runtime || goto :failed
if not exist "dist\index.html" (
  call npm.cmd run build || goto :failed
)
echo.
if not defined JARVIS_ALL echo Setup complete. Double-click Start-JARVIS.cmd to start the assistant.
if not defined JARVIS_ALL echo For speech, run Setup-Voice.cmd once. For AI chat, see the quick start guide.
if not defined JARVIS_ALL pause
exit /b 0
:node
echo Install Node.js 24 LTS with npm, then reopen this file.
goto :failed
:python
echo Install 64-bit Python 3.11 or 3.12 with the Python Launcher.
goto :failed
:failed
echo Setup did not finish. Review the message above and run setup again.
if not defined JARVIS_ALL pause
exit /b 1
