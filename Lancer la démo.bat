@echo off
rem Démo complète de MedScribe (étapes 12.1 et 12.15d) : cabinet israélien en hébreu, base séparée demo.db, IA simulée.
rem Ouvre http://localhost:8001
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m tools.demo --riche
pause
