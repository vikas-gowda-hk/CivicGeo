Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path .env)) { Write-Error "Create .env from .env.example first (set POSTGRES_PASSWORD and CIVICGEO_SECRET_KEY)"; exit 1 }
docker compose up --build -d
docker compose ps
Write-Host "Open http://localhost:8080"
