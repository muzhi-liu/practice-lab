"""Spaced-review CLI for the Coding Practice Lab.

Usage:
    python tools/review.py due                       # what is due today
    python tools/review.py random                    # pick a random practice
    python tools/review.py show stat-001               # details for one practice
    python tools/review.py complete stat-001 --rating good

Ratings and the schedule they produce (documented in review-queue.qmd):

    again -> next review tomorrow, interval resets to 1 day
    hard  -> next review in 3 days
    good  -> next review in max(7, 2 x previous interval) days
    easy  -> next review in max(21, 2 x previous interval) days

Intervals are capped at MAX_INTERVAL_DAYS so nothing vanishes forever.
State lives in progress/progress.yml (plain YAML, updated atomically).
"""
from __future__ import annotations

import argparse
import datetime as dt
import random
import sys

from practice_lib import (
    iso,
    load_all_practices,
    load_progress,
    save_progress,
)

RATING_RULES = {"again": 1, "hard": 3, "good": 7, "easy": 21}
GROWTH_FACTOR = 2  # good/easy double the previous interval when that is longer
MAX_INTERVAL_DAYS = 90


def _today() -> dt.date:
    return dt.date.today()


def _practice_ids() -> dict[str, dict]:
    return {meta["id"]: meta for _, meta in load_all_practices() if "id" in meta}


def _entry_for(progress: dict, pid: str) -> dict:
    return progress["practices"].setdefault(
        pid, {"status": "new", "interval_days": 0, "last_reviewed": None,
              "next_review": None, "history": []}
    )


def cmd_due(_args: argparse.Namespace) -> int:
    progress = load_progress()
    metas = _practice_ids()
    today = _today().isoformat()
    due = []
    for pid, entry in progress["practices"].items():
        next_review = iso(entry.get("next_review"))
        if next_review and next_review <= today:
            due.append((next_review, pid))
    never_reviewed = [pid for pid in metas if pid not in progress["practices"]]

    if not due and not never_reviewed:
        # Plain ASCII on purpose: Windows consoles with non-UTF8 codepages
        # (e.g. GBK) crash on emoji output.
        print("Nothing due today - all caught up.")
        return 0
    if due:
        print("Due for review:")
        for next_review, pid in sorted(due):
            title = metas.get(pid, {}).get("title", "(unknown practice)")
            print(f"  {pid:<10} due {next_review}  {title}")
    if never_reviewed:
        print("Never reviewed yet (no schedule):")
        for pid in never_reviewed:
            print(f"  {pid:<10} {metas[pid].get('title', '')}")
    return 0


def cmd_random(_args: argparse.Namespace) -> int:
    metas = _practice_ids()
    if not metas:
        print("No practices exist yet. Create one with tools/new_practice.py")
        return 1
    pid = random.choice(sorted(metas))
    meta = metas[pid]
    print(f"Try this one: {pid} - {meta.get('title')}")
    print(f"  open practices/{pid}* and start from the 'My attempt' section")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    metas = _practice_ids()
    if args.id not in metas:
        print(f"No practice with id '{args.id}'. Known ids: {', '.join(sorted(metas)) or '(none)'}")
        return 1
    meta = metas[args.id]
    entry = load_progress()["practices"].get(args.id)
    print(f"{meta['id']}: {meta['title']}")
    print(f"  topics:     {', '.join(meta.get('topics', []))}")
    print(f"  languages:  {', '.join(meta.get('languages', []))}")
    print(f"  difficulty: {meta.get('difficulty')}/5   est. {meta.get('estimated_minutes')} min")
    print(f"  status:     {meta.get('status')}   confidence {meta.get('confidence')}/5")
    if entry:
        print(f"  last_reviewed: {iso(entry.get('last_reviewed'))}")
        print(f"  next_review:   {iso(entry.get('next_review'))} (interval {entry.get('interval_days', 0)}d)")
        if entry.get("history"):
            print("  history:")
            for h in entry["history"][-5:]:
                print(f"    {iso(h.get('date'))}  {h.get('rating')}")
    else:
        print("  never reviewed - complete it once to start the schedule:")
        print(f"    python tools/review.py complete {args.id} --rating good")
    return 0


def cmd_complete(args: argparse.Namespace) -> int:
    metas = _practice_ids()
    if args.id not in metas:
        print(f"No practice with id '{args.id}'. Known ids: {', '.join(sorted(metas)) or '(none)'}")
        return 1

    progress = load_progress()
    entry = _entry_for(progress, args.id)
    today = _today()

    base = RATING_RULES[args.rating]
    previous = int(entry.get("interval_days") or 0)
    if args.rating in ("good", "easy"):
        interval = max(base, previous * GROWTH_FACTOR)
    else:
        interval = base
    interval = min(interval, MAX_INTERVAL_DAYS)

    entry["interval_days"] = interval
    entry["last_reviewed"] = today.isoformat()
    entry["next_review"] = (today + dt.timedelta(days=interval)).isoformat()
    entry["status"] = {"again": "learning", "hard": "learning",
                       "good": "review", "easy": "mastered"}[args.rating]
    entry.setdefault("history", []).append(
        {"date": today.isoformat(), "rating": args.rating}
    )
    save_progress(progress)

    print(f"Recorded '{args.rating}' for {args.id}.")
    print(f"  next review: {entry['next_review']} (in {interval} day(s))")
    print(f"  status:      {entry['status']}")
    print("Tip: also update 'status' and 'confidence' in the practice's "
          "metadata.yml when your self-assessment changes.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Spaced-review tracker (see review-queue.qmd for the schedule).")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("due", help="list practices due for review today")
    sub.add_parser("random", help="suggest a random practice")
    p_show = sub.add_parser("show", help="show one practice's metadata and schedule")
    p_show.add_argument("id", help="practice id, e.g. stat-001")
    p_complete = sub.add_parser("complete", help="record a finished review session")
    p_complete.add_argument("id", help="practice id, e.g. stat-001")
    p_complete.add_argument("--rating", required=True, choices=sorted(RATING_RULES),
                            help="how the session went")
    args = parser.parse_args()
    return {"due": cmd_due, "random": cmd_random,
            "show": cmd_show, "complete": cmd_complete}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
