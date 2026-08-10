#!/usr/bin/env bash
# One-time setup (Mac/Linux). Run from the repository root: bash scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== 1/4 Python virtual environment =="
if [ ! -d .venv ]; then python3 -m venv .venv; fi
./.venv/bin/python -m pip install --quiet --upgrade pip
./.venv/bin/python -m pip install --quiet -r requirements.txt
echo "   .venv ready. Activate with: source .venv/bin/activate"

echo "== 2/4 Quarto =="
if command -v quarto >/dev/null; then
  echo "   quarto $(quarto --version) found."
else
  echo "   Quarto NOT found. Install from https://quarto.org/docs/get-started/ (or: brew install --cask quarto)"
fi

echo "== 3/4 R packages =="
if command -v Rscript >/dev/null; then
  Rscript -e "pkgs <- c('dplyr','readr','tidyr','lubridate','ranger','pROC','xgboost','testthat','yaml','knitr'); missing <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly=TRUE)]; if (length(missing)) install.packages(missing, repos='https://cloud.r-project.org') else cat('All R packages present.\n')"
else
  echo "   R not found - optional but recommended (https://cran.r-project.org)."
fi

echo "== 4/4 Dashboard data =="
./.venv/bin/python tools/build_dashboard.py

echo
echo "Setup complete. Next: bash scripts/preview.sh (or ./.venv/bin/python tools/check_all.py)"
