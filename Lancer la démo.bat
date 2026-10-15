@echo off
rem Démo complète de MedScribe (étape 12.1) : base séparée demo.db, IA simulée. Ouvre http://localhost:8001
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m tools.demo
pause
