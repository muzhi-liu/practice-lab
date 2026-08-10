"""Question creation (quick + advanced), attachments, and path safety."""
from __future__ import annotations

import pytest

from practice_lab.creation import CreationError, create_practice, save_attachment
from practice_lab.paths import UnsafePathError, ensure_inside, sanitize_filename
from practice_lab.schema import load_yaml, validate_metadata


def test_quick_add_creates_valid_practice(tmp_root):
    summary = create_practice(
        tmp_root, title="Grouped summaries", topics=["statistics"],
        languages=["python", "r"], problem_text="Compute grouped means.")
    directory = tmp_root.practices_dir / summary["dir"]
    meta = load_yaml(directory / "metadata.yml")
    assert validate_metadata(meta, directory) == []
    assert meta["id"] == "stat-001"
    assert (directory / "python.qmd").exists()
    assert (directory / "r.qmd").exists()
    assert "Compute grouped means." in (directory / "python.qmd").read_text(encoding="utf-8")
    for sub in ("data", "solutions", "tests"):
        assert (directory / sub).is_dir()


def test_ids_are_sequential_per_prefix(tmp_root):
    a = create_practice(tmp_root, title="One", topics=["statistics"], languages=["python"])
    b = create_practice(tmp_root, title="Two", topics=["statistics"], languages=["python"])
    assert (a["id"], b["id"]) == ("stat-001", "stat-002")


def test_advanced_fields_land_in_the_right_files(tmp_root):
    summary = create_practice(
        tmp_root, title="Advanced", topics=["machine-learning"],
        languages=["python"], difficulty=4, estimated_minutes=90,
        source="own idea", starter_code="x = load()",
        official_solution="print('answer')", tests_code="def test_ok(): pass",
        expected_output="42", review_questions="Q1?", prerequisites=["stat-001"])
    directory = tmp_root.practices_dir / summary["dir"]
    meta = load_yaml(directory / "metadata.yml")
    assert meta["difficulty"] == 4 and meta["source"] == "own idea"
    assert meta["prerequisites"] == ["stat-001"]
    assert "x = load()" in (directory / "python.qmd").read_text(encoding="utf-8")
    assert (directory / "solutions" / "solution.py").read_text(encoding="utf-8") == "print('answer')"
    assert (directory / "tests" / "test_python_solution.py").exists()


def test_bad_inputs_rejected_with_friendly_errors(tmp_root):
    # Capture-first: with NO title, NO question text, and NO attachments
    # there is nothing to practice - that is the one hard requirement.
    with pytest.raises(CreationError, match="question text"):
        create_practice(tmp_root, title="  ", topics=["x"], languages=["python"])
    with pytest.raises(CreationError, match="language"):
        create_practice(tmp_root, title="T", topics=["x"], languages=["fortran"])
    with pytest.raises(CreationError, match="Difficulty"):
        create_practice(tmp_root, title="T", topics=["x"], languages=["python"],
                        difficulty=9)


def test_capture_defaults_title_and_inbox_topic(tmp_root):
    # Question text only -> derived title + inbox topic.
    s = create_practice(tmp_root, topics=[], languages=["python"],
                        problem_text="Compute the median of a streaming series.\nMore detail.")
    meta = load_yaml(tmp_root.practices_dir / s["dir"] / "metadata.yml")
    assert meta["title"].startswith("Compute the median")
    assert meta["topics"] == ["inbox"]
    # Attachment-only -> title from the filename.
    s2 = create_practice(tmp_root, topics=[], languages=["python"],
                         attachment_names=["sales_report_2026.pdf"])
    meta2 = load_yaml(tmp_root.practices_dir / s2["dir"] / "metadata.yml")
    assert "sales report 2026" in meta2["title"]


def test_attachment_filenames_are_sanitized(tmp_root):
    s = create_practice(tmp_root, title="With files", topics=["statistics"],
                        languages=["python"])
    stored = save_attachment(tmp_root, s["dir"], "My Data (final).csv", b"a,b\n1,2\n")
    assert stored.name == "My-Data-final.csv"
    assert stored.parent.name == "data"


def test_path_traversal_in_attachment_names_is_rejected(tmp_root):
    s = create_practice(tmp_root, title="Evil", topics=["statistics"],
                        languages=["python"])
    # Directory components are stripped, so this lands INSIDE data/ ...
    stored = save_attachment(tmp_root, s["dir"], "..\\..\\escape.csv", b"x")
    assert stored.parent.parent.parent == tmp_root.practices_dir
    # ... and disallowed types are refused outright.
    with pytest.raises(UnsafePathError, match="not allowed"):
        save_attachment(tmp_root, s["dir"], "evil.exe", b"MZ")
    with pytest.raises(UnsafePathError):
        sanitize_filename("...")


def test_ensure_inside_blocks_escapes(tmp_root):
    from pathlib import Path
    with pytest.raises(UnsafePathError):
        ensure_inside(tmp_root.path, Path("../outside.txt"))
    ok = ensure_inside(tmp_root.path, Path("practices"))
    assert ok == tmp_root.practices_dir.resolve()
