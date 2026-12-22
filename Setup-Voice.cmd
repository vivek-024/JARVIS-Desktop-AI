@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
 echo Run Setup-Windows.cmd first.
 pause
 exit /b 1
)
echo Close J.A.R.V.I.S. before installing the voice models.
echo Downloading Whisper and British English Piper for local speech.
"%PY%" -m pip install -r requirements-desktop.txt -r requirements-voice.txt || goto :failed
"%PY%" -m pip check || goto :failed
"%PY%" -m jarvis models || goto :failed
echo Voice installed. Start J.A.R.V.I.S., click the microphone and choose Enable voice.
if not defined JARVIS_ALL pause
exit /b 0
:failed
echo Voice setup did not finish. Check your connection and the error above.
if not defined JARVIS_ALL pause
exit /b 1
