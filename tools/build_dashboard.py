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

    progress = load_progress()
    progress_out = [
        {
            "id": pid,
            "status": entry.get("status"),
            "interval_days": entry.get("interval_days", 0),
            "last_reviewed": iso(entry.get("last_reviewed")),
            "next_review": iso(entry.get("next_review")),
            "history_count": len(entry.get("history", [])),
        }
        for pid, entry in sorted(progress.get("practices", {}).items())
    ]

    DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_OUT_DIR / "practices.json").write_text(
        json.dumps({"practices": practices_out}, indent=2), encoding="utf-8")
    (DATA_OUT_DIR / "progress.json").write_text(
        json.dumps({"entries": progress_out}, indent=2), encoding="utf-8")

    rel = DATA_OUT_DIR.relative_to(REPO_ROOT)
    print(f"Wrote {len(practices_out)} practice(s) to {rel}\\practices.json")
    print(f"Wrote {len(progress_out)} progress entr(ies) to {rel}\\progress.json")
    if invalid:
        print(f"\n{invalid} practice(s) have metadata problems (see warnings above).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
