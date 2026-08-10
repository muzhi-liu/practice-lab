"""Web routes (dashboard, add, start, finish), filtering, and the strict
public/private build separation."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from practice_lab import catalog, editor
from practice_lab.creation import create_practice
from practice_lab.webapp import create_app

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(config, monkeypatch):
    # Never launch a real editor from tests.
    monkeypatch.setattr(editor.shutil, "which", lambda c: None)
    return TestClient(create_app(config))


def test_dashboard_renders(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Practice" in resp.text and "Add question" in resp.text


def test_add_question_without_terminal_then_start_flow(client, config):
    resp = client.post("/add", data={
        "title": "Web-created question", "problem_text": "Do the thing.",
        "topics": "statistics", "languages": ["python"], "action": "start",
    }, follow_redirects=False)
    assert resp.status_code == 303
    session_url = resp.headers["location"]
    # Create-and-start goes straight to the refresh-safe session page (PRG).
    assert session_url.startswith("/session/private/")
    assert "launched=0" in session_url  # editor unavailable in tests

    resp = client.get(session_url)
    assert resp.status_code == 200
    # editor unavailable -> fallback UI with path + copy buttons
    assert "Copy path" in resp.text and "Copy command" in resp.text

    refs = catalog.load_all(config)
    created = [r for r in refs if r["title"] == "Web-created question"]
    assert created and created[0]["root"] == "private"
    assert created[0]["attempt_count"] == 1


def test_finish_updates_due_queue_immediately(client, config):
    client.post("/add", data={
        "title": "Finish me", "problem_text": "x", "topics": "statistics",
        "languages": ["python"], "action": "start"}, follow_redirects=True)
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Finish me")
    attempt_dir = ref["open_attempt"]["attempt_dir"]

    resp = client.post(f"/finish/{ref['root']}/{ref['dir']}/{attempt_dir}", data={
        "rating": "good", "solved_independently": "independent",
        "hints_used": "0", "confidence": "4", "time_spent_minutes": "20",
        "mistake_categories": ["wrong-api"], "mistake": "used apply",
        "lesson": "vectorize"}, follow_redirects=False)
    assert resp.status_code == 303

    ref2 = next(r for r in catalog.load_all(config) if r["title"] == "Finish me")
    assert ref2["open_attempt"] is None
    assert ref2["next_review"] is not None          # scheduled
    assert ref2["last_mistake"] == "used apply"     # dashboard sees it at once
    assert "wrong-api" in ref2["mistake_categories"]


def test_dashboard_filters(config):
    create_practice(config.private_root, title="Py stats", topics=["statistics"],
                    languages=["python"])
    create_practice(config.private_root, title="R joins", topics=["joins"],
                    languages=["r"], difficulty=4)
    refs = catalog.load_root_practices(config.private_root)
    assert len(catalog.apply_filters(refs, topic="joins")) == 1
    assert len(catalog.apply_filters(refs, language="python")) == 1
    assert len(catalog.apply_filters(refs, difficulty="4")) == 1
    assert len(catalog.apply_filters(refs, query="joins")) == 1
    assert len(catalog.apply_filters(refs, due="never")) == 2
    assert len(catalog.apply_filters(refs, due="due")) == 0


def test_path_traversal_in_urls_is_blocked(client):
    resp = client.get("/practice/private/..%2F..%2Fsecrets")
    assert resp.status_code in (400, 404)


def test_public_build_never_reads_private_root(tmp_path):
    """Strict separation: the public pipeline reads ONLY the demo root.

    We point a config file at a private root containing a practice with a
    distinctive name, run the PUBLIC dashboard builder, and prove the name
    never appears in the generated public JSON.
    """
    private = tmp_path / "secret-content"
    from practice_lab.config import _init_content_root, ContentRoot
    _init_content_root(private)
    create_practice(ContentRoot("private", private, "x"),
                    title="SECRET-PRIVATE-TITLE", topics=["statistics"],
                    languages=["python"])

    cfg_file = REPO / ".practice-lab.local.toml"
    existed = cfg_file.exists()
    backup = cfg_file.read_text(encoding="utf-8") if existed else None
    cfg_file.write_text(
        f'[content]\nprivate_root = "{private.as_posix()}"\n', encoding="utf-8")
    try:
        proc = subprocess.run(
            [sys.executable, str(REPO / "tools" / "build_dashboard.py")],
            capture_output=True, text=True, cwd=REPO)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        public_json = (REPO / "assets" / "data" / "practices.json").read_text(encoding="utf-8")
        assert "SECRET-PRIVATE-TITLE" not in public_json
        assert "secret-content" not in public_json
    finally:
        if existed:
            cfg_file.write_text(backup, encoding="utf-8")
        else:
            cfg_file.unlink(missing_ok=True)
        # regenerate public data from the demo root alone
        subprocess.run([sys.executable, str(REPO / "tools" / "build_dashboard.py")],
                       cwd=REPO, capture_output=True)


def test_rejected_finish_never_advances_the_schedule(client, config):
    """Regression: a 400 finish (double-submit or invalid value) must leave
    progress.yml untouched - no doubled intervals, no duplicate history."""
    from practice_lab.reviewing import load_progress

    client.post("/add", data={
        "title": "Schedule guard", "problem_text": "x", "topics": "statistics",
        "languages": ["python"], "action": "start"}, follow_redirects=True)
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Schedule guard")
    attempt_dir = ref["open_attempt"]["attempt_dir"]
    good = {"rating": "good", "solved_independently": "independent",
            "hints_used": "0", "confidence": "4", "time_spent_minutes": "10",
            "mistake": "", "lesson": ""}

    assert client.post(f"/finish/{ref['root']}/{ref['dir']}/{attempt_dir}",
                       data=good, follow_redirects=False).status_code == 303
    entry = load_progress(config.private_root)["practices"][ref["id"]]
    assert entry["interval_days"] == 7 and len(entry["history"]) == 1

    # double-submit -> 400, schedule unchanged
    assert client.post(f"/finish/{ref['root']}/{ref['dir']}/{attempt_dir}",
                       data=good).status_code == 400
    entry = load_progress(config.private_root)["practices"][ref["id"]]
    assert entry["interval_days"] == 7 and len(entry["history"]) == 1

    # new attempt finished with an invalid confidence -> 400, schedule unchanged
    client.post(f"/start/{ref['root']}/{ref['dir']}",
                data={"language": "python"}, follow_redirects=True)
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Schedule guard")
    bad = dict(good, confidence="9")
    assert client.post(
        f"/finish/{ref['root']}/{ref['dir']}/{ref['open_attempt']['attempt_dir']}",
        data=bad).status_code == 400
    entry = load_progress(config.private_root)["practices"][ref["id"]]
    assert entry["interval_days"] == 7 and len(entry["history"]) == 1


def test_unknown_practice_or_root_returns_404_not_500(client):
    assert client.get("/practice/demo/no-such-practice").status_code == 404
    assert client.get("/practice/nosuchroot/anything").status_code == 404
    assert client.get("/start/demo/no-such-practice").status_code == 404
    assert client.get(
        "/finish/demo/ml-001-train-validation-split/999-bogus").status_code == 404
