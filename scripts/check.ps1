# Run every automated check. Run from the repository root: .\scripts\check.ps1
# Add -NoRender to skip the (slower) full Quarto render.
param([switch]$NoRender)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

if (-not (Test-Path ".venv")) { throw "Run .\scripts\setup.ps1 first." }
$py = ".\.venv\Scripts\python.exe"
if ($NoRender) { & $py tools\check_all.py --no-render } else { & $py tools\check_all.py }
exit $LASTEXITCODE
