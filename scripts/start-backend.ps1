Set-Location (Join-Path (Split-Path $PSScriptRoot -Parent) "backend")
..\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
