#!/usr/bin/env bash
# Linux/macOS equivalent of start-all.ps1
set -e; cd "$(dirname "$0")/.."
(cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000 &) 
cd frontend && npm run dev
