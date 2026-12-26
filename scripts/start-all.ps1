# Opens backend and frontend in two PowerShell windows, then the browser.
$root = Split-Path $PSScriptRoot -Parent
Start-Process powershell -ArgumentList "-NoExit", "-File", "$root\scripts\start-backend.ps1"
Start-Process powershell -ArgumentList "-NoExit", "-File", "$root\scripts\start-frontend.ps1"
Start-Sleep -Seconds 6
Start-Process "http://localhost:5173"
Write-Host "API docs: http://127.0.0.1:8000/docs"
