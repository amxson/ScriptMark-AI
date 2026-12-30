# Starts ScriptMark AI at http://127.0.0.1:8000  (Windows PowerShell). Another port: .\start.ps1 -Port 8080
# First run: creates the Python environment, installs packages, builds the UI and seeds demo data,
# and downloads the models.
param([int]$Port = 8000)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

$installed = Join-Path $PSScriptRoot ".venv\packages-installed"
if (-not (Test-Path $installed)) {
    if (-not (Test-Path $py)) { python -m venv .venv }
    & $py -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Package installation failed. Check the internet connection and run start.ps1 again." }
    New-Item -ItemType File $installed | Out-Null
}
if (-not (Test-Path "frontend\dist\index.html")) {
    Push-Location frontend
    npm install
    npm run build
    Pop-Location
}
$marker = Join-Path $PSScriptRoot ".venv\models-downloaded"
if (-not (Test-Path $marker)) {
    Write-Host "Downloading the recognition and scoring models (about 1.1 GB, once)..."
    & $py download_models.py
    if ($LASTEXITCODE -ne 0) { throw "Model download failed. Check the internet connection and run start.ps1 again." }
    New-Item -ItemType File $marker | Out-Null
}
Set-Location backend
& $py seed.py
& $py -m uvicorn app.main:app --host 127.0.0.1 --port $Port
