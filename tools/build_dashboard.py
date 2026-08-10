"""Regenerate the JSON files that power the dashboard, catalog, and queue.

Usage:
    python tools/build_dashboard.py

Writes:
    assets/data/practices.json  - one entry per practice (from metadata.yml)
    assets/data/progress.json   - review schedule (from progress/progress.yml)

The Quarto pages (index.qmd, dashboard.qmd, review-queue.qmd) read these with
client-side JavaScript, so the published site needs no backend. Run this after
adding a practice or completing reviews, then re-render the site. The preview
and check scripts run it for you.
"""
from __future__ import annotations

import json
import sys

from practice_lib import (
    DATA_OUT_DIR,
    REPO_ROOT,
    iso,
    load_all_practices,
    load_progress,
    validate_metadata,
)

PAGE_FILES = {"concepts": "concepts.qmd", "python": "python.qmd",
              "r": "r.qmd", "sql": "sql.qmd"}


def main() -> int:
    practices_out = []
    invalid = 0
    for directory, meta in load_all_practices():
        problems = validate_metadata(meta, directory)
        if problems:
            invalid += 1
            for p in problems:
                print(f"WARNING {directory.name}: {p}")
        # Site-root-relative page links; only include files that exist.
        pages = {
            name: f"practices/{directory.name}/{fname}".replace(".qmd", ".html")
            for name, fname in PAGE_FILES.items()
            if (directory / fname).exists()
        }
        practices_out.append({
            "id": meta.get("id"),
            "title": meta.get("title"),
            "dir": directory.name,
            "topics": meta.get("topics", []),
            "languages": meta.get("languages", []),
            "difficulty": meta.get("difficulty"),
            "estimated_minutes": meta.get("estimated_minutes"),
            "status": meta.get("status"),
            "confidence": meta.get("confidence"),
            "date_created": iso(meta.get("date_created")),
            "date_updated": iso(meta.get("date_updated")),
            "pages": pages,
        })

    # ---- fabricated demo state -------------------------------------------
    # The PUBLIC site must always show meaningful review states (overdue,
    # due today, due later, never attempted, repeated attempts, a recurring
    # mistake, an improvement story, a low-confidence practice) without the
    # dates ever going stale. So the demo progress is generated RELATIVE TO
    # THE BUILD DATE, stamped with as_of, and labeled as fabricated on every
    # page that renders it. None of this is anyone's real practice history.
    import datetime as dt
    as_of = dt.date.today()

    def _rel(days: int) -> str:
        return (as_of + dt.timedelta(days=days)).isoformat()

    demo_state = {
        # overdue + repeated attempts + recurring mistake + low confidence
        "ml-002": {"next_review": _rel(-3), "last_reviewed": _rel(-10),
                   "interval_days": 7, "status": "learning",
                   "attempt_count": 2, "confidence": 2,
                   "last_mistake": "Joined on product_id only and attached "
                                   "future prices again",
                   "mistake_categories": ["join-logic", "leakage"],
                   "history_count": 2},
        # due today
        "ml-004": {"next_review": _rel(0), "last_reviewed": _rel(-3),
                   "interval_days": 3, "status": "learning",
                   "attempt_count": 1, "confidence": 3,
                   "last_mistake": "Mapped unparseable booleans to False "
                                   "instead of missing",
                   "mistake_categories": ["data-types"],
                   "history_count": 1},
        # due later + improvement story (confidence 2 -> 4 across attempts)
        "ml-001": {"next_review": _rel(9), "last_reviewed": _rel(-5),
                   "interval_days": 14, "status": "review",
                   "attempt_count": 3, "confidence": 4,
                   "improvement": "confidence 2 -> 4, time 55 -> 25 min",
                   "last_mistake": "",
                   "mistake_categories": [],
                   "history_count": 3},
        # never attempted
        "ml-003": {"next_review": None, "last_reviewed": None,
                   "interval_days": 0, "status": "new",
                   "attempt_count": 0, "confidence": 1,
                   "last_mistake": "", "mistake_categories": [],
                   "history_count": 0},
    }
    for p in practices_out:
        state = demo_state.get(p["id"])
        if state:
            p["status"] = state["status"]
            p["confidence"] = state["confidence"]
            p["demo"] = {k: state[k] for k in
                         ("attempt_count", "last_mistake",
                          "mistake_categories", "history_count")}
            if "improvement" in state:
                p["demo"]["improvement"] = state["improvement"]

    progress_out = [
        {"id": pid, "status": s["status"], "interval_days": s["interval_days"],
         "last_reviewed": s["last_reviewed"], "next_review": s["next_review"],
         "history_count": s["history_count"]}
        for pid, s in sorted(demo_state.items())
        if any(p["id"] == pid for p in practices_out)
    ]
    # Practices outside the fabricated set fall back to the committed YAML.
    progress = load_progress()
    covered = {e["id"] for e in progress_out}
    progress_out += [
        {"id": pid, "status": entry.get("status"),
         "interval_days": entry.get("interval_days", 0),
         "last_reviewed": iso(entry.get("last_reviewed")),
         "next_review": iso(entry.get("next_review")),
         "history_count": len(entry.get("history", []))}
        for pid, entry in sorted(progress.get("practices", {}).items())
        if pid not in covered
    ]

    DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_OUT_DIR / "practices.json").write_text(
        json.dumps({"as_of": as_of.isoformat(), "fabricated": True,
                    "practices": practices_out}, indent=2), encoding="utf-8")
    (DATA_OUT_DIR / "progress.json").write_text(
        json.dumps({"as_of": as_of.isoformat(), "fabricated": True,
                    "entries": progress_out}, indent=2), encoding="utf-8")

    rel = DATA_OUT_DIR.relative_to(REPO_ROOT)
    print(f"Wrote {len(practices_out)} practice(s) to {rel}\\practices.json")
    print(f"Wrote {len(progress_out)} progress entr(ies) to {rel}\\progress.json")
    if invalid:
        print(f"\n{invalid} practice(s) have metadata problems (see warnings above).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
