@echo off
cd /d "%~dp0"
if not exist .venv python -m venv .venv
.venv\Scripts\python.exe setup_and_run.py
pause
