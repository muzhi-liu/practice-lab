"""First-run setup, self-contained attempts, session safety, abandon."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from practice_lab import attempts as attempts_svc
from practice_lab import catalog, editor
from practice_lab.config import (CONFIG_FILENAME, Config, ContentRoot,
                                 load_config)
from practice_lab.creation import create_practice
from practice_lab.webapp import create_app

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(config, monkeypatch):
    monkeypatch.setattr(editor.shutil, "which", lambda c: None)
    return TestClient(create_app(config))


# ------------------------------------------------------------------- setup --

def test_first_run_redirects_to_setup_and_wizard_writes_config(tmp_path, monkeypatch):
    monkeypatch.setattr(editor.shutil, "which", lambda c: None)
    # A repo-like dir with no config file and no private root:
    (tmp_path / "practices").mkdir()
    (tmp_path / "templates").mkdir()
    import practice_lab.config as cfgmod
    monkeypatch.setattr(cfgmod, "REPO_ROOT", tmp_path)
    bare = load_config(tmp_path)
    assert bare.private_root is None
    app = create_app(bare)

    c = TestClient(app)
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/setup"
    assert c.get("/setup").status_code == 200
    # Quick Add is refused until setup completes (no silent demo writes).
    assert c.get("/add", follow_redirects=False).headers["location"] == "/setup"
    r = c.post("/add", data={"problem_text": "x", "languages": ["python"]},
               follow_redirects=False)
    assert r.headers["location"] == "/setup"

    private = tmp_path / "my content"
    r = c.post("/setup", data={
        "private_root": str(private), "editor_command": "code",
        "default_language": "r", "show_demo": "on", "default_minutes": "25"},
        follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert (tmp_path / CONFIG_FILENAME).exists()
    reloaded = load_config(tmp_path)
    assert reloaded.private_root.path == private.resolve() or \
           reloaded.private_root.path == private
    assert reloaded.default_language == "r"
    assert reloaded.default_minutes == 25
    assert (private / "practices").is_dir()


def test_setup_rejects_relative_path_with_friendly_error(tmp_path, monkeypatch):
    (tmp_path / "practices").mkdir()
    import practice_lab.config as cfgmod
    monkeypatch.setattr(cfgmod, "REPO_ROOT", tmp_path)
    app = create_app(load_config(tmp_path))
    c = TestClient(app)
    r = c.post("/setup", data={"private_root": "relative/path",
                               "editor_command": "code",
                               "default_language": "python"})
    assert r.status_code == 400 and "absolute" in r.text.lower()
    assert not (tmp_path / CONFIG_FILENAME).exists()


def test_doctor_checks_report_all_four_tools():
    from practice_lab.doctor import run_checks
    names = [c.name for c in run_checks("code")]
    assert any("editor" in n for n in names)
    assert "python" in names and "quarto" in names and "r" in names


# -------------------------------------------------- self-contained attempts --

@pytest.fixture()
def rich_practice(tmp_root):
    s = create_practice(
        tmp_root, title="Rich question", topics=["statistics"],
        languages=["python"],
        problem_text="Given a CSV of orders, compute the weekly totals.",
        starter_code="orders = load_orders()",
        official_solution="SECRET_ANSWER_MARKER = 42")
    directory = tmp_root.practices_dir / s["dir"]
    (directory / "data").mkdir(exist_ok=True)
    (directory / "data" / "diagram.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    (directory / "data" / "orders.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (directory / "data" / "spec.pdf").write_bytes(b"%PDF-1.4 fake")
    return directory, s["id"]


def test_attempt_contains_prompt_starter_and_assets(tmp_root, rich_practice):
    directory, pid = rich_practice
    a = attempts_svc.create_attempt(tmp_root.path, directory, pid,
                                    "Rich question", "python")
    body = Path(a["work_file"]).read_text(encoding="utf-8")
    assert "compute the weekly totals" in body          # full prompt inline
    assert "orders = load_orders()" in body             # starter code
    assert "![diagram.png](../../data/diagram.png)" in body   # image inline
    assert "[spec.pdf](../../data/spec.pdf)" in body          # doc linked
    assert "orders.csv" in body and "Available data files" in body
    assert "TODO: start here" in body
    # The official solution is never copied into the attempt.
    assert "SECRET_ANSWER_MARKER" not in body
    # The relative paths must resolve from inside the attempt folder.
    attempt_dir = Path(a["attempt_path"])
    assert (attempt_dir / "../../data/diagram.png").resolve().exists()
    assert (attempt_dir / "../../data/orders.csv").resolve().exists()


def test_old_practice_without_prompt_md_still_works(tmp_root):
    s = create_practice(tmp_root, title="Old style", topics=["statistics"],
                        languages=["python"], problem_text="The old prompt text.")
    directory = tmp_root.practices_dir / s["dir"]
    (directory / "prompt.md").unlink()          # simulate an old practice
    a = attempts_svc.create_attempt(tmp_root.path, directory, s["id"],
                                    "Old style", "python")
    body = Path(a["work_file"]).read_text(encoding="utf-8")
    assert "The old prompt text." in body       # extracted from python.qmd


# -------------------------------------------------------- session safety ----

def _add_and_start(client, title="Session safety"):
    r = client.post("/add", data={
        "title": title, "problem_text": "x", "topics": "statistics",
        "languages": ["python"], "action": "start"}, follow_redirects=False)
    return r.headers["location"]


def test_get_start_never_creates_attempt(client, config):
    session_url = _add_and_start(client, "No GET create")
    ref = next(r for r in catalog.load_all(config) if r["title"] == "No GET create")
    assert ref["attempt_count"] == 1
    # GET /start redirects to the open session without creating anything.
    r = client.get(f"/start/{ref['root']}/{ref['dir']}", follow_redirects=False)
    assert r.status_code == 303 and "/session/" in r.headers["location"]
    ref = next(r_ for r_ in catalog.load_all(config) if r_["title"] == "No GET create")
    assert ref["attempt_count"] == 1
    # Refreshing the session page is safe too.
    for _ in range(3):
        assert client.get(session_url).status_code == 200
    ref = next(r_ for r_ in catalog.load_all(config) if r_["title"] == "No GET create")
    assert ref["attempt_count"] == 1


def test_double_start_post_reuses_open_attempt(client, config):
    _add_and_start(client, "Double start")
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Double start")
    r1 = client.post(f"/start/{ref['root']}/{ref['dir']}",
                     data={"language": "python"}, follow_redirects=False)
    r2 = client.post(f"/start/{ref['root']}/{ref['dir']}",
                     data={"language": "python"}, follow_redirects=False)
    assert r1.headers["location"] == r2.headers["location"]
    ref = next(r_ for r_ in catalog.load_all(config) if r_["title"] == "Double start")
    assert ref["attempt_count"] == 1


def test_add_form_token_makes_create_and_start_idempotent(client, config):
    token = "tok-abc-123"
    data = {"title": "Idempotent add", "problem_text": "x",
            "topics": "statistics", "languages": ["python"],
            "action": "start", "form_token": token}
    r1 = client.post("/add", data=data, follow_redirects=False)
    r2 = client.post("/add", data=data, follow_redirects=False)  # browser retry
    assert r1.headers["location"] == r2.headers["location"]
    matches = [r for r in catalog.load_all(config) if r["title"] == "Idempotent add"]
    assert len(matches) == 1 and matches[0]["attempt_count"] == 1


def test_reopen_launches_existing_file_without_new_attempt(client, config,
                                                           monkeypatch):
    _add_and_start(client, "Reopen me")
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Reopen me")
    a = ref["open_attempt"]
    calls = []
    monkeypatch.setattr(editor, "launch",
                        lambda cmd, wf, pd: calls.append(str(wf)) or
                        {"launched": True, "command": [], "error": None})
    r = client.post(f"/reopen/{ref['root']}/{ref['dir']}/{a['attempt_dir']}",
                    follow_redirects=False)
    assert r.status_code == 303
    assert calls and calls[0].endswith("attempt.qmd")
    assert a["attempt_dir"] in calls[0]
    ref = next(r_ for r_ in catalog.load_all(config) if r_["title"] == "Reopen me")
    assert ref["attempt_count"] == 1


def test_abandon_preserves_history_and_frees_the_practice(client, config):
    _add_and_start(client, "Abandon me")
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Abandon me")
    a = ref["open_attempt"]
    r = client.post(f"/abandon/{ref['root']}/{ref['dir']}/{a['attempt_dir']}",
                    data={"reason": "out of time"}, follow_redirects=False)
    assert r.status_code == 303
    all_attempts = attempts_svc.list_attempts(Path(ref["path"]))
    assert len(all_attempts) == 1
    assert all_attempts[0]["abandoned_at"] and \
           all_attempts[0]["abandon_reason"] == "out of time"
    assert all_attempts[0]["completed_at"] is None
    ref = next(r_ for r_ in catalog.load_all(config) if r_["title"] == "Abandon me")
    assert ref["open_attempt"] is None       # no longer "in progress"
    assert ref["next_review"] is None        # no review was recorded
    # a new attempt can start and prior files stay
    client.post(f"/start/{ref['root']}/{ref['dir']}", data={"language": "python"})
    assert len(attempts_svc.list_attempts(Path(ref["path"]))) == 2


def test_elapsed_minutes_and_manual_override(tmp_root, client, config):
    s = create_practice(tmp_root, title="Timed", topics=["statistics"],
                        languages=["python"], problem_text="x")
    directory = tmp_root.practices_dir / s["dir"]
    started = dt.datetime.now() - dt.timedelta(minutes=42)
    a = attempts_svc.create_attempt(tmp_root.path, directory, s["id"],
                                    "Timed", "python", now=started)
    assert attempts_svc.elapsed_minutes(a) in (41, 42, 43)
    # The finish form prefills the computed value...
    r = client.get(f"/finish/private/{s['dir']}/{a['attempt_dir']}")
    assert 'name="time_spent_minutes"' in r.text and 'value="42"' in r.text \
        or 'value="41"' in r.text or 'value="43"' in r.text
    # ...and a manual override wins.
    client.post(f"/finish/private/{s['dir']}/{a['attempt_dir']}", data={
        "rating": "good", "solved_independently": "independent",
        "hints_used": "0", "confidence": "4", "time_spent_minutes": "55",
        "mistake": "", "lesson": ""})
    done = attempts_svc.list_attempts(directory)[-1]
    assert done["time_spent_minutes"] == 55


def test_web_upload_reaches_data_and_attempt_embeds_it(client, config):
    """Regression: multipart uploads must survive the web route (starlette
    UploadFile isinstance bug) and make the attempt self-contained."""
    resp = client.post("/add", data={
        "problem_text": "Read the attached table and plot it.",
        "topics": "statistics", "languages": ["python"], "action": "start"},
        files=[("attachments", ("scatter plot.png", b"\x89PNG\r\n\x1a\nfake",
                                "image/png")),
               ("attachments", ("table.csv", b"a,b\n1,2\n", "text/csv"))],
        follow_redirects=False)
    assert resp.status_code == 303 and "/session/" in resp.headers["location"]
    ref = next(r for r in catalog.load_all(config)
               if r["title"].startswith("Read the attached table"))
    data_dir = Path(ref["path"]) / "data"
    names = sorted(p.name for p in data_dir.iterdir())
    assert "scatter-plot.png" in names and "table.csv" in names
    body = Path(ref["open_attempt"]["work_file"]).read_text(encoding="utf-8")
    assert "![scatter-plot.png](../../data/scatter-plot.png)" in body
    assert "table.csv" in body


def test_attachment_only_capture_works(client, config):
    """A screenshot alone is a valid question (title derived from filename)."""
    resp = client.post("/add", data={
        "topics": "", "languages": ["python"], "action": "inbox"},
        files=[("attachments", ("regression_homework.png",
                                b"\x89PNG\r\n\x1a\nfake", "image/png"))],
        follow_redirects=False)
    assert resp.status_code == 303, resp.text
    ref = next(r for r in catalog.load_all(config)
               if "regression homework" in (r["title"] or ""))
    assert ref["inbox"]


def test_upload_size_limit_enforced_on_web_route(client):
    big = b"x" * (21 * 1024 * 1024)   # over the 20 MB per-file limit
    resp = client.post("/add", data={
        "problem_text": "big file", "topics": "statistics",
        "languages": ["python"], "action": "inbox"},
        files=[("attachments", ("big.csv", big, "text/csv"))])
    assert resp.status_code == 400 and "limit" in resp.text


def test_prompt_extraction_when_problem_statement_is_last_section(tmp_root):
    directory = tmp_root.practices_dir / "stat-099-legacy-tail"
    directory.mkdir(parents=True)
    (directory / "python.qmd").write_text(
        "---\ntitle: x\n---\n\n## Problem statement\n\nThe tail-end prompt.\n",
        encoding="utf-8")
    from practice_lab.attempts import extract_problem_statement
    assert extract_problem_statement(directory, "python") == "The tail-end prompt."


def test_stale_finish_link_redirects_to_result_page(client, config):
    client.post("/add", data={"title": "Stale finish", "problem_text": "x",
                              "topics": "statistics", "languages": ["python"],
                              "action": "start"})
    ref = next(r for r in catalog.load_all(config) if r["title"] == "Stale finish")
    ad = ref["open_attempt"]["attempt_dir"]
    client.post(f"/finish/{ref['root']}/{ref['dir']}/{ad}", data={
        "rating": "good", "solved_independently": "independent",
        "hints_used": "0", "confidence": "4", "time_spent_minutes": "5",
        "mistake": "", "lesson": ""})
    r = client.get(f"/finish/{ref['root']}/{ref['dir']}/{ad}",
                   follow_redirects=False)
    assert r.status_code == 303 and "/finished/" in r.headers["location"]
