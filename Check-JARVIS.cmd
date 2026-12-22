@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run Install-JARVIS.cmd first.
 pause
 exit /b 1
)
echo Close JARVIS first to avoid loading models twice.
echo Running local checks. No camera or microphone will be opened.
".venv\Scripts\python.exe" -u -m jarvis.check
pause
