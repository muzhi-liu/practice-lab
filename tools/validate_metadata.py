"""Validate every practice's metadata.yml against the shared schema.

Usage:
    python tools/validate_metadata.py            # validate all practices
    python tools/validate_metadata.py stat-001     # validate one practice

Exit code 0 means everything is valid; 1 means at least one problem, with
each problem printed as `<practice-dir>: <what is wrong>`.
"""
from __future__ import annotations

import sys

from practice_lib import load_all_practices, validate_metadata


def main(argv: list[str]) -> int:
    only_id = argv[1] if len(argv) > 1 else None
    practices = load_all_practices()
    if not practices:
        # A fresh template copy ships with no practices - that is fine.
        print("No practices found under practices/ - nothing to validate. "
              "Create one with: python tools/new_practice.py")
        return 0

    total_problems = 0
    seen_ids: dict[str, str] = {}
    for directory, meta in practices:
        if only_id and meta.get("id") != only_id:
            continue
        problems = validate_metadata(meta, directory)

        # duplicate-id detection across the whole repository
        pid = meta.get("id")
        if isinstance(pid, str):
            if pid in seen_ids:
                problems.append(f"duplicate id '{pid}' (also used by {seen_ids[pid]})")
            else:
                seen_ids[pid] = directory.name

        # the directory name should start with the id, so links stay predictable
        if isinstance(pid, str) and not directory.name.startswith(pid):
            problems.append(
                f"directory '{directory.name}' should start with the id '{pid}'"
            )

        if problems:
            total_problems += len(problems)
            for p in problems:
                print(f"FAIL  {directory.name}: {p}")
        else:
            print(f"ok    {directory.name}")

    if only_id and only_id not in seen_ids:
        print(f"FAIL  no practice with id '{only_id}' found")
        return 1
    if total_problems:
        print(f"\n{total_problems} problem(s) found. Fix the metadata and re-run.")
        return 1
    print("\nAll metadata valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
