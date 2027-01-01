# Starts ScriptMark AI at http://127.0.0.1:8000  (Windows PowerShell).
#   .\start.ps1 -Port 8080      another port
#   .\start.ps1 -Https          https://127.0.0.1:8000 with TLS 1.3 (self-signed: the browser warns once)
#   .\start.ps1 -SentenceBert   score with Sentence-BERT instead of the default entailment model
# First run: creates the Python environment, installs packages and PostgreSQL, builds the UI,
# seeds demo data and downloads the models.
param([int]$Port = 8000, [switch]$Https, [switch]$SentenceBert)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

$installed = Join-Path $PSScriptRoot ".venv\packages-installed"
$wanted = (Get-FileHash requirements.txt).Hash
if (-not (Test-Path $installed) -or (Get-Content $installed -ErrorAction SilentlyContinue) -ne $wanted) {
    if (-not (Test-Path $py)) { python -m venv .venv }
    & $py -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Package installation failed. Check the internet connection and run start.ps1 again." }
    Set-Content $installed $wanted
}
if (-not (Test-Path "database\node_modules\@embedded-postgres\windows-x64\native\bin\pg_ctl.exe")) {
    Write-Host "Installing PostgreSQL 16 into the project folder (once)..."
    npm ci --prefix database
    if ($LASTEXITCODE -ne 0) { throw "PostgreSQL installation failed. Check the internet connection and run start.ps1 again." }
}
if (-not (Test-Path "frontend\dist\index.html")) {
    Push-Location frontend
    npm ci
    npm run build
    Pop-Location
}
$marker = Join-Path $PSScriptRoot ".venv\models-downloaded"
if (-not (Test-Path $marker)) {
    Write-Host "Downloading the recognition and scoring models (about 2.3 GB, once)..."
    & $py download_models.py
    if ($LASTEXITCODE -ne 0) { throw "Model download failed. Check the internet connection and run start.ps1 again." }
    New-Item -ItemType File $marker | Out-Null
}
if ($SentenceBert) { $env:SCRIPTMARK_NLI = "0" } else { Remove-Item Env:SCRIPTMARK_NLI -ErrorAction SilentlyContinue }
Set-Location backend
try {
    & $py seed.py
    if ($Https) { & $py serve.py --port $Port --https } else { & $py serve.py --port $Port }
} finally {
    & $py -m app.postgres stop
}
