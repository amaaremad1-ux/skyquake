# SKYQUAKE X database migration helper.
# Applies Alembic migrations to the configured database (DATABASE_URL / DATA_DIR
# environment variables are honored by migrations/env.py).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Virtual environment missing. Run scripts/setup.ps1 first." -ForegroundColor Yellow
    exit 1
}

.\.venv\Scripts\python -m alembic upgrade head
Write-Host "Migrations applied." -ForegroundColor Green
