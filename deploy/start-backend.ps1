# Start the Py2EXE Online backend on Windows (foreground).
# Usage:
#   powershell -ExecutionPolicy Bypass -File deploy\start-backend.ps1
# Optional environment variables: HOST, PORT, WORK_ROOT, ALLOWED_ORIGINS.

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Host "Creating virtual environment in $projectRoot\.venv ..."
    python -m venv (Join-Path $projectRoot ".venv")
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r (Join-Path $projectRoot "backend\requirements.txt")
}

if (-not $env:HOST) { $env:HOST = "0.0.0.0" }
if (-not $env:PORT) { $env:PORT = "8000" }
if (-not $env:WORK_ROOT) { $env:WORK_ROOT = (Join-Path $projectRoot "backend\work") }

Set-Location (Join-Path $projectRoot "backend")
Write-Host "Starting Py2EXE Online on http://$($env:HOST):$($env:PORT) ..."
& $venvPython "run.py"
