"""Shared helpers for the Coding Practice Lab tools.

This module owns two things every tool needs:

1. The metadata schema (allowed fields and values) for ``metadata.yml``.
2. Safe loading of practices and the progress file, always relative to the
   repository root so the tools work from any current working directory.

Keep this file small: it is the single source of truth for what "valid
metadata" means, so the validator, generator, review CLI, and dashboard
builder can never disagree.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - guidance for a fresh machine
    sys.exit(
        "The 'pyyaml' package is missing.\n"
        "Activate the virtual environment and install dependencies first:\n"
        "  .venv\\Scripts\\Activate.ps1   (Windows)\n"
        "  source .venv/bin/activate      (Mac)\n"
        "  pip install -r requirements.txt"
    )

# --- repository layout -------------------------------------------------------

# tools/ lives directly under the repo root, so root is one level up.
REPO_ROOT = Path(__file__).resolve().parent.parent
PRACTICES_DIR = REPO_ROOT / "practices"
PROGRESS_FILE = REPO_ROOT / "progress" / "progress.yml"
TEMPLATES_DIR = REPO_ROOT / "templates"
DATA_OUT_DIR = REPO_ROOT / "assets" / "data"

# --- metadata schema ---------------------------------------------------------

ALLOWED_STATUS = ["new", "learning", "review", "mastered"]
ALLOWED_LANGUAGES = ["python", "r", "sql", "conceptual"]
ALLOWED_DIFFICULTY = [1, 2, 3, 4, 5]
ALLOWED_CONFIDENCE = [1, 2, 3, 4, 5]

REQUIRED_FIELDS = [
    "id", "title", "date_created", "date_updated", "topics", "languages",
    "difficulty", "estimated_minutes", "status", "confidence",
    "last_reviewed", "next_review", "source", "prerequisites",
    "related_practices",
]

ID_PATTERN = re.compile(r"^[a-z]+-\d{3}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_date_or_null(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, dt.date):
        return True
    return isinstance(value, str) and bool(DATE_PATTERN.match(value))


def validate_metadata(meta: dict, directory: Path | None = None) -> list[str]:
    """Return a list of human-readable problems (empty list = valid).

    ``directory`` is the practice folder; when given, we also check that the
    pages promised by ``languages`` actually exist on disk.
    """
    problems: list[str] = []

    for field in REQUIRED_FIELDS:
        if field not in meta:
            problems.append(f"missing required field '{field}'")
    if problems:  # missing fields make later checks noisy; stop here
        return problems

    if not isinstance(meta["id"], str) or not ID_PATTERN.match(meta["id"]):
        problems.append(
            f"id '{meta['id']}' must look like 'stat-001' "
            "(lowercase prefix, dash, three digits)"
        )
    if not str(meta["title"]).strip():
        problems.append("title must not be empty")

    for field in ("date_created", "date_updated"):
        if not _is_date_or_null(meta[field]) or meta[field] is None:
            problems.append(f"{field} must be a YYYY-MM-DD date, got {meta[field]!r}")
    for field in ("last_reviewed", "next_review"):
        if not _is_date_or_null(meta[field]):
            problems.append(f"{field} must be a YYYY-MM-DD date or null, got {meta[field]!r}")

    if not isinstance(meta["topics"], list) or not meta["topics"]:
        problems.append("topics must be a non-empty list, e.g. [machine-learning, joins]")
    if not isinstance(meta["languages"], list) or not meta["languages"]:
        problems.append(f"languages must be a non-empty list from {ALLOWED_LANGUAGES}")
    else:
        for lang in meta["languages"]:
            if lang not in ALLOWED_LANGUAGES:
                problems.append(f"language '{lang}' not in {ALLOWED_LANGUAGES}")

    if meta["difficulty"] not in ALLOWED_DIFFICULTY:
        problems.append(f"difficulty must be one of {ALLOWED_DIFFICULTY}, got {meta['difficulty']!r}")
    if meta["confidence"] not in ALLOWED_CONFIDENCE:
        problems.append(f"confidence must be one of {ALLOWED_CONFIDENCE}, got {meta['confidence']!r}")
    if meta["status"] not in ALLOWED_STATUS:
        problems.append(f"status must be one of {ALLOWED_STATUS}, got {meta['status']!r}")
    if not isinstance(meta["estimated_minutes"], int) or meta["estimated_minutes"] <= 0:
        problems.append(f"estimated_minutes must be a positive integer, got {meta['estimated_minutes']!r}")

    for field in ("prerequisites", "related_practices"):
        if not isinstance(meta[field], list):
            problems.append(f"{field} must be a list (use [] when empty)")

    if directory is not None:
        for lang in meta.get("languages", []):
            page = {"python": "python.qmd", "r": "r.qmd", "sql": "sql.qmd",
                    "conceptual": "concepts.qmd"}.get(lang)
            if page and not (directory / page).exists():
                problems.append(
                    f"languages lists '{lang}' but {directory.name}/{page} does not exist"
                )
    return problems


# --- loading -----------------------------------------------------------------

def load_yaml(path: Path) -> Any:
    """Load a YAML file with a clear error message on failure."""
    if not path.exists():
        sys.exit(f"Expected file not found: {path}\n(Are you running from a full clone of the repository?)")
    try:
        with open(path, encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        sys.exit(f"{path} is not valid YAML:\n{exc}")


def load_all_practices() -> list[tuple[Path, dict]]:
    """Return (directory, metadata) for every practice, sorted by id."""
    results = []
    if not PRACTICES_DIR.exists():
        sys.exit(f"practices/ directory not found under {REPO_ROOT}")
    for meta_path in sorted(PRACTICES_DIR.glob("*/metadata.yml")):
        meta = load_yaml(meta_path)
        if not isinstance(meta, dict):
            sys.exit(f"{meta_path} must contain a YAML mapping, got {type(meta).__name__}")
        results.append((meta_path.parent, meta))
    return results


def load_progress() -> dict:
    """Load progress/progress.yml, returning an empty structure if absent."""
    if not PROGRESS_FILE.exists():
        return {"practices": {}}
    data = load_yaml(PROGRESS_FILE)
    if not isinstance(data, dict) or "practices" not in data:
        sys.exit(
            f"{PROGRESS_FILE} must be a mapping with a top-level 'practices' key.\n"
            "See progress/progress.yml in the repository for the expected shape."
        )
    return data


def save_progress(data: dict) -> None:
    """Write progress atomically so a crash cannot corrupt the file."""
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PROGRESS_FILE.with_suffix(".yml.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True)
    tmp.replace(PROGRESS_FILE)


def iso(value: Any) -> str | None:
    """Normalize YAML dates (which may parse as datetime.date) to ISO strings."""
    if value is None:
        return None
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value)
