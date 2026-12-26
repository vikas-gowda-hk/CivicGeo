# Deletes the local SQLite dev database and uploads, then re-seeds demo data.
Set-Location (Join-Path (Split-Path $PSScriptRoot -Parent) "backend")
Remove-Item -ErrorAction SilentlyContinue civicgeo_dev.db
Get-ChildItem uploads -Exclude .gitkeep | Remove-Item -Force -ErrorAction SilentlyContinue
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\python.exe -m app.seed
