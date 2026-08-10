# Live-preview the site. Run from the repository root: .\scripts\preview.ps1
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

if (-not (Test-Path ".venv")) { throw "Run .\scripts\setup.ps1 first." }
& .\.venv\Scripts\python.exe tools\build_dashboard.py
if (-not (Get-Command quarto -ErrorAction SilentlyContinue)) {
    throw "Quarto not found. Install with: winget install Posit.Quarto (then open a new terminal)."
}
quarto preview
