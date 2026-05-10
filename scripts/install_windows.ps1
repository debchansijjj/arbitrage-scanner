#requires -Version 5.1
<#
    install_windows.ps1
    -------------------
    Bootstraps Arbitrage Scanner on Windows:
      * creates a virtualenv in .venv\
      * upgrades pip / wheel / setuptools
      * installs the package (with optional `ml` extra for semantic matching)
      * copies .env.example to .env if missing
      * runs the test suite as a sanity check

    Usage from repo root:
        powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1
        powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 -WithML
        powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 -Python "C:\Python312\python.exe"
#>

[CmdletBinding()]
param(
    [string] $Python = "python",
    [switch] $WithML,
    [switch] $WithPostgres,
    [switch] $SkipTests
)

$ErrorActionPreference = "Stop"

# Resolve repo root = parent of this script's directory.
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
Write-Host "[install_windows] Working in $RepoRoot" -ForegroundColor Cyan

# 1. Verify Python ≥ 3.11
$versionLine = & $Python --version 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Could not run Python interpreter '$Python'. Install Python 3.11+ from https://www.python.org/downloads/."
}
Write-Host "[install_windows] $versionLine" -ForegroundColor Green
$matched = [regex]::Match($versionLine, "(\d+)\.(\d+)\.(\d+)")
if (-not $matched.Success) {
    throw "Unable to parse Python version: $versionLine"
}
$major = [int]$matched.Groups[1].Value
$minor = [int]$matched.Groups[2].Value
if ($major -lt 3 -or ($major -eq 3 -and $minor -lt 11)) {
    throw "Python 3.11+ required, got $versionLine"
}

# 2. Create venv
$venvPath = Join-Path $RepoRoot ".venv"
if (-not (Test-Path $venvPath)) {
    Write-Host "[install_windows] Creating virtualenv at $venvPath" -ForegroundColor Cyan
    & $Python -m venv $venvPath
}
$venvPython = Join-Path $venvPath "Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    throw "Virtualenv was not created correctly at $venvPath"
}

# 3. Upgrade tooling
Write-Host "[install_windows] Upgrading pip / wheel / setuptools" -ForegroundColor Cyan
& $venvPython -m pip install --upgrade pip wheel setuptools

# 4. Install the package
$extras = @()
if ($WithML)       { $extras += "ml" }
if ($WithPostgres) { $extras += "postgres" }
if (-not $SkipTests) { $extras += "dev" }
if ($extras.Count -eq 0) {
    Write-Host "[install_windows] pip install -e ." -ForegroundColor Cyan
    & $venvPython -m pip install -e "."
} else {
    $extraSpec = $extras -join ","
    Write-Host "[install_windows] pip install -e .[$extraSpec]" -ForegroundColor Cyan
    & $venvPython -m pip install -e ".[$extraSpec]"
}

# 5. Copy .env.example → .env if missing
$envFile = Join-Path $RepoRoot ".env"
$envExample = Join-Path $RepoRoot ".env.example"
if (-not (Test-Path $envFile) -and (Test-Path $envExample)) {
    Copy-Item $envExample $envFile
    Write-Host "[install_windows] Created .env from .env.example" -ForegroundColor Green
}

# 6. Smoke test
if (-not $SkipTests) {
    Write-Host "[install_windows] Running pytest" -ForegroundColor Cyan
    & $venvPython -m pytest -q
}

Write-Host ""
Write-Host "Done." -ForegroundColor Green
Write-Host "Activate the venv:    .\.venv\Scripts\Activate.ps1"
Write-Host "Launch the GUI:        arb-scanner"
Write-Host "Headless mode:         arb-headless"
Write-Host "FastAPI backend:       arb-backend"
