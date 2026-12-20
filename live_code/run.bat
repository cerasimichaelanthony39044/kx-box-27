@echo off
rem Run the code written on stage
cd /d "%~dp0.."
.venv\Scripts\python.exe live_code\calc_live.py
pause
