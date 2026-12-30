<#
.SYNOPSIS
  Menjalankan AI Agent Business Automation secara lokal di Windows (Backend FastAPI :8000 + Frontend Vite :5173).
  Jika DATABASE_URL tidak disetel di backend/.env, otomatis menggunakan SQLite lokal (local_demo.db) agar langsung berjalan tanpa Docker.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path "$Root\backend\.env")) {
    if (-not $env:DATABASE_URL) {
        $env:DATABASE_URL = "sqlite:///./local_demo.db"
    }
    if (-not $env:LLM_PROVIDER) {
        $env:LLM_PROVIDER = "mock"
    }
}

Write-Host "[1/2] Menjalankan migrasi & seed database..." -ForegroundColor Cyan
Push-Location "$Root\backend"
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m app.seed
Pop-Location

Write-Host "[2/2] Membuka Backend (http://localhost:8000) dan Frontend (http://localhost:5173)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; if (-not `$env:DATABASE_URL) { `$env:DATABASE_URL='sqlite:///./local_demo.db' }; .\.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; npm run dev"
Write-Host "Aplikasi berjalan! Buka http://localhost:5173 di browser Anda." -ForegroundColor Green
