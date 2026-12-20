@echo off
rem Optional: install the label photo reader (about 320 MB)
cd /d "%~dp0"
call "%~dp0prepare.bat" ocr || exit /b 1
pause
