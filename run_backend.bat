@echo off
rem SKYQUAKE X backend launcher. Uses the project virtual environment.
cd /d e:\sky
if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment missing. Run scripts\setup.ps1 first.
    exit /b 1
)
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
