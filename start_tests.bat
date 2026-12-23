@echo off
rem Run all tests and show each one
cd /d "%~dp0"
rem A portable copy has its own Python in the "python" folder, otherwise use .venv
(
  if exist python\python.exe (
    set PYTHONNOUSERSITE=1
    python\python.exe prepare.py || (pause & exit /b 1)
    python\python.exe -m unittest -v
  ) else (
    call "%~dp0prepare.bat" || exit /b 1
    .venv\Scripts\python.exe -m unittest -v
  )
  pause
  exit /b
)
