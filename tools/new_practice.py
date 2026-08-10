"""Create a new practice from the templates (CLI wrapper).

Usage (PowerShell allows the backtick line continuation):
    python tools/new_practice.py --title "Train-validation-test split" `
        --topics machine-learning,validation --languages python,r --difficulty 2

The actual creation logic lives in practice_lab.creation - the same service
the web app's Add form calls. If a private content root is configured in
.practice-lab.local.toml the practice is created THERE (your practices stay
out of the public repo); otherwise it is created in this repo's practices/.
Pass --root demo to force the public demo root.
"""
from __future__ import annotations

import argparse
import subprocess
import sys

from practice_lib import CONFIG, REPO_ROOT  # noqa: F401  (bootstraps sys.path)

from practice_lab.creation import CreationError, create_practice
from practice_lab.schema import ALLOWED_DIFFICULTY


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--title", required=True)
    parser.add_argument("--topics", required=True,
                        help="comma-separated, e.g. machine-learning,validation")
    parser.add_argument("--languages", required=True,
                        help="comma-separated, e.g. python,r")
    parser.add_argument("--difficulty", required=True, type=int,
                        choices=ALLOWED_DIFFICULTY)
    parser.add_argument("--minutes", type=int, default=60)
    parser.add_argument("--prefix", default=None,
                        help="id prefix; default derived from the first topic")
    parser.add_argument("--root", choices=["private", "demo"], default=None,
                        help="content root (default: private if configured)")
    args = parser.parse_args()

    root = (CONFIG.root(args.root) if args.root
            else (CONFIG.private_root or CONFIG.demo_root))
    try:
        summary = create_practice(
            root, title=args.title,
            topics=args.topics.split(","),
            languages=args.languages.split(","),
            difficulty=args.difficulty,
            estimated_minutes=args.minutes,
            prefix=args.prefix)
    except CreationError as exc:
        sys.exit(f"Could not create the practice:\n  {exc}")

    # Refresh the public dashboard data (demo root only, by design).
    subprocess.run([sys.executable, str(REPO_ROOT / "tools" / "build_dashboard.py")],
                   check=False)

    print(f"\nCreated practice {summary['id']} in {summary['path']}")
    print("Edit these files next:")
    for rel in summary["files"]:
        print(f"  {rel}")
    print("\nThen write the official solution in solutions/ and tests in tests/.")
    if root.key == "demo":
        print("(Created in the PUBLIC demo root - it will appear on the "
              "published site. Use a private root for real practice.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
