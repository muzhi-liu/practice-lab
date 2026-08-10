"""Catalog: everything the dashboard, review queue, and CLI need to know.

A "practice ref" dict combines, per practice: metadata.yml, its schedule
entry from progress.yml, and a summary of its attempts/ folder — plus a
search blob (prompt text, mistakes, lessons, notes) and a COMPUTED status.

Computed status rules (documented in the How to Use page):
    archived: true in metadata            -> archived
    status_override in metadata           -> that value, verbatim
    no completed attempts (and no CLI
      review history)                     -> new
    latest completed attempt rated
      again/hard or not solved            -> learning
    last 2+ completed attempts all rated
      good/easy, solved independently,
      confidence >= 4, interval >= 21d    -> mastered
    otherwise (completed at least once)   -> review
"""
from __future__ import annotations

import datetime as dt
import random
from collections import Counter
from pathlib import Path

from .attempts import list_attempts, open_attempt
from .config import Config, ContentRoot
from .reviewing import load_progress
from .schema import iso, load_yaml, validate_metadata

PAGE_FILES = {"concepts": "concepts.qmd", "python": "python.qmd",
              "r": "r.qmd", "sql": "sql.qmd"}


def derive_status(meta: dict, entry: dict, completed: list[dict]) -> str:
    if meta.get("archived") is True:
        return "archived"
    override = meta.get("status_override")
    if isinstance(override, str) and override.strip():
        return override.strip()
    if not completed:
        # Backward compatibility: CLI-only reviews (no attempt folders) keep
        # their recorded status; otherwise the practice is simply new.
        if entry.get("history"):
            return entry.get("status") or meta.get("status") or "new"
        return "new"
    last = completed[-1]
    if last.get("rating") in ("again", "hard") or \
            last.get("solved_independently") == "not-solved":
        return "learning"
    recent = completed[-2:]
    if (len(recent) >= 2
            and all(a.get("rating") in ("good", "easy") for a in recent)
            and all(a.get("solved_independently") == "independent" for a in recent)
            and all((a.get("confidence") or 0) >= 4 for a in recent)
            and int(entry.get("interval_days") or 0) >= 21):
        return "mastered"
    return "review"


def _search_blob(directory: Path, meta: dict, attempts: list[dict]) -> str:
    parts = [str(meta.get("title") or ""), str(meta.get("id") or ""),
             " ".join(meta.get("topics", [])), str(meta.get("source") or "")]
    prompt = directory / "prompt.md"
    if prompt.exists():
        parts.append(prompt.read_text(encoding="utf-8", errors="ignore"))
    else:
        for page in ("python.qmd", "r.qmd"):
            p = directory / page
            if p.exists():
                parts.append(p.read_text(encoding="utf-8", errors="ignore")[:4000])
                break
    for a in attempts:
        parts.extend([str(a.get("mistake") or ""), str(a.get("lesson") or ""),
                      str(a.get("notes") or ""),
                      " ".join(a.get("mistake_categories", []))])
    return " ".join(parts).lower()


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
            "languages": [l for l in meta.get("languages", [])
                          if l in ("python", "r", "sql", "conceptual")],
            "difficulty": meta.get("difficulty"),
            "estimated_minutes": meta.get("estimated_minutes"),
            "status": derive_status(meta, entry, completed),
            "archived": meta.get("archived") is True,
            "inbox": "inbox" in meta.get("topics", []),
            "confidence": (last or {}).get("confidence") or meta.get("confidence"),
            "date_created": iso(meta.get("date_created")),
            "problems": problems,
            "pages": {n: f for n, f in PAGE_FILES.items()
                      if (directory / f).exists()},
            "next_review": iso(entry.get("next_review")),
            "last_reviewed": iso(entry.get("last_reviewed")),
            "interval_days": entry.get("interval_days", 0),
            "attempt_count": len(attempts),
            "completed_count": len(completed),
            "open_attempt": open_attempt(directory),
            "last_attempt": attempts[-1] if attempts else None,
            "last_completed": last,
            "last_mistake": (last or {}).get("mistake") or None,
            "mistake_categories": sorted({c for a in completed
                                          for c in a.get("mistake_categories", [])}),
            "hints_total": sum(int(a.get("hints_used") or 0) for a in completed),
            "search_blob": _search_blob(directory, meta, attempts),
        })
    return refs


def load_all(config: Config, include_demo: bool | None = None) -> list[dict]:
    """Practices from every configured root, private root first.

    Demo practices are included per config.show_demo unless overridden -
    but when NO private root exists, the demo root is always shown so the
    app is never inexplicably empty before setup.
    """
    out: list[dict] = []
    for root in config.roots:
        if root.key == "demo":
            show = include_demo if include_demo is not None else config.show_demo
            if not show and config.private_root is not None:
                continue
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
                  mistake: str = "", due: str = "", query: str = "",
                  include_archived: bool = False) -> list[dict]:
    """Filter refs; every argument is optional and matched conjunctively.

    Archived practices are excluded from ordinary listings unless the caller
    asks for them (status filter 'archived' or include_archived=True) or the
    search box is being used (search still finds archived practices).
    """
    today = dt.date.today().isoformat()
    q = query.strip().lower()

    def keep(r: dict) -> bool:
        if r["archived"] and not (include_archived or status == "archived" or q):
            return False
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
        if due == "inbox" and not r["inbox"]:
            return False
        if q and q not in r["search_blob"]:
            return False
        return True

    return [r for r in refs if keep(r)]


def pick_practice_now(refs: list[dict], default_language: str = "python"
                      ) -> dict | None:
    """The deterministic Practice Now choice (documented in the guide):

    1. an open (unfinished, unabandoned) attempt -> continue it;
    2. else the MOST overdue practice (earliest next_review <= today);
    3. else an unattempted practice, lowest difficulty first;
    4. else the lowest-confidence active practice, random tie-break.

    Returns {"ref", "action" ("continue"|"start"), "language"} or None.
    Archived practices never qualify.
    """
    active = [r for r in refs if not r["archived"]]
    today = dt.date.today().isoformat()

    def language_for(ref: dict) -> str:
        langs = [l for l in ref["languages"] if l in ("python", "r")]
        if default_language in langs:
            return default_language
        return langs[0] if langs else "python"

    for r in active:
        if r["open_attempt"]:
            return {"ref": r, "action": "continue",
                    "language": r["open_attempt"].get("language") or language_for(r)}
    due = [r for r in active if r["next_review"] and r["next_review"] <= today]
    if due:
        r = min(due, key=lambda x: x["next_review"])
        return {"ref": r, "action": "start", "language": language_for(r)}
    fresh = [r for r in active if r["attempt_count"] == 0]
    if fresh:
        r = min(fresh, key=lambda x: (x["difficulty"] or 3, x["dir"]))
        return {"ref": r, "action": "start", "language": language_for(r)}
    if not active:
        return None
    lowest = min(x["confidence"] or 3 for x in active)
    pool = [r for r in active if (r["confidence"] or 3) == lowest]
    r = random.choice(pool)
    return {"ref": r, "action": "start", "language": language_for(r)}


def dashboard_stats(refs: list[dict]) -> dict:
    """Aggregates for the dashboard header and panels (archived excluded)."""
    active = [r for r in refs if not r["archived"]]
    today = dt.date.today()
    week_ago = (today - dt.timedelta(days=7)).isoformat()
    today_iso = today.isoformat()

    due = sorted((r for r in active
                  if r["next_review"] and r["next_review"] <= today_iso),
                 key=lambda r: r["next_review"])
    in_progress = [r for r in active if r["open_attempt"]]
    completed_this_week = sum(
        1 for r in active for a in _completed(r)
        if (a.get("completed_at") or "") >= week_ago)
    recent = sorted((r for r in active if r["last_reviewed"]),
                    key=lambda r: r["last_reviewed"], reverse=True)[:5]
    low_conf = sorted((r for r in active
                       if r["attempt_count"] > 0 or r["status"] != "new"),
                      key=lambda r: r["confidence"] or 3)[:5]
    mistake_counts = Counter(c for r in active for c in r["mistake_categories"])
    return {
        "total": len(active),
        "archived_count": len(refs) - len(active),
        "due": due,
        "in_progress": in_progress,
        "inbox": [r for r in active if r["inbox"]],
        "completed_this_week": completed_this_week,
        "recent": recent,
        "low_confidence": low_conf,
        "mistake_counts": mistake_counts.most_common(8),
        "topics": sorted({t for r in active for t in r["topics"]}),
        "languages": sorted({l for r in active for l in r["languages"]}),
        "statuses": sorted({r["status"] for r in refs if r["status"]}),
    }


def review_groups(refs: list[dict]) -> dict:
    """Groupings for the /review page (archived excluded)."""
    active = [r for r in refs if not r["archived"]]
    today = dt.date.today()
    today_iso = today.isoformat()
    week_end = (today + dt.timedelta(days=7)).isoformat()
    overdue = sorted((r for r in active
                      if r["next_review"] and r["next_review"] < today_iso),
                     key=lambda r: r["next_review"])
    due_today = [r for r in active if r["next_review"] == today_iso]
    due_week = sorted((r for r in active if r["next_review"]
                       and today_iso < r["next_review"] <= week_end),
                      key=lambda r: r["next_review"])
    recently_hard = [r for r in active if r["last_completed"]
                     and r["last_completed"].get("rating") in ("again", "hard")]
    never = [r for r in active if r["attempt_count"] == 0]
    return {"overdue": overdue, "due_today": due_today, "due_week": due_week,
            "recently_hard": recently_hard, "never": never}


def all_completed_attempts(refs: list[dict]) -> list[dict]:
    """Flat, newest-first list of completed attempts for /mistakes."""
    rows = []
    for r in refs:
        for a in _completed(r):
            rows.append({**a, "practice": r})
    return sorted(rows, key=lambda x: x.get("completed_at") or "", reverse=True)


def _completed(ref: dict) -> list[dict]:
    directory = Path(ref["path"])
    return [a for a in list_attempts(directory) if a.get("completed_at")]
