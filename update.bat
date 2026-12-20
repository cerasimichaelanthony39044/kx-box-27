@echo off
rem Download the newest version. Only needed when the app does not open, otherwise use the web page
cd /d "%~dp0"
(
  call "%~dp0prepare.bat" || exit /b 1
  .venv\Scripts\python.exe update.py && call "%~dp0prepare.bat"
  pause
  exit /b
)
