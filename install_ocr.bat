@echo off
rem Optional: install the label photo reader (about 320 MB). The "settings" page can do the same
cd /d "%~dp0"
(
  if exist python\python.exe (
    set PYTHONNOUSERSITE=1
    python\python.exe prepare.py ocr
  ) else (
    call "%~dp0prepare.bat" ocr || exit /b 1
  )
  pause
  exit /b
)
