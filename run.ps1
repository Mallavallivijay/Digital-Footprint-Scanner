# Starts the Digital Footprint Scanner on http://127.0.0.1:8000 (local only)
#   .\run.ps1          build the React frontend if needed, then start
#   .\run.ps1 -Build   force a rebuild of the frontend first
param([switch]$Build)
Set-Location $PSScriptRoot

if (-not (Test-Path .venv)) {
    python -m venv .venv
    .\.venv\Scripts\python -m pip install --upgrade pip
}
.\.venv\Scripts\pip install -q -r requirements.txt

if ($Build -or -not (Test-Path frontend\dist\index.html)) {
    Push-Location frontend
    if (-not (Test-Path node_modules)) { npm install --no-fund --no-audit }
    npm run build
    Pop-Location
}

Start-Process "http://127.0.0.1:8000"
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
