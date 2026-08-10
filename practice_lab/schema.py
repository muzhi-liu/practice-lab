"""The metadata.yml schema - single source of truth.

tools/practice_lib.py re-exports from here so the legacy CLI scripts, the
web app, and the tests can never disagree about what valid metadata means.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

import yaml

ALLOWED_STATUS = ["new", "learning", "review", "mastered"]
ALLOWED_LANGUAGES = ["python", "r", "sql", "conceptual"]
ALLOWED_DIFFICULTY = [1, 2, 3, 4, 5]
ALLOWED_CONFIDENCE = [1, 2, 3, 4, 5]

# Mistake taxonomy used by the finish-session form and dashboard rollups.
MISTAKE_CATEGORIES = [
    "misread-problem", "syntax", "wrong-api", "off-by-one", "data-types",
    "missing-values", "join-logic", "leakage", "wrong-metric",
    "performance", "untested-assumption", "other",
]

REQUIRED_FIELDS = [
    "id", "title", "date_created", "date_updated", "topics", "languages",
    "difficulty", "estimated_minutes", "status", "confidence",
    "last_reviewed", "next_review", "source", "prerequisites",
    "related_practices",
]

ID_PATTERN = re.compile(r"^[a-z]+-\d{3}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_date_or_null(value: Any) -> bool:
    if value is None or isinstance(value, dt.date):
        return True
    return isinstance(value, str) and bool(DATE_PATTERN.match(value))


def iso(value: Any) -> str | None:
    """Normalize YAML dates (which may parse as datetime.date) to ISO strings."""
    if value is None:
        return None
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value)


def load_yaml(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Expected file not found: {path}")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def dump_yaml(data: Any, path: Path) -> None:
    """Write YAML atomically so a crash cannot corrupt the file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True)
    tmp.replace(path)


def validate_metadata(meta: dict, directory: Path | None = None) -> list[str]:
    """Return a list of human-readable problems (empty list = valid)."""
    problems: list[str] = []
    for field in REQUIRED_FIELDS:
        if field not in meta:
            problems.append(f"missing required field '{field}'")
    if problems:
        return problems

    if not isinstance(meta["id"], str) or not ID_PATTERN.match(meta["id"]):
        problems.append(
            f"id '{meta['id']}' must look like 'stat-001' "
            "(lowercase prefix, dash, three digits)")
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
                    f"languages lists '{lang}' but {directory.name}/{page} does not exist")
    return problems
