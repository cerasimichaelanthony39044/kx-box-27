@echo off
rem Download the newest version. Only needed when the app does not open, otherwise use the web page
cd /d "%~dp0"
(
  if exist python\python.exe (
    set PYTHONNOUSERSITE=1
    python\python.exe update.py && python\python.exe prepare.py
  ) else (
    call "%~dp0prepare.bat" || exit /b 1
    .venv\Scripts\python.exe update.py && call "%~dp0prepare.bat"
  )
  pause
  exit /b
)
