@echo off
rem Starts again from a fresh demo (erases demo.db, never the real database medscribe.db), then launches it.
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m tools.demo --reset --riche
pause
