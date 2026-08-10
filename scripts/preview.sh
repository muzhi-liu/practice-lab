#!/usr/bin/env bash
# Live-preview the site (Mac/Linux): bash scripts/preview.sh
set -euo pipefail
cd "$(dirname "$0")/.."
./.venv/bin/python tools/build_dashboard.py
quarto preview
