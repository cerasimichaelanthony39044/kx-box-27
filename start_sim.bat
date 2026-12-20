@echo off
rem Start the app with the simulated scales
cd /d "%~dp0"
call "%~dp0prepare.bat" || exit /b 1
.venv\Scripts\python.exe app.py --mode sim %*
pause
