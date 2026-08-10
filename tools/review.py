"""Spaced-review CLI (wrapper over the practice_lab service layer).

Usage:
    python tools/review.py due
    python tools/review.py random
    python tools/review.py show stat-001
    python tools/review.py complete stat-001 --rating good

Operates on the private content root when one is configured in
.practice-lab.local.toml, falling back to this repo's demo root - the same
data the web dashboard shows. The schedule arithmetic is documented on the
Review Queue page.
"""
from __future__ import annotations

import argparse
import random
import sys

from practice_lib import CONFIG  # noqa: F401  (bootstraps sys.path)

from practice_lab import catalog, reviewing


def _refs() -> list[dict]:
    return catalog.load_all(CONFIG)


def _find(pid: str) -> dict | None:
    return next((r for r in _refs() if r["id"] == pid), None)


def cmd_due(_args) -> int:
    refs = _refs()
    import datetime as dt
    today = dt.date.today().isoformat()
    due = [r for r in refs if r["next_review"] and r["next_review"] <= today]
    fresh = [r for r in refs if r["attempt_count"] == 0 and not r["last_reviewed"]]
    if not due and not fresh:
        print("Nothing due today - all caught up.")
        return 0
    if due:
        print("Due for review:")
        for r in sorted(due, key=lambda x: x["next_review"]):
            print(f"  {r['id']:<10} due {r['next_review']}  {r['title']}")
    if fresh:
        print("Never practiced yet:")
        for r in fresh:
            print(f"  {r['id']:<10} {r['title']}")
    return 0


def cmd_random(_args) -> int:
    refs = _refs()
    if not refs:
        print("No practices exist yet. Create one with tools/new_practice.py "
              "or the web dashboard's Add button.")
        return 1
    pick = random.choice(refs)
    print(f"Try this one: {pick['id']} - {pick['title']}")
    print(f"  folder: {pick['path']}")
    return 0


def cmd_show(args) -> int:
    ref = _find(args.id)
    if ref is None:
        print(f"No practice with id '{args.id}'.")
        return 1
    print(f"{ref['id']}: {ref['title']}   [{ref['root']}]")
    print(f"  topics:     {', '.join(ref['topics'])}")
    print(f"  languages:  {', '.join(ref['languages'])}")
    print(f"  difficulty: {ref['difficulty']}/5   est. {ref['estimated_minutes']} min")
    print(f"  status:     {ref['status']}   confidence {ref['confidence']}/5")
    print(f"  attempts:   {ref['attempt_count']}")
    print(f"  last_reviewed: {ref['last_reviewed']}")
    print(f"  next_review:   {ref['next_review']} (interval {ref['interval_days']}d)")
    if ref["last_mistake"]:
        print(f"  last mistake:  {ref['last_mistake']}")
    return 0


def cmd_complete(args) -> int:
    ref = _find(args.id)
    if ref is None:
        print(f"No practice with id '{args.id}'.")
        return 1
    root = CONFIG.root(ref["root"])
    entry = reviewing.record_review(root, args.id, args.rating)
    print(f"Recorded '{args.rating}' for {args.id}.")
    print(f"  next review: {entry['next_review']} (in {entry['interval_days']} day(s))")
    print(f"  status:      {entry['status']}")
    print("Tip: the web dashboard's Finish Session form also records "
          "mistakes, lessons, and time - prefer it for full records.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Spaced-review tracker (see the Review Queue page).")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("due", help="list practices due for review today")
    sub.add_parser("random", help="suggest a random practice")
    p_show = sub.add_parser("show", help="show one practice")
    p_show.add_argument("id")
    p_complete = sub.add_parser("complete", help="record a finished review")
    p_complete.add_argument("id")
    p_complete.add_argument("--rating", required=True,
                            choices=sorted(reviewing.RATING_RULES))
    args = parser.parse_args()
    return {"due": cmd_due, "random": cmd_random,
            "show": cmd_show, "complete": cmd_complete}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
