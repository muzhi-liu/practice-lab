"""Create a new practice from the templates.

Usage (PowerShell allows the backtick line continuation):
    python tools/new_practice.py --title "Train-validation-test split" `
        --topics machine-learning,validation --languages python,r --difficulty 2

What it does:
    1. Picks the next sequential id for the prefix (e.g. ml-002).
    2. Creates practices/<id>-<slug>/ with metadata.yml, concepts.qmd, and one
       page per language, copied from templates/.
    3. Validates the generated metadata (refuses to leave a broken practice).
    4. Rebuilds assets/data/*.json so the dashboard and catalog list it.
    5. Prints exactly which files to edit next.

The id prefix defaults to a mapping from the first topic (machine-learning ->
ml, statistics/probability -> stat, sql -> sql, algorithms -> algo, anything
else -> gen); override with --prefix.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import subprocess
import sys

from practice_lib import (
    ALLOWED_DIFFICULTY,
    ALLOWED_LANGUAGES,
    PRACTICES_DIR,
    REPO_ROOT,
    TEMPLATES_DIR,
    load_all_practices,
    validate_metadata,
)

TOPIC_PREFIXES = {
    "machine-learning": "ml", "ml": "ml",
    "statistics": "stat", "probability": "stat",
    "sql": "sql", "algorithms": "algo", "python": "py", "r": "r",
}

LANGUAGE_TEMPLATES = {"python": "python-practice.qmd", "r": "r-practice.qmd"}


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if not slug:
        sys.exit(f"Could not build a folder name from title {title!r}. Use letters/digits.")
    return slug[:40].rstrip("-")


def next_id(prefix: str) -> str:
    if not re.fullmatch(r"[a-z]+", prefix):
        sys.exit(f"--prefix must be lowercase letters only, got {prefix!r}")
    numbers = [
        int(m.group(1))
        for _, meta in load_all_practices()
        if isinstance(meta.get("id"), str)
        and (m := re.fullmatch(rf"{prefix}-(\d{{3}})", meta["id"]))
    ]
    return f"{prefix}-{(max(numbers, default=0) + 1):03d}"


def fill_template(text: str, replacements: dict[str, str]) -> str:
    for key, value in replacements.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--title", required=True)
    parser.add_argument("--topics", required=True,
                        help="comma-separated, e.g. machine-learning,validation")
    parser.add_argument("--languages", required=True,
                        help=f"comma-separated from {ALLOWED_LANGUAGES}")
    parser.add_argument("--difficulty", required=True, type=int,
                        choices=ALLOWED_DIFFICULTY)
    parser.add_argument("--minutes", type=int, default=60,
                        help="estimated minutes (default 60)")
    parser.add_argument("--prefix", default=None,
                        help="id prefix; default derived from the first topic")
    args = parser.parse_args()

    topics = [t.strip() for t in args.topics.split(",") if t.strip()]
    languages = [l.strip().lower() for l in args.languages.split(",") if l.strip()]
    for lang in languages:
        if lang not in ALLOWED_LANGUAGES:
            sys.exit(f"Unknown language '{lang}'. Allowed: {ALLOWED_LANGUAGES}")
    if not topics:
        sys.exit("At least one topic is required, e.g. --topics machine-learning")

    prefix = args.prefix or TOPIC_PREFIXES.get(topics[0], "gen")
    pid = next_id(prefix)
    directory = PRACTICES_DIR / f"{pid}-{slugify(args.title)}"
    if directory.exists():
        sys.exit(f"{directory} already exists - refusing to overwrite it.")

    today = dt.date.today().isoformat()
    meta_text = fill_template(
        (TEMPLATES_DIR / "metadata-template.yml").read_text(encoding="utf-8"),
        {
            "id": pid, "title": args.title, "date": today,
            "topics": "[" + ", ".join(topics) + "]",
            "languages": "[" + ", ".join(languages) + "]",
            "difficulty": str(args.difficulty),
            "minutes": str(args.minutes),
        },
    )

    replacements = {"id": pid, "title": args.title}
    directory.mkdir(parents=True)
    (directory / "metadata.yml").write_text(meta_text, encoding="utf-8")
    created = [directory / "metadata.yml"]

    concepts = fill_template(
        (TEMPLATES_DIR / "conceptual-practice.qmd").read_text(encoding="utf-8"),
        replacements)
    (directory / "concepts.qmd").write_text(concepts, encoding="utf-8")
    created.append(directory / "concepts.qmd")

    for lang in languages:
        template_name = LANGUAGE_TEMPLATES.get(lang)
        if template_name is None:
            continue  # sql/conceptual practices only get concepts.qmd for now
        page = fill_template(
            (TEMPLATES_DIR / template_name).read_text(encoding="utf-8"),
            replacements)
        out = directory / f"{lang}.qmd"
        out.write_text(page, encoding="utf-8")
        created.append(out)

    for sub in ("data", "solutions", "tests"):
        (directory / sub).mkdir()

    # Validate what we just generated; delete it again rather than leave a
    # half-broken practice in the repository.
    import yaml
    problems = validate_metadata(
        yaml.safe_load((directory / "metadata.yml").read_text(encoding="utf-8")),
        directory)
    if problems:
        shutil.rmtree(directory)
        sys.exit("Generated metadata failed validation (this is a bug in the "
                 "template):\n  " + "\n  ".join(problems))

    # Refresh dashboard data so the new practice appears in the catalog.
    subprocess.run([sys.executable, str(REPO_ROOT / "tools" / "build_dashboard.py")],
                   check=False)

    rel = directory.relative_to(REPO_ROOT)
    print(f"\nCreated practice {pid} in {rel}\\")
    print("Edit these files next:")
    for path in created:
        print(f"  {path.relative_to(REPO_ROOT)}")
    print("\nThen: add its pages to the 'sidebar:' section of _quarto.yml,")
    print("write the official solution in solutions/, and add tests in tests/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
