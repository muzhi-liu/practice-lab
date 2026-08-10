"""Catalog: everything the dashboard and CLI need to know about practices.

A "practice ref" dict combines, per practice: metadata.yml, its schedule
entry from progress.yml, and a summary of its attempts/ folder. Practices
can live in either content root; each ref carries `root` ("demo"/"private")
and `dir` so every other service can find it again safely.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter
from pathlib import Path

from .attempts import list_attempts
from .config import Config, ContentRoot
from .reviewing import load_progress
from .schema import iso, load_yaml, validate_metadata

PAGE_FILES = {"concepts": "concepts.qmd", "python": "python.qmd",
              "r": "r.qmd", "sql": "sql.qmd"}


def load_root_practices(root: ContentRoot) -> list[dict]:
    """All practices in one root, each as a self-describing ref dict."""
    refs: list[dict] = []
    if not root.practices_dir.exists():
        return refs
    progress = load_progress(root).get("practices", {})
    for meta_path in sorted(root.practices_dir.glob("*/metadata.yml")):
        directory = meta_path.parent
        meta = load_yaml(meta_path)
        if not isinstance(meta, dict):
            continue
        problems = validate_metadata(meta, directory)
        attempts = list_attempts(directory)
        entry = progress.get(meta.get("id"), {})
        completed = [a for a in attempts if a.get("completed_at")]
        last = completed[-1] if completed else None
        refs.append({
            "root": root.key,
            "root_label": root.label,
            "dir": directory.name,
            "path": str(directory),
            "id": meta.get("id"),
            "title": meta.get("title"),
            "topics": meta.get("topics", []),
            "languages": [l for l in meta.get("languages", []) if l in ("python", "r", "sql", "conceptual")],
            "difficulty": meta.get("difficulty"),
            "estimated_minutes": meta.get("estimated_minutes"),
            "status": entry.get("status") or meta.get("status"),
            "confidence": (last or {}).get("confidence") or meta.get("confidence"),
            "date_created": iso(meta.get("date_created")),
            "problems": problems,
            "pages": {n: f for n, f in PAGE_FILES.items() if (directory / f).exists()},
            "next_review": iso(entry.get("next_review")),
            "last_reviewed": iso(entry.get("last_reviewed")),
            "interval_days": entry.get("interval_days", 0),
            "attempt_count": len(attempts),
            "open_attempt": next((a for a in reversed(attempts)
                                  if not a.get("completed_at")), None),
            "last_attempt": attempts[-1] if attempts else None,
            "last_mistake": (last or {}).get("mistake") or None,
            "mistake_categories": sorted({c for a in completed
                                          for c in a.get("mistake_categories", [])}),
        })
    return refs


def load_all(config: Config) -> list[dict]:
    """Practices from every configured root, private root first."""
    out: list[dict] = []
    for root in config.roots:
        out.extend(load_root_practices(root))
    return out


def find(config: Config, root_key: str, dir_name: str) -> dict:
    root = config.root(root_key)
    for ref in load_root_practices(root):
        if ref["dir"] == dir_name:
            return ref
    raise KeyError(f"No practice '{dir_name}' in root '{root_key}'")


def apply_filters(refs: list[dict], *, topic: str = "", language: str = "",
                  difficulty: str = "", status: str = "", confidence: str = "",
                  mistake: str = "", due: str = "", query: str = "") -> list[dict]:
    """Filter refs; every argument is optional and matched conjunctively."""
    today = dt.date.today().isoformat()
    q = query.strip().lower()

    def keep(r: dict) -> bool:
        if topic and topic not in r["topics"]:
            return False
        if language and language not in r["languages"]:
            return False
        if difficulty and str(r["difficulty"]) != difficulty:
            return False
        if status and r["status"] != status:
            return False
        if confidence and str(r["confidence"]) != confidence:
            return False
        if mistake and mistake not in r["mistake_categories"]:
            return False
        if due == "due" and not (r["next_review"] and r["next_review"] <= today):
            return False
        if due == "never" and r["attempt_count"] > 0:
            return False
        if q and q not in " ".join(
                [r["title"] or "", r["id"] or "", " ".join(r["topics"]),
                 r["last_mistake"] or ""]).lower():
            return False
        return True

    return [r for r in refs if keep(r)]


def dashboard_stats(refs: list[dict]) -> dict:
    """Aggregates for the dashboard header and panels."""
    today = dt.date.today()
    week_ago = (today - dt.timedelta(days=7)).isoformat()
    today_iso = today.isoformat()

    due = [r for r in refs if r["next_review"] and r["next_review"] <= today_iso]
    in_progress = [r for r in refs if r["open_attempt"]]
    completed_this_week = sum(
        1 for r in refs for a in _completed(r) if (a.get("completed_at") or "") >= week_ago)
    recent = sorted((r for r in refs if r["last_reviewed"]),
                    key=lambda r: r["last_reviewed"], reverse=True)[:5]
    low_conf = sorted((r for r in refs if r["attempt_count"] > 0 or r["status"] != "new"),
                      key=lambda r: r["confidence"] or 3)[:5]
    mistake_counts = Counter(c for r in refs for c in r["mistake_categories"])
    return {
        "total": len(refs),
        "due": due,
        "in_progress": in_progress,
        "completed_this_week": completed_this_week,
        "recent": recent,
        "low_confidence": low_conf,
        "mistake_counts": mistake_counts.most_common(8),
        "topics": sorted({t for r in refs for t in r["topics"]}),
        "languages": sorted({l for r in refs for l in r["languages"]}),
        "statuses": sorted({r["status"] for r in refs if r["status"]}),
    }


def _completed(ref: dict) -> list[dict]:
    directory = Path(ref["path"])
    return [a for a in list_attempts(directory) if a.get("completed_at")]
