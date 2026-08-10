# One-time setup for the Coding Practice Lab (Windows PowerShell).
# Run from the repository root:  .\scripts\setup.ps1
# Creates .venv, installs Python dependencies, and reports on Quarto and R.

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

Write-Host "== 1/4 Python virtual environment ==" -ForegroundColor Cyan
if (-not (Test-Path ".venv")) {
    # Prefer the python launcher; fall back to python on PATH, then uv.
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv }
    elseif (Get-Command python -ErrorAction SilentlyContinue) { python -m venv .venv }
    elseif (Get-Command uv -ErrorAction SilentlyContinue) { uv venv --seed .venv }
    else { throw "No Python found. Install Python 3.11+ from python.org, then re-run." }
}
& .\.venv\Scripts\python.exe -m pip install --quiet --upgrade pip
& .\.venv\Scripts\python.exe -m pip install --quiet -r requirements.txt
& .\.venv\Scripts\python.exe -m pip install --quiet -e .
Write-Host "   .venv ready. Activate with: .\.venv\Scripts\Activate.ps1"
Write-Host "   Launch the app with: .\.venv\Scripts\practice-lab.exe start"

Write-Host "== 2/4 Quarto ==" -ForegroundColor Cyan
if (Get-Command quarto -ErrorAction SilentlyContinue) {
    Write-Host "   quarto $(quarto --version) found."
} else {
    Write-Host "   Quarto NOT found. Install it with:" -ForegroundColor Yellow
    Write-Host "     winget install Posit.Quarto"
    Write-Host "   then open a NEW terminal and re-run this script."
}

Write-Host "== 3/4 R packages ==" -ForegroundColor Cyan
$rscript = Get-Command Rscript -ErrorAction SilentlyContinue
if (-not $rscript) {
    $candidate = Get-ChildItem "C:\Program Files\R\R-*\bin\Rscript.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if ($candidate) { $rscript = $candidate.FullName }
}
if ($rscript) {
    & $rscript -e "pkgs <- c('dplyr','readr','tidyr','lubridate','ranger','pROC','xgboost','testthat','yaml','knitr'); missing <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly=TRUE)]; if (length(missing)) { cat('Installing:', paste(missing, collapse=', '), '\n'); install.packages(missing, repos='https://cloud.r-project.org') } else cat('All R packages present.\n')"
} else {
    Write-Host "   R not found - the R half of the lab is optional but recommended." -ForegroundColor Yellow
    Write-Host "   Install R from https://cran.r-project.org, then re-run this script."
}

Write-Host "== 4/4 Dashboard data ==" -ForegroundColor Cyan
& .\.venv\Scripts\python.exe tools\build_dashboard.py

Write-Host "`nSetup complete. Next steps:" -ForegroundColor Green
Write-Host "  .\scripts\preview.ps1   # live preview of the site"
Write-Host "  .\scripts\check.ps1     # run all automated checks"
