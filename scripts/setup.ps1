# SKYQUAKE X one-time environment setup.
# Creates the Python virtual environment, installs backend dependencies and
# installs frontend packages.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Write-Host "== Python environment =="
if (-not (Test-Path ".\.venv")) {
    python -m venv .venv
}
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\pip install -r requirements.txt

Write-Host "== Frontend packages =="
Push-Location frontend
npm install
Pop-Location

Write-Host ""
Write-Host "Setup complete. Start the app with scripts\start_all.ps1" -ForegroundColor Green
