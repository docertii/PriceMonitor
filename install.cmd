@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" manage.py migrate --noinput
if errorlevel 1 goto failed
".venv\Scripts\python.exe" manage.py seed_catalog
if errorlevel 1 goto failed
echo Installation complete. Run start.cmd.
pause
exit /b 0
:failed
echo Installation failed. Install Python 3.11 or newer with pip and try again.
pause
exit /b 1
