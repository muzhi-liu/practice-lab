"""Compatibility layer for the legacy tools/ scripts.

The real logic now lives in the practice_lab package (shared by the CLI and
the web app). This module re-exports the same names the tools always used,
so `python tools/<script>.py` keeps working unchanged.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Make the repo root importable when scripts run without `pip install -e .`
_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from practice_lab.config import load_config  # noqa: E402
from practice_lab.schema import (  # noqa: E402,F401
    ALLOWED_CONFIDENCE, ALLOWED_DIFFICULTY, ALLOWED_LANGUAGES, ALLOWED_STATUS,
    REQUIRED_FIELDS, iso, validate_metadata,
)
from practice_lab import reviewing as _reviewing  # noqa: E402

CONFIG = load_config(_REPO)
DEMO_ROOT = CONFIG.demo_root

REPO_ROOT = _REPO
PRACTICES_DIR = DEMO_ROOT.practices_dir
PROGRESS_FILE = DEMO_ROOT.progress_file
TEMPLATES_DIR = REPO_ROOT / "templates"
DATA_OUT_DIR = REPO_ROOT / "assets" / "data"


def load_yaml(path: Path):
    from practice_lab.schema import load_yaml as _ly
    try:
        return _ly(path)
    except FileNotFoundError as exc:
        sys.exit(str(exc))


def load_all_practices() -> list[tuple[Path, dict]]:
    """(directory, metadata) for every DEMO-root practice, sorted by id.

    Deliberately demo-only: the public build pipeline (validate_metadata,
    build_dashboard, the Quarto render) must never read the private root.
    """
    results = []
    if not PRACTICES_DIR.exists():
        sys.exit(f"practices/ directory not found under {REPO_ROOT}")
    for meta_path in sorted(PRACTICES_DIR.glob("*/metadata.yml")):
        meta = load_yaml(meta_path)
        if not isinstance(meta, dict):
            sys.exit(f"{meta_path} must contain a YAML mapping")
        results.append((meta_path.parent, meta))
    return results


def load_progress() -> dict:
    return _reviewing.load_progress(DEMO_ROOT)


def save_progress(data: dict) -> None:
    _reviewing.save_progress(DEMO_ROOT, data)
