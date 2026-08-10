"""Attempt lifecycle, preservation of history, and review scheduling."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from practice_lab.attempts import (create_attempt, finish_attempt, list_attempts)
from practice_lab.creation import create_practice
from practice_lab.reviewing import (due_entries, load_progress, next_interval,
                                    record_review)


@pytest.fixture()
def practice(tmp_root):
    s = create_practice(tmp_root, title="Sample", topics=["statistics"],
                        languages=["python", "r"])
    return tmp_root.practices_dir / s["dir"], s["id"]


def test_fresh_attempt_created_with_starter_file(tmp_root, practice):
    directory, pid = practice
    a = create_attempt(tmp_root.path, directory, pid, "Sample", "python")
    work = Path(a["work_file"])
    assert work.exists() and work.name == "attempt.qmd"
    body = work.read_text(encoding="utf-8")
    assert "TODO" in body and "{python}" in body
    assert a["completed_at"] is None


def test_repractice_preserves_all_prior_attempts(tmp_root, practice):
    directory, pid = practice
    t0 = dt.datetime(2026, 8, 10, 9, 0, 0)
    first = create_attempt(tmp_root.path, directory, pid, "Sample", "python", now=t0)
    Path(first["work_file"]).write_text("MY PRECIOUS WORK", encoding="utf-8")
    second = create_attempt(tmp_root.path, directory, pid, "Sample", "r",
                            now=t0 + dt.timedelta(hours=1))
    assert first["attempt_dir"] != second["attempt_dir"]
    assert Path(first["work_file"]).read_text(encoding="utf-8") == "MY PRECIOUS WORK"
    assert len(list_attempts(directory)) == 2


def test_finish_records_everything_and_refuses_double_finish(tmp_root, practice):
    directory, pid = practice
    a = create_attempt(tmp_root.path, directory, pid, "Sample", "python")
    meta = finish_attempt(
        tmp_root.path, directory, a["attempt_dir"],
        rating="hard", solved_independently="small-hint", hints_used=1,
        confidence=2, time_spent_minutes=25,
        mistake_categories=["join-logic"], mistake="Duplicated rows",
        lesson="Check nrow after joins", solution_opened=True,
        next_review="2026-08-13")
    assert meta["completed_at"] and meta["rating"] == "hard"
    assert meta["solution_opened"] is True
    with pytest.raises(ValueError, match="already completed"):
        finish_attempt(tmp_root.path, directory, a["attempt_dir"],
                       rating="good", solved_independently="independent",
                       hints_used=0, confidence=3, time_spent_minutes=5,
                       mistake_categories=[], mistake="", lesson="")


def test_finish_validates_inputs(tmp_root, practice):
    directory, pid = practice
    a = create_attempt(tmp_root.path, directory, pid, "Sample", "python")
    with pytest.raises(ValueError, match="mistake categories"):
        finish_attempt(tmp_root.path, directory, a["attempt_dir"],
                       rating="good", solved_independently="independent",
                       hints_used=0, confidence=3, time_spent_minutes=5,
                       mistake_categories=["made-up-category"], mistake="", lesson="")


def test_schedule_arithmetic():
    assert next_interval("again", 30) == 1
    assert next_interval("hard", 30) == 3
    assert next_interval("good", 0) == 7
    assert next_interval("good", 10) == 20
    assert next_interval("easy", 0) == 21
    assert next_interval("easy", 60) == 90  # capped


def test_record_review_updates_progress_and_due(tmp_root, practice):
    _, pid = practice
    today = dt.date(2026, 8, 10)
    entry = record_review(tmp_root, pid, "good", today=today)
    assert entry["next_review"] == "2026-08-17"
    progress = load_progress(tmp_root)
    assert progress["practices"][pid]["history"][-1]["rating"] == "good"
    assert due_entries(tmp_root, today=dt.date(2026, 8, 17))[0]["id"] == pid
    assert due_entries(tmp_root, today=dt.date(2026, 8, 16)) == []
