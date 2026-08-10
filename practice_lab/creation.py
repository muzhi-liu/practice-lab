"""Creating practices - the one service both the CLI generator and the web
forms call.

Quick Add needs only title, problem text, languages, and topics; everything
else gets sensible defaults. Advanced fields (starter code, official
solution, tests, etc.) are written into the right files when provided.
Attachments are sanitized and stored under <practice>/data/.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .config import ContentRoot
from .paths import ensure_inside, sanitize_filename
from .schema import (ALLOWED_DIFFICULTY, ALLOWED_LANGUAGES, dump_yaml,
                     load_yaml, validate_metadata)

TOPIC_PREFIXES = {
    "machine-learning": "ml", "ml": "ml", "statistics": "stat",
    "probability": "stat", "sql": "sql", "algorithms": "algo",
    "python": "py", "r": "r",
}
REPO_TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


class CreationError(Exception):
    """Raised with a beginner-friendly message when creation cannot proceed."""


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if not slug:
        raise CreationError(
            f"Could not build a folder name from title {title!r}. "
            "Use at least a few letters or digits.")
    return slug[:40].rstrip("-")


def next_id(root: ContentRoot, prefix: str) -> str:
    if not re.fullmatch(r"[a-z]+", prefix):
        raise CreationError(f"id prefix must be lowercase letters only, got {prefix!r}")
    numbers = []
    for meta_path in root.practices_dir.glob("*/metadata.yml"):
        meta = load_yaml(meta_path)
        pid = isinstance(meta, dict) and meta.get("id") or ""
        m = re.fullmatch(rf"{prefix}-(\d{{3}})", str(pid))
        if m:
            numbers.append(int(m.group(1)))
    return f"{prefix}-{(max(numbers, default=0) + 1):03d}"


def _fill(template_name: str, replacements: dict[str, str]) -> str:
    text = (REPO_TEMPLATES / template_name).read_text(encoding="utf-8")
    for key, value in replacements.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def create_practice(root: ContentRoot, *, title: str, topics: list[str],
                    languages: list[str], problem_text: str = "",
                    difficulty: int = 2, estimated_minutes: int = 60,
                    source: str = "", learning_objectives: str = "",
                    prerequisites: list[str] | None = None,
                    starter_code: str = "", official_solution: str = "",
                    tests_code: str = "", expected_output: str = "",
                    review_questions: str = "", prefix: str | None = None,
                    today: dt.date | None = None) -> dict:
    """Create a practice folder from the templates; returns a summary dict.

    Used by tools/new_practice.py (CLI) and the web Add form. Validates
    everything up front and refuses to leave a half-created practice behind.
    """
    title = title.strip()
    if not title:
        raise CreationError("A title is required.")
    topics = [t.strip() for t in topics if t.strip()]
    if not topics:
        raise CreationError("At least one topic is required (e.g. statistics).")
    languages = [l.strip().lower() for l in languages if l.strip()]
    if not languages:
        raise CreationError("Pick at least one language (python and/or r).")
    for lang in languages:
        if lang not in ALLOWED_LANGUAGES:
            raise CreationError(f"Unknown language '{lang}'. Allowed: {ALLOWED_LANGUAGES}")
    if int(difficulty) not in ALLOWED_DIFFICULTY:
        raise CreationError(f"Difficulty must be 1-5, got {difficulty!r}")

    pid = next_id(root, prefix or TOPIC_PREFIXES.get(topics[0], "gen"))
    directory = root.practices_dir / f"{pid}-{slugify(title)}"
    if directory.exists():
        raise CreationError(f"{directory} already exists - refusing to overwrite.")
    ensure_inside(root.path, directory)

    today = today or dt.date.today()
    replacements = {"id": pid, "title": title, "date": today.isoformat(),
                    "topics": "[" + ", ".join(topics) + "]",
                    "languages": "[" + ", ".join(languages) + "]",
                    "difficulty": str(int(difficulty)),
                    "minutes": str(int(estimated_minutes))}

    directory.mkdir(parents=True)
    created: list[Path] = []
    try:
        meta_text = _fill("metadata-template.yml", replacements)
        (directory / "metadata.yml").write_text(meta_text, encoding="utf-8")
        created.append(directory / "metadata.yml")

        concepts = _fill("conceptual-practice.qmd", replacements)
        (directory / "concepts.qmd").write_text(concepts, encoding="utf-8")
        created.append(directory / "concepts.qmd")

        for lang in languages:
            template = {"python": "python-practice.qmd", "r": "r-practice.qmd"}.get(lang)
            if template is None:
                continue
            page = _fill(template, replacements)
            page = _inject(page, "## Problem statement", problem_text)
            page = _inject(page, "## Learning objectives", learning_objectives)
            if starter_code:
                page = page.replace("# your code", starter_code, 1)
            if review_questions:
                page = _inject(page, "## Review questions", review_questions)
            if expected_output:
                page = _inject(page, "## Input / output description",
                               f"Expected output:\n\n```\n{expected_output}\n```")
            (directory / f"{lang}.qmd").write_text(page, encoding="utf-8")
            created.append(directory / f"{lang}.qmd")

        for sub in ("data", "solutions", "tests"):
            (directory / sub).mkdir()
        if official_solution:
            ext = "py" if "python" in languages else "R"
            sol = directory / "solutions" / f"solution.{ext}"
            sol.write_text(official_solution, encoding="utf-8")
            created.append(sol)
        if tests_code:
            ext = "py" if "python" in languages else "R"
            name = "test_python_solution.py" if ext == "py" else "test_r_solution.R"
            tst = directory / "tests" / name
            tst.write_text(tests_code, encoding="utf-8")
            created.append(tst)

        # update metadata fields the template cannot express
        meta = load_yaml(directory / "metadata.yml")
        meta["source"] = source
        meta["prerequisites"] = prerequisites or []
        problems = validate_metadata(meta, directory)
        if problems:
            raise CreationError(
                "Generated metadata failed validation (template bug):\n  "
                + "\n  ".join(problems))
        dump_yaml(meta, directory / "metadata.yml")
    except Exception:
        import shutil
        shutil.rmtree(directory, ignore_errors=True)
        raise

    return {"id": pid, "dir": directory.name, "path": str(directory),
            "root": root.key, "title": title,
            "files": [str(p.relative_to(root.path)) for p in created]}


def _inject(page: str, heading: str, content: str) -> str:
    """Replace the placeholder paragraph right under `heading` with content."""
    if not content.strip():
        return page
    idx = page.find(heading)
    if idx == -1:
        return page
    section_end = page.find("\n## ", idx + len(heading))
    head = page[: idx + len(heading)]
    tail = page[section_end:] if section_end != -1 else ""
    return f"{head}\n\n{content.strip()}\n{tail}"


def save_attachment(root: ContentRoot, practice_dir_name: str,
                    filename: str, data: bytes) -> Path:
    """Store an upload under <practice>/data/ with a sanitized name."""
    practice_dir = ensure_inside(root.path, root.practices_dir / practice_dir_name)
    if not practice_dir.exists():
        raise CreationError(f"No practice folder '{practice_dir_name}' to attach to.")
    safe = sanitize_filename(filename)
    target = practice_dir / "data" / safe
    if target.exists():  # never clobber: add a numeric suffix
        stem, suffix = target.stem, target.suffix
        for i in range(2, 100):
            target = practice_dir / "data" / f"{stem}-{i}{suffix}"
            if not target.exists():
                break
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)
    return target
