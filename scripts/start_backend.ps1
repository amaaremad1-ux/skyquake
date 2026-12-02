# SKYQUAKE X backend launcher (local development).
# Starts the FastAPI service on http://127.0.0.1:8000 with API docs at /api/docs.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Virtual environment missing. Run scripts/setup.ps1 first." -ForegroundColor Yellow
    exit 1
}

Write-Host "Starting SKYQUAKE X backend on http://127.0.0.1:8000 ..."
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
