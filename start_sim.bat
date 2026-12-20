@echo off
rem Start the app with the simulated scales
cd /d "%~dp0"
rem The block is read as a whole, so it is safe to update this file while the app is running
(
  call "%~dp0prepare.bat" || exit /b 1
  .venv\Scripts\python.exe start.py --mode sim %*
  pause
  exit /b
)
