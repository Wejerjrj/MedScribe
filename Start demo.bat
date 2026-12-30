@echo off
rem Full MedScribe demo (steps 12.1 and 12.15d): Israeli practice in Hebrew, separate database demo.db, simulated AI.
rem Opens http://localhost:8001
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m tools.demo --riche
pause
