@echo off
rem Start the app. Which scale to use (simulated or real) is chosen in the web page: Settings
cd /d "%~dp0"
rem The block is read as a whole, so it is safe to update this file while the app is running
rem A portable copy has its own Python in the "python" folder, otherwise use .venv
(
  if exist python\python.exe (
    set PYTHONNOUSERSITE=1
    python\python.exe prepare.py || (pause & exit /b 1)
    python\python.exe start.py %*
  ) else (
    call "%~dp0prepare.bat" || exit /b 1
    .venv\Scripts\python.exe start.py %*
  )
  pause
  exit /b
)
