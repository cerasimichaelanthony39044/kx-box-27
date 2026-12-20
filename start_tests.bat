@echo off
rem Run all tests and show each one
cd /d "%~dp0"
call "%~dp0prepare.bat" || exit /b 1
.venv\Scripts\python.exe -m unittest -v
pause
