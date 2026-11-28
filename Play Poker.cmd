@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto check
where py >nul 2>nul
if errorlevel 1 goto usepython
py -3 -m venv .venv
if not errorlevel 1 goto check
:usepython
python -m venv .venv
if errorlevel 1 goto failed
:check
".venv\Scripts\python.exe" -c "import importlib.util as u, sys; sys.exit(0 if all(u.find_spec(p) for p in ('torch', 'streamlit')) else 1)"
if not errorlevel 1 goto play
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:play
".venv\Scripts\python.exe" -m streamlit run app.py --server.address=127.0.0.1 --server.fileWatcherType=none
if not errorlevel 1 exit /b 0
:failed
echo Could not start Adaptive Poker AI. See the message above and the setup instructions in README.md.
pause
exit /b 1
