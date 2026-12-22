@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "JARVIS_ALL=1"
echo Close the old JARVIS window first. This installs the HUD, hand tracking and offline voice.
echo Microphone and camera stay off until you turn them on in the HUD.
call Setup-Windows.cmd
if errorlevel 1 goto :failed
call Setup-Voice.cmd
if errorlevel 1 goto :voicefailed
echo Installation complete. Start Ollama and double-click Start-JARVIS.cmd.
pause
exit /b 0
:voicefailed
echo The desktop is installed. Retry Setup-Voice.cmd for speech.
:failed
echo Review the first error above. Check-JARVIS.cmd can help identify missing components.
pause
exit /b 1
