# Starts ScriptMark AI at http://127.0.0.1:8000  (Windows PowerShell)
# First run: creates the Python environment, installs packages, builds the UI and seeds demo data.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    python -m venv .venv
    & $py -m pip install -r requirements.txt
}
if (-not (Test-Path "frontend\dist\index.html")) {
    Push-Location frontend
    npm install
    npm run build
    Pop-Location
}
Set-Location backend
& $py seed.py
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
