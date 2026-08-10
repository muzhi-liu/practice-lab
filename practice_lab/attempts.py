"""Attempts: every practice session is a fresh, preserved folder.

Layout:  <practice>/attempts/<NNN-YYYYMMDD-HHMMSS>/
             attempt.yml     - metadata for this session
             attempt.qmd     - a clean working file for the chosen language
                               (or attempt.R / attempt.py, matching template)

Earlier attempts are never modified or deleted; re-practicing always creates
a new folder.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from .paths import UnsafePathError, ensure_inside
from .schema import MISTAKE_CATEGORIES, dump_yaml, load_yaml

ATTEMPTS_DIRNAME = "attempts"
INDEPENDENCE_LEVELS = ["independent", "small-hint", "substantial-hints", "not-solved"]


def attempts_dir(practice_dir: Path) -> Path:
    return practice_dir / ATTEMPTS_DIRNAME


def list_attempts(practice_dir: Path) -> list[dict]:
    """All attempts for a practice, oldest first."""
    root = attempts_dir(practice_dir)
    if not root.exists():
        return []
    out = []
    for meta_path in sorted(root.glob("*/attempt.yml")):
        data = load_yaml(meta_path)
        if isinstance(data, dict):
            data["attempt_dir"] = meta_path.parent.name
            data["attempt_path"] = str(meta_path.parent)
            out.append(data)
    return out


def _starter_body(practice_id: str, title: str, language: str, attempt_id: str) -> str:
    cell = "python" if language == "python" else "r"
    comment = "#"
    return f"""---
title: "{title} — attempt {attempt_id}"
execute:
  eval: false
---

<!-- Fresh attempt created by Practice Lab. The canonical prompt lives in
     ../../{'python' if language == 'python' else 'r'}.qmd (problem statement,
     hints, and the collapsed official solution). Data/assets: ../../data/ -->

## My attempt

Work top-to-bottom. Run cells with Ctrl+Shift+Enter.

```{{{cell}}}
{comment} TODO: start here


```

```{{{cell}}}
{comment} more space


```

```{{{cell}}}
{comment} scratch


```

## Session notes

*(what worked, what did not — the Finish form asks for the summary)*
"""


def create_attempt(content_root: Path, practice_dir: Path, practice_id: str,
                   title: str, language: str,
                   now: dt.datetime | None = None) -> dict:
    """Create a fresh attempt folder + working file; never touches old ones."""
    if language not in ("python", "r"):
        raise ValueError(f"language must be 'python' or 'r', got {language!r}")
    practice_dir = ensure_inside(content_root, practice_dir)
    now = now or dt.datetime.now()
    existing = list_attempts(practice_dir)
    seq = len(existing) + 1
    attempt_id = f"{seq:03d}-{now.strftime('%Y%m%d-%H%M%S')}"
    directory = attempts_dir(practice_dir) / attempt_id
    if directory.exists():  # same-second re-click; bump the sequence
        attempt_id = f"{seq + 1:03d}-{now.strftime('%Y%m%d-%H%M%S')}"
        directory = attempts_dir(practice_dir) / attempt_id
    directory.mkdir(parents=True)

    work_file = directory / "attempt.qmd"
    work_file.write_text(
        _starter_body(practice_id, title, language, attempt_id), encoding="utf-8")

    meta = {
        "attempt_id": attempt_id,
        "practice_id": practice_id,
        "language": language,
        "started_at": now.isoformat(timespec="seconds"),
        "completed_at": None,
        "time_spent_minutes": None,
        "solved_independently": None,   # one of INDEPENDENCE_LEVELS
        "hints_used": 0,
        "rating": None,
        "confidence": None,
        "mistake_categories": [],
        "mistake": "",
        "lesson": "",
        "notes": "",
        "solution_opened": False,
        "next_review": None,
    }
    dump_yaml(meta, directory / "attempt.yml")
    return {**meta, "attempt_dir": attempt_id, "attempt_path": str(directory),
            "work_file": str(work_file)}


def find_attempt(practice_dir: Path, attempt_dir: str) -> tuple[Path, dict]:
    path = attempts_dir(practice_dir) / attempt_dir
    meta_path = path / "attempt.yml"
    if not meta_path.exists():
        raise FileNotFoundError(f"No attempt '{attempt_dir}' under {practice_dir}")
    return path, load_yaml(meta_path)


def finish_attempt(content_root: Path, practice_dir: Path, attempt_dir: str, *,
                   rating: str, solved_independently: str, hints_used: int,
                   confidence: int, time_spent_minutes: int,
                   mistake_categories: list[str], mistake: str, lesson: str,
                   notes: str = "", solution_opened: bool = False,
                   next_review: str | None = None,
                   now: dt.datetime | None = None) -> dict:
    """Record the Finish Session form onto the attempt's metadata."""
    practice_dir = ensure_inside(content_root, practice_dir)
    if solved_independently not in INDEPENDENCE_LEVELS:
        raise ValueError(f"solved_independently must be one of {INDEPENDENCE_LEVELS}")
    if not (1 <= int(confidence) <= 5):
        raise ValueError("confidence must be 1-5")
    bad = [c for c in mistake_categories if c not in MISTAKE_CATEGORIES]
    if bad:
        raise ValueError(f"unknown mistake categories {bad}; allowed: {MISTAKE_CATEGORIES}")

    path, meta = find_attempt(practice_dir, attempt_dir)
    ensure_inside(content_root, path)
    if meta.get("completed_at"):
        raise ValueError(f"Attempt {attempt_dir} is already completed; "
                         "start a new attempt instead of editing history.")
    meta.update({
        "completed_at": (now or dt.datetime.now()).isoformat(timespec="seconds"),
        "time_spent_minutes": int(time_spent_minutes),
        "solved_independently": solved_independently,
        "hints_used": int(hints_used),
        "rating": rating,
        "confidence": int(confidence),
        "mistake_categories": mistake_categories,
        "mistake": mistake.strip(),
        "lesson": lesson.strip(),
        "notes": notes.strip(),
        "solution_opened": bool(solution_opened),
        "next_review": next_review,
    })
    dump_yaml(meta, path / "attempt.yml")
    return meta
