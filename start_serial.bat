@echo off
rem Start the app with the real scales (ESP32)
cd /d "%~dp0"
call "%~dp0prepare.bat" || exit /b 1
.venv\Scripts\python.exe app.py --mode serial %*
pause
