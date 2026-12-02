# SKYQUAKE X test runner.
# Runs the backend pytest suite, the end-to-end API smoke test and the frontend
# production build. Uses a disposable database; the development data directory
# is not touched by the pytest suite.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Write-Host "== Backend unit/API tests (pytest) =="
.\.venv\Scripts\python -m pytest tests -q --ignore=tests/smoke_api.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "== End-to-end API smoke test =="
Write-Host "Requires the development backend running on http://127.0.0.1:8000 (scripts\start_backend.ps1)."
.\.venv\Scripts\python -m tests.smoke_api

Write-Host ""
Write-Host "== Frontend type-check and production build =="
Push-Location frontend
npm run build
Pop-Location

Write-Host ""
Write-Host "All checks finished." -ForegroundColor Green
