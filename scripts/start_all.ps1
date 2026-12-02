# SKYQUAKE X one-click launcher: backend + frontend in separate windows.
$ErrorActionPreference = "Stop"
$root = Join-Path $PSScriptRoot ".."

Write-Host "Launching SKYQUAKE X..."
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $PSScriptRoot "start_backend.ps1") -WorkingDirectory $root
Start-Sleep -Seconds 2
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $PSScriptRoot "start_frontend.ps1") -WorkingDirectory $root

Write-Host ""
Write-Host "Backend : http://127.0.0.1:8000  (docs: /api/docs)"
Write-Host "Frontend: http://127.0.0.1:5173"
Write-Host "Admin credentials are generated at data\demo_credentials.txt on first backend start."
