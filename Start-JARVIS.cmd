@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto :missing
if not exist "node_modules\electron\dist\electron.exe" goto :missing
if not exist "dist\index.html" goto :missing
start "" "%CD%\node_modules\electron\dist\electron.exe" .
exit /b 0
:missing
echo Run Setup-Windows.cmd first with the ZIP fully extracted.
pause
exit /b 1
