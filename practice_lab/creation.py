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
    "python": "py", "r": "r", "inbox": "q",
}
REPO_TEMPLATES = Path(__file__).resolve().parents[1] / "templates"

# Upload guardrails (enforced in save_attachment and the web handler).
MAX_FILE_BYTES = 20 * 1024 * 1024      # 20 MB per file
MAX_TOTAL_BYTES = 60 * 1024 * 1024     # 60 MB per submission


def derive_title(problem_text: str, attachment_names: list[str],
                 now: "dt.datetime | None" = None) -> str:
    """Best-effort title when the capture form leaves it blank.

    1. First meaningful line of the question text (cleaned, truncated).
    2. Otherwise the first attachment's filename stem.
    3. Otherwise a dated placeholder.
    """
    for line in (problem_text or "").splitlines():
        cleaned = re.sub(r"^[#>\-\*\d\.\s`]+", "", line).strip()
        if len(cleaned) >= 8:
            return (cleaned[:80] + "…") if len(cleaned) > 80 else cleaned
    for name in attachment_names:
        stem = Path(name.replace("\\", "/")).stem.replace("-", " ").replace("_", " ").strip()
        if stem:
            return stem[:80]
    stamp = (now or dt.datetime.now()).strftime("%Y-%m-%d %H%M")
    return f"Untitled practice — {stamp}"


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


def create_practice(root: ContentRoot, *, title: str = "",
                    topics: list[str] | None = None,
                    languages: list[str], problem_text: str = "",
                    attachment_names: list[str] | None = None,
                    difficulty: int = 2, estimated_minutes: int = 60,
                    source: str = "", learning_objectives: str = "",
                    prerequisites: list[str] | None = None,
                    starter_code: str = "", official_solution: str = "",
                    tests_code: str = "", expected_output: str = "",
                    hint1: str = "", hint2: str = "",
                    review_questions: str = "", prefix: str | None = None,
                    today: dt.date | None = None) -> dict:
    """Create a practice folder from the templates; returns a summary dict.

    Capture-first: only the question text OR an attachment is required.
    Title and topics get derived defaults (topic 'inbox' marks uncategorized
    questions for the Inbox workflow). Used by the CLI generator and the web
    capture form alike.
    """
    attachment_names = attachment_names or []
    title = (title or "").strip()
    if not title:
        if not problem_text.strip() and not attachment_names:
            raise CreationError(
                "Paste the question text or attach at least one file "
                "(a title alone also works).")
        title = derive_title(problem_text, attachment_names)
    topics = [t.strip() for t in (topics or []) if t.strip()]
    if not topics:
        topics = ["inbox"]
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

        # prompt.md is the canonical raw problem statement: the attempt
        # generator reads it so every attempt is self-contained.
        if problem_text.strip():
            (directory / "prompt.md").write_text(
                problem_text.strip() + "\n", encoding="utf-8")
            created.append(directory / "prompt.md")

        # Starter code lives in a plain file the attempt generator can read.
        if starter_code.strip():
            ext = "py" if "python" in languages else "R"
            starter_path = directory / f"starter.{ext}"
            starter_path.write_text(starter_code.rstrip() + "\n", encoding="utf-8")
            created.append(starter_path)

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
            if hint1:
                page = _inject_callout(page, "## Hint 1", hint1)
            if hint2:
                page = _inject_callout(page, "## Hint 2", hint2)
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


def _inject_callout(page: str, heading: str, content: str) -> str:
    """Replace the placeholder INSIDE the collapsed callout under `heading`."""
    idx = page.find(heading)
    if idx == -1 or not content.strip():
        return page
    open_idx = page.find(":::", idx)
    if open_idx == -1:
        return page
    line_end = page.find("\n", open_idx)
    close_idx = page.find(":::", line_end)
    if close_idx == -1:
        return page
    return page[:line_end + 1] + content.strip() + "\n" + page[close_idx:]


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
    if len(data) > MAX_FILE_BYTES:
        raise CreationError(
            f"'{filename}' is {len(data) / 1024 / 1024:.1f} MB - the per-file "
            f"limit is {MAX_FILE_BYTES // (1024 * 1024)} MB. Store very large "
            "datasets outside the practice and link them from the prompt.")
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
