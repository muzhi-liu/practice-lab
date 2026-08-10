"""Spaced-review arithmetic and progress-file access.

The schedule (documented on the Review Queue page and unchanged from the
original CLI): again -> 1 day; hard -> 3 days; good -> max(7, 2x previous);
easy -> max(21, 2x previous); capped at 90 days.
"""
from __future__ import annotations

import datetime as dt

from .config import ContentRoot
from .schema import dump_yaml, iso, load_yaml

RATING_RULES = {"again": 1, "hard": 3, "good": 7, "easy": 21}
GROWTH_FACTOR = 2
MAX_INTERVAL_DAYS = 90
RATING_TO_STATUS = {"again": "learning", "hard": "learning",
                    "good": "review", "easy": "mastered"}


def load_progress(root: ContentRoot) -> dict:
    if not root.progress_file.exists():
        return {"practices": {}}
    data = load_yaml(root.progress_file)
    if not isinstance(data, dict) or "practices" not in data:
        raise ValueError(
            f"{root.progress_file} must be a mapping with a top-level "
            "'practices' key.")
    return data


def save_progress(root: ContentRoot, data: dict) -> None:
    dump_yaml(data, root.progress_file)


def next_interval(rating: str, previous_days: int) -> int:
    """The entire scheduling algorithm, in four lines."""
    base = RATING_RULES[rating]
    if rating in ("good", "easy"):
        return min(max(base, previous_days * GROWTH_FACTOR), MAX_INTERVAL_DAYS)
    return base


def record_review(root: ContentRoot, practice_id: str, rating: str,
                  today: dt.date | None = None) -> dict:
    """Apply a rating to a practice's schedule; returns the updated entry."""
    if rating not in RATING_RULES:
        raise ValueError(f"rating must be one of {sorted(RATING_RULES)}, got {rating!r}")
    today = today or dt.date.today()
    progress = load_progress(root)
    entry = progress["practices"].setdefault(
        practice_id, {"status": "new", "interval_days": 0, "last_reviewed": None,
                      "next_review": None, "history": []})
    interval = next_interval(rating, int(entry.get("interval_days") or 0))
    entry["interval_days"] = interval
    entry["last_reviewed"] = today.isoformat()
    entry["next_review"] = (today + dt.timedelta(days=interval)).isoformat()
    entry["status"] = RATING_TO_STATUS[rating]
    entry.setdefault("history", []).append(
        {"date": today.isoformat(), "rating": rating})
    save_progress(root, progress)
    return entry


def snooze(root: ContentRoot, practice_id: str,
           today: dt.date | None = None) -> dict:
    """Push a due practice to tomorrow WITHOUT counting a review.

    Unlike `record_review`, snoozing changes only next_review: no history
    entry, no interval growth, no status change. Use it for "not today",
    not for "done".
    """
    today = today or dt.date.today()
    progress = load_progress(root)
    entry = progress["practices"].setdefault(
        practice_id, {"status": "new", "interval_days": 0, "last_reviewed": None,
                      "next_review": None, "history": []})
    entry["next_review"] = (today + dt.timedelta(days=1)).isoformat()
    save_progress(root, progress)
    return entry


def due_entries(root: ContentRoot, today: dt.date | None = None) -> list[dict]:
    """Entries whose next_review is today or earlier."""
    today_iso = (today or dt.date.today()).isoformat()
    out = []
    for pid, entry in load_progress(root).get("practices", {}).items():
        nxt = iso(entry.get("next_review"))
        if nxt and nxt <= today_iso:
            out.append({"id": pid, **entry, "next_review": nxt})
    return sorted(out, key=lambda e: e["next_review"])
