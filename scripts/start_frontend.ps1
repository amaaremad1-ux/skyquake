# SKYQUAKE X frontend launcher (local development).
# Starts the Vite dev server on http://127.0.0.1:5173; /api is proxied to the
# backend on http://127.0.0.1:8000.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\frontend")

if (-not (Test-Path ".\node_modules")) {
    Write-Host "node_modules missing; running npm install ..."
    npm install
}

Write-Host "Starting SKYQUAKE X frontend on http://127.0.0.1:5173 ..."
npm run dev -- --host 127.0.0.1
