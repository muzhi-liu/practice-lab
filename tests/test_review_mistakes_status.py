"""Review page, snooze, archive, mistakes aggregation, search, computed
status, and the post-completion next-due flow."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from practice_lab import attempts as attempts_svc
from practice_lab import catalog, editor, reviewing
from practice_lab.creation import create_practice
from practice_lab.webapp import create_app


@pytest.fixture()
def client(config, monkeypatch):
    monkeypatch.setattr(editor.shutil, "which", lambda c: None)
    return TestClient(create_app(config))


def _finish(client, ref, attempt_dir, **over):
    data = {"rating": "good", "solved_independently": "independent",
            "hints_used": "0", "confidence": "4", "time_spent_minutes": "10",
            "mistake": "", "lesson": "", **over}
    if "mistake_categories" in over:
        data["mistake_categories"] = over["mistake_categories"]
    return client.post(
        f"/finish/{ref['root']}/{ref['dir']}/{attempt_dir}", data=data,
        follow_redirects=False)


def _mk(client, config, title, **finish_over):
    client.post("/add", data={"title": title, "problem_text": "x",
                              "topics": "statistics", "languages": ["python"],
                              "action": "start"})
    ref = next(r for r in catalog.load_all(config) if r["title"] == title)
    if finish_over is not None:
        _finish(client, ref, ref["open_attempt"]["attempt_dir"], **finish_over)
    return next(r for r in catalog.load_all(config) if r["title"] == title)


def test_snooze_moves_date_without_counting_a_review(client, config, tmp_root):
    ref = _mk(client, config, "Snoozable", rating="again")   # due tomorrow
    before = reviewing.load_progress(tmp_root)["practices"][ref["id"]]
    hist_len = len(before["history"])
    r = client.post(f"/snooze/{ref['root']}/{ref['dir']}", follow_redirects=False)
    assert r.status_code == 303
    after = reviewing.load_progress(tmp_root)["practices"][ref["id"]]
    assert after["next_review"] == (dt.date.today()
                                    + dt.timedelta(days=1)).isoformat()
    assert len(after["history"]) == hist_len          # NOT a completion
    assert after["interval_days"] == before["interval_days"]


def test_archive_removes_from_queues_but_not_search(client, config, tmp_root):
    ref = _mk(client, config, "Archivable", rating="again")
    # make it due today so it would appear in queues
    progress = reviewing.load_progress(tmp_root)
    progress["practices"][ref["id"]]["next_review"] = dt.date.today().isoformat()
    reviewing.save_progress(tmp_root, progress)
    client.post(f"/archive/{ref['root']}/{ref['dir']}", data={"back": "/review"})
    refs = catalog.load_all(config)
    me = next(r for r in refs if r["title"] == "Archivable")
    assert me["archived"] and me["status"] == "archived"
    stats = catalog.dashboard_stats(refs)
    assert all(r["dir"] != me["dir"] for r in stats["due"])
    groups = catalog.review_groups(refs)
    assert all(r["dir"] != me["dir"]
               for grp in groups.values() for r in grp)
    # still findable via search
    assert any(r["dir"] == me["dir"]
               for r in catalog.apply_filters(refs, query="archivable"))
    # picker never chooses it
    pick = catalog.pick_practice_now(refs)
    assert pick is None or pick["ref"]["dir"] != me["dir"]


def test_computed_status_rules(client, config, tmp_root):
    fresh = _mk(client, config, "Status new", **{})  # finish immediately? no ->
    # 'Status new' got finished with default good above; make a truly new one:
    client.post("/add", data={"title": "Never touched", "problem_text": "x",
                              "topics": "statistics", "languages": ["python"],
                              "action": "inbox"})
    refs = catalog.load_all(config)
    assert next(r for r in refs if r["title"] == "Never touched")["status"] == "new"
    hard = _mk(client, config, "Rated hard", rating="hard")
    assert hard["status"] == "learning"
    good = _mk(client, config, "Rated good", rating="good")
    assert good["status"] == "review"


def test_mastered_requires_two_independent_good_runs(client, config, tmp_root):
    ref = _mk(client, config, "Mastery track", rating="easy", confidence="5")
    # second easy attempt
    client.post(f"/start/{ref['root']}/{ref['dir']}", data={"language": "python"})
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Mastery track")
    _finish(client, ref, ref["open_attempt"]["attempt_dir"],
            rating="easy", confidence="5")
    # interval after easy,easy = 21 then 42 -> >= 21 satisfied
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Mastery track")
    assert ref["status"] == "mastered"


def test_search_finds_prompt_mistakes_and_lessons(client, config):
    _mk(client, config, "Weekly totals question",
        mistake="confused groupby keys", lesson="check the index first")
    refs = catalog.load_all(config)
    # search by prompt text (problem_text was 'x' - search by title instead,
    # then by mistake and lesson which live in attempts)
    assert catalog.apply_filters(refs, query="groupby keys")
    assert catalog.apply_filters(refs, query="check the index")
    # prompt text search: make one with distinctive prompt
    client.post("/add", data={"title": "Prompt search", "topics": "statistics",
                              "problem_text": "Estimate the heteroskedasticity-robust variance.",
                              "languages": ["python"], "action": "inbox"})
    refs = catalog.load_all(config)
    assert catalog.apply_filters(refs, query="heteroskedasticity-robust")


def test_mistakes_page_aggregates_and_filters(client, config):
    _mk(client, config, "Mistake source", rating="hard",
        mistake="used a naive join", lesson="always check row counts",
        mistake_categories=["join-logic"])
    r = client.get("/mistakes")
    assert r.status_code == 200
    assert "used a naive join" in r.text and "always check row counts" in r.text
    assert "join-logic" in r.text
    r = client.get("/mistakes?category=join-logic")
    assert "used a naive join" in r.text
    r = client.get("/mistakes?category=leakage")
    assert "used a naive join" not in r.text
    r = client.get("/mistakes?q=row+counts")
    assert "always check row counts" in r.text


def test_review_page_groups_and_next_due(client, config, tmp_root):
    overdue = _mk(client, config, "Overdue one", rating="good")
    progress = reviewing.load_progress(tmp_root)
    progress["practices"][overdue["id"]]["next_review"] = (
        dt.date.today() - dt.timedelta(days=3)).isoformat()
    reviewing.save_progress(tmp_root, progress)
    r = client.get("/review")
    assert r.status_code == 200 and "Overdue one" in r.text
    assert "Start next due" in r.text or "Continue:" in r.text
    # practice-now picks the overdue one
    pick = catalog.pick_practice_now(catalog.load_all(config))
    assert pick["ref"]["title"] == "Overdue one" and pick["action"] == "start"


def test_finished_page_offers_next_due(client, config, tmp_root):
    other = _mk(client, config, "Due other", rating="good")
    progress = reviewing.load_progress(tmp_root)
    progress["practices"][other["id"]]["next_review"] = (
        dt.date.today() - dt.timedelta(days=1)).isoformat()
    reviewing.save_progress(tmp_root, progress)
    # finish a different practice and land on the result page
    client.post("/add", data={"title": "Just finished", "problem_text": "x",
                              "topics": "statistics", "languages": ["python"],
                              "action": "start"})
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Just finished")
    resp = _finish(client, ref, ref["open_attempt"]["attempt_dir"])
    assert resp.status_code == 303 and "/finished/" in resp.headers["location"]
    page = client.get(resp.headers["location"])
    assert "Start next due review" in page.text and "Due other" in page.text
    assert "next review" in page.text.lower()
