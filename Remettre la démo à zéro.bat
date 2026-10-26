@echo off
rem Repart d'une démo neuve (efface demo.db, jamais la vraie base medscribe.db), puis la lance.
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m tools.demo --reset --riche
pause
