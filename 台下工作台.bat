@echo off
rem Offstage workbench: type real code and run real commands while a teammate is on stage
rem Usage: double-click and choose who you are, or pass pm / hw / dev
cd /d "%~dp0"
if exist python\python.exe (
  set PYTHONNOUSERSITE=1
  python\python.exe offstage\workbench.py %*
) else (
  .venv\Scripts\python.exe offstage\workbench.py %*
)
if errorlevel 1 pause
