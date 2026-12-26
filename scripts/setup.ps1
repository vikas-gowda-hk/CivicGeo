# One-time setup on Windows (PowerShell). Run from the project root:  .\scripts\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
Write-Host "== Python 3.11 virtual environment ==" -ForegroundColor Cyan
if (-not (Test-Path .venv)) { py -3.11 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (-not (Test-Path .env)) {
  Copy-Item .env.example .env
  $secret = .\.venv\Scripts\python.exe -c "import secrets;print(secrets.token_urlsafe(48))"
  (Get-Content .env) -replace 'replace-with-64-random-chars', $secret | Set-Content .env
  Copy-Item .env backend\.env
  Write-Host "Created .env with a random secret key" -ForegroundColor Green
}
Write-Host "== Train the NLP model ==" -ForegroundColor Cyan
.\.venv\Scripts\python.exe ai_ml\training\train_nlp.py
Write-Host "== Database migrations + demo data ==" -ForegroundColor Cyan
Push-Location backend
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\python.exe -m app.seed
Pop-Location
Write-Host "== Frontend packages ==" -ForegroundColor Cyan
Push-Location frontend; npm ci --no-audit --no-fund; Pop-Location
Write-Host "Setup complete. Start with .\scripts\start-all.ps1" -ForegroundColor Green
