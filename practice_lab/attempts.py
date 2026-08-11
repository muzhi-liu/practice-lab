"""Attempts: every practice session is a fresh, preserved, SELF-CONTAINED
folder.

Layout:  <practice>/attempts/<NNN-YYYYMMDD-HHMMSS>/
             attempt.yml     - metadata for this session
             attempt.qmd     - working file containing the FULL problem
                               statement, inline images, attachment links,
                               starter code, and a marked TODO

Earlier attempts are never modified or deleted; re-practicing always creates
a new folder. Abandoning preserves everything and simply marks the attempt.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .paths import ensure_inside
from .schema import MISTAKE_CATEGORIES, dump_yaml, load_yaml

ATTEMPTS_DIRNAME = "attempts"
INDEPENDENCE_LEVELS = ["independent", "small-hint", "substantial-hints", "not-solved"]

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
DATA_SUFFIXES = {".csv", ".tsv", ".parquet", ".json", ".txt"}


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
            data["work_file"] = str(meta_path.parent / "attempt.qmd")
            out.append(data)
    return out


def open_attempt(practice_dir: Path) -> dict | None:
    """The newest attempt that is neither completed nor abandoned."""
    for a in reversed(list_attempts(practice_dir)):
        if not a.get("completed_at") and not a.get("abandoned_at"):
            return a
    return None


# ---------------------------------------------------------------------------
# Building the self-contained working document
# ---------------------------------------------------------------------------

def extract_problem_statement(practice_dir: Path, language: str) -> str | None:
    """Canonical prompt: prompt.md, else the '## Problem statement' section
    of the language page (backward compatibility with older practices)."""
    prompt = practice_dir / "prompt.md"
    if prompt.exists():
        text = prompt.read_text(encoding="utf-8").strip()
        if text:
            return text
    for candidate in (f"{language}.qmd", "python.qmd", "r.qmd"):
        page = practice_dir / candidate
        if not page.exists():
            continue
        text = page.read_text(encoding="utf-8")
        match = re.search(r"^## Problem statement\s*$(.*?)(?=^## |\Z)",
                          text, re.M | re.S)
        if match and match.group(1).strip():
            return match.group(1).strip()
    return None


def extract_starter_code(practice_dir: Path, language: str) -> str | None:
    """Starter code: starter.<ext> when present (newer practices)."""
    ext = "py" if language == "python" else "R"
    starter = practice_dir / f"starter.{ext}"
    if starter.exists():
        text = starter.read_text(encoding="utf-8").strip()
        if text:
            return text
    return None


def _attachment_sections(practice_dir: Path) -> str:
    """Inline images, document links, and a data-file list for data/."""
    data_dir = practice_dir / "data"
    if not data_dir.is_dir():
        return ""
    images, docs, datafiles = [], [], []
    for f in sorted(data_dir.iterdir()):
        if not f.is_file() or f.name.startswith("."):
            continue
        rel = f"../../data/{f.name}"      # attempt dir is two levels down
        suffix = f.suffix.lower()
        if suffix in IMAGE_SUFFIXES:
            images.append(f"![{f.name}]({rel})")
        elif suffix in DATA_SUFFIXES:
            datafiles.append(f"- [`{f.name}`]({rel})")
        else:
            docs.append(f"- [{f.name}]({rel})")
    parts = []
    if images:
        parts.append("### Attached images\n\n" + "\n\n".join(images))
    if docs:
        parts.append("### Attached documents\n\n" + "\n".join(docs))
    if datafiles:
        parts.append("### Available data files\n\n" + "\n".join(datafiles)
                     + "\n\n(Load them with a relative path, e.g. "
                     "`../../data/<name>` from this attempt folder.)")
    return ("\n\n".join(parts) + "\n") if parts else ""


def build_attempt_document(practice_dir: Path, practice_id: str, title: str,
                           language: str, attempt_id: str) -> str:
    """The complete attempt.qmd: question, assets, starter, TODO, scratch."""
    cell = "python" if language == "python" else "r"
    comment = "#"
    problem = extract_problem_statement(practice_dir, language)
    if problem is None:
        page = f"{language}.qmd" if (practice_dir / f"{language}.qmd").exists() \
            else "the practice folder"
        problem = (f"*(No stored problem statement was found for this "
                   f"practice - open `../../{page}` for the prompt.)*")
    starter = extract_starter_code(practice_dir, language)
    starter_block = ""
    if starter:
        starter_block = (f"\n## Starter code\n\n```{{{cell}}}\n{starter}\n```\n")
    attachments = _attachment_sections(practice_dir)
    attachments_block = f"\n{attachments}" if attachments else ""

    return f"""---
title: "{title} — attempt {attempt_id}"
execute:
  eval: false
---

<!-- Self-contained attempt created by Practice Lab. Hints and the official
     solution stay in ../../{language if (practice_dir / (language + '.qmd')).exists() else 'python'}.qmd (collapsed) - open them only when
     you choose to. -->

# {title}

*Attempt {attempt_id} · {language}*

## Problem

{problem}
{attachments_block}{starter_block}
## My attempt

```{{{cell}}}
{comment} TODO: start here


```

```{{{cell}}}
{comment} continue


```

```{{{cell}}}
{comment} scratch space


```

## Session notes

*(observations while working - the Finish form asks for the summary)*
"""


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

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
        build_attempt_document(practice_dir, practice_id, title, language,
                               attempt_id), encoding="utf-8")

    meta = {
        "attempt_id": attempt_id,
        "practice_id": practice_id,
        "language": language,
        "started_at": now.isoformat(timespec="seconds"),
        "completed_at": None,
        "abandoned_at": None,
        "abandon_reason": "",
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


def elapsed_minutes(meta: dict, now: dt.datetime | None = None) -> int:
    """Server-side elapsed time since started_at, in whole minutes (>= 1)."""
    try:
        started = dt.datetime.fromisoformat(str(meta.get("started_at")))
    except (TypeError, ValueError):
        return 1
    delta = (now or dt.datetime.now()) - started
    return max(1, round(delta.total_seconds() / 60))


def abandon_attempt(content_root: Path, practice_dir: Path, attempt_dir: str,
                    reason: str = "", now: dt.datetime | None = None) -> dict:
    """Mark an open attempt abandoned. Preserves everything; no review is
    recorded and nothing is rescheduled."""
    practice_dir = ensure_inside(content_root, practice_dir)
    path, meta = find_attempt(practice_dir, attempt_dir)
    ensure_inside(content_root, path)
    if meta.get("completed_at"):
        raise ValueError("This attempt is already completed - it cannot be abandoned.")
    if meta.get("abandoned_at"):
        return meta  # idempotent
    meta["abandoned_at"] = (now or dt.datetime.now()).isoformat(timespec="seconds")
    meta["abandon_reason"] = reason.strip()
    dump_yaml(meta, path / "attempt.yml")
    return meta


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
    if meta.get("abandoned_at"):
        raise ValueError(f"Attempt {attempt_dir} was abandoned; "
                         "start a new attempt to practice again.")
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
