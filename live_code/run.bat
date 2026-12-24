@echo off
rem Run the code written off stage: usage to sodium
cd /d "%~dp0.."
if exist python\python.exe (
  set PYTHONNOUSERSITE=1
  python\python.exe live_code\calc_live.py
) else (
  .venv\Scripts\python.exe live_code\calc_live.py
)
pause
