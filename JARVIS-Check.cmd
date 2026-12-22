@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Missing .venv. Put this file beside Start-JARVIS.cmd and run Setup-Windows.cmd if needed.
 pause
 exit /b 1
)
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" -X utf8 -c "import sys;exec(open(sys.argv[1],encoding='utf8').read().split('# PYTHON'+' START',1)[1])" "%~f0"
if errorlevel 1 pause
exit /b
# PYTHON START
import json, os, socket, subprocess as sp, sys, tempfile, threading
from pathlib import Path

def probe():
    with tempfile.TemporaryFile() as log:
        p=sp.Popen([sys.executable,'-u','-m','jarvis.host'],stdin=sp.PIPE,stdout=sp.PIPE,stderr=log)
        timer=threading.Timer(45,p.kill)
        timer.start()
        try:
            for line in p.stdout:
                try:
                    data=json.loads(line)
                except ValueError:
                    continue
                if isinstance(data,dict) and data.get('token') and data.get('port'):
                    p.stdin.close()
                    if p.wait(timeout=8)==0:
                        return None
                    break
        finally:
            timer.cancel()
            if p.poll() is None:
                p.kill()
            p.wait()
        log.seek(0)
        return log.read().decode('utf8','replace')[-2500:] or f'Engine exited with code {p.returncode}. Startup limit 45 seconds.'

print('Checking JARVIS desktop engine. Keep this window open.')
error=probe()
if error and any(x in error for x in ('10048','10013','Address already in use')):
    print('Port unavailable. Trying a temporary local port.')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        os.environ['JARVIS_PORT']=str(s.getsockname()[1])
    error=probe()
if error:
    print('Engine check failed. Review locally. Hide personal details before sharing.')
    print(error.replace(str(Path.home()),'%USERPROFILE%'))
    sys.exit(1)
print('Engine check passed. Opening dashboard.')
exe=Path('node_modules/electron/dist/electron.exe').absolute()
if not exe.exists():
    sys.exit('Electron missing. Run Setup-Windows.cmd.')
sys.exit(sp.call([str(exe),str(Path.cwd())]))
