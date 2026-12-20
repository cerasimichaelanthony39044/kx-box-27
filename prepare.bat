@echo off
rem Find Python, create .venv, then let prepare.py install what is missing
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto install
py -3.10 -m venv .venv 2>nul || py -3.11 -m venv .venv 2>nul || py -3.12 -m venv .venv 2>nul || py -3 -m venv .venv 2>nul || python -m venv .venv 2>nul
if exist .venv\Scripts\python.exe goto install
echo Python not found. Please install Python 3.12 from https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" when installing, then start again.
pause
exit /b 1
:install
.venv\Scripts\python.exe prepare.py %* && exit /b 0
pause
exit /b 1
