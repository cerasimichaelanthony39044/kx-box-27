@echo off
rem Download the newest version from GitHub
cd /d "%~dp0"
rem The block is read as a whole, so it is safe even if this file itself gets updated
(
  call "%~dp0prepare.bat" || exit /b 1
  .venv\Scripts\python.exe update.py && call "%~dp0prepare.bat"
  pause
  exit /b
)
