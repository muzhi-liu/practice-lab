"""The local Practice Lab web application.

Server-rendered Jinja templates + a little vanilla JavaScript. Binds only to
127.0.0.1 (enforced by the CLI launcher). Every route calls the same service
layer the CLI uses. Write operations are POST-only with Post/Redirect/Get,
so refreshing any page is always safe.
"""
from __future__ import annotations

import datetime as dt
import secrets
from pathlib import Path

from fastapi import FastAPI, Request
# request.form() yields starlette's UploadFile (fastapi's merely subclasses
# it, and depending on the fastapi version isinstance against the fastapi
# class is False) - always check against the starlette base class.
from starlette.datastructures import UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import attempts as attempts_svc
from .. import catalog, creation, doctor, editor, reviewing
from ..config import (Config, ConfigError, default_private_root, load_config,
                      write_config)
from ..paths import UnsafePathError, ensure_inside
from ..schema import MISTAKE_CATEGORIES, dump_yaml, load_yaml

HERE = Path(__file__).resolve().parent

RATING_LABELS = [
    ("again", "Again", "I could not solve it without substantial help"),
    ("hard", "Hard", "Solved, but slowly or with meaningful help"),
    ("good", "Good", "Solved with manageable effort"),
    ("easy", "Easy", "Solved comfortably and independently"),
]
CONFIDENCE_SUGGESTION = {"again": 1, "hard": 2, "good": 4, "easy": 5}


def create_app(config: Config | None = None) -> FastAPI:
    app = FastAPI(title="Practice Lab", docs_url=None, redoc_url=None)
    app.state.config = config or load_config()
    app.state.add_tokens: dict[str, str] = {}   # idempotency: token -> redirect
    templates = Jinja2Templates(directory=str(HERE / "templates"))
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    def cfg() -> Config:
        return app.state.config

    def needs_setup() -> bool:
        return cfg().private_root is None and not cfg().allow_demo_writes

    def _ref(root_key: str, dir_name: str) -> dict:
        root = cfg().root(root_key)
        ensure_inside(root.practices_dir, root.practices_dir / dir_name)
        return catalog.find(cfg(), root_key, dir_name)

    def render(request: Request, name: str, ctx: dict, status_code: int = 200):
        return templates.TemplateResponse(
            request, name, {"config": cfg(), "needs_setup": needs_setup(), **ctx},
            status_code=status_code)

    @app.exception_handler(UnsafePathError)
    async def _unsafe(request: Request, exc: UnsafePathError):
        return HTMLResponse(f"<h1>Blocked</h1><p>{exc}</p>", status_code=400)

    @app.exception_handler(KeyError)
    @app.exception_handler(FileNotFoundError)
    @app.exception_handler(ConfigError)
    async def _not_found(request: Request, exc: Exception):
        return HTMLResponse(
            f"<h1>Not found</h1><p>{exc}</p>"
            '<p><a href="/">Back to the dashboard</a></p>', status_code=404)

    @app.get("/api/ping")
    def ping() -> dict:
        return {"app": "practice-lab", "roots": [r.key for r in cfg().roots]}

    # ------------------------------------------------------------ setup
    @app.get("/setup", response_class=HTMLResponse)
    def setup_form(request: Request):
        return render(request, "setup.html", {
            "suggested_root": str(default_private_root()),
            "detected_editors": doctor.detect_editors(),
            "checks": doctor.run_checks(cfg().editor_command),
            "error": None})

    @app.post("/setup")
    async def setup_submit(request: Request):
        form = await request.form()
        try:
            write_config(
                private_root=str(form.get("private_root", "")),
                editor_command=str(form.get("editor_command") or "code"),
                default_language=str(form.get("default_language") or "python"),
                show_demo=form.get("show_demo") == "on",
                default_minutes=int(form.get("default_minutes") or 30),
                port=cfg().port)
            app.state.config = load_config()
        except (ConfigError, ValueError) as exc:
            return render(request, "setup.html", {
                "suggested_root": str(form.get("private_root", "")) or
                                  str(default_private_root()),
                "detected_editors": doctor.detect_editors(),
                "checks": doctor.run_checks(cfg().editor_command),
                "error": str(exc)}, status_code=400)
        return RedirectResponse("/", status_code=303)

    @app.get("/settings", response_class=HTMLResponse)
    def settings_form(request: Request):
        return render(request, "settings.html", {
            "detected_editors": doctor.detect_editors(),
            "checks": doctor.run_checks(cfg().editor_command),
            "error": None, "saved": False})

    @app.post("/settings")
    async def settings_submit(request: Request):
        form = await request.form()
        new_root = str(form.get("private_root", "")).strip()
        old_root = str(cfg().private_root.path) if cfg().private_root else ""
        try:
            write_config(
                private_root=new_root,
                editor_command=str(form.get("editor_command") or "code"),
                default_language=str(form.get("default_language") or "python"),
                show_demo=form.get("show_demo") == "on",
                default_minutes=int(form.get("default_minutes") or 30),
                port=cfg().port)
            app.state.config = load_config()
        except (ConfigError, ValueError) as exc:
            return render(request, "settings.html", {
                "detected_editors": doctor.detect_editors(),
                "checks": doctor.run_checks(cfg().editor_command),
                "error": str(exc), "saved": False}, status_code=400)
        moved = bool(old_root) and new_root and \
            Path(new_root).resolve() != Path(old_root).resolve()
        return render(request, "settings.html", {
            "detected_editors": doctor.detect_editors(),
            "checks": doctor.run_checks(cfg().editor_command),
            "error": None, "saved": True, "root_changed_from": old_root if moved else ""})

    # ------------------------------------------------------------ dashboard
    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request, topic: str = "", language: str = "",
                  difficulty: str = "", status: str = "", confidence: str = "",
                  mistake: str = "", due: str = "", q: str = ""):
        if needs_setup():
            return RedirectResponse("/setup", status_code=303)
        refs = catalog.load_all(cfg())
        stats = catalog.dashboard_stats(refs)
        pick = catalog.pick_practice_now(refs, cfg().default_language)
        filtered = catalog.apply_filters(
            refs, topic=topic, language=language, difficulty=difficulty,
            status=status, confidence=confidence, mistake=mistake,
            due=due, query=q)
        return render(request, "dashboard.html", {
            "stats": stats, "refs": filtered, "all_count": len(refs),
            "today": dt.date.today().isoformat(), "pick": pick,
            "mistake_categories": MISTAKE_CATEGORIES,
            "filters": {"topic": topic, "language": language,
                        "difficulty": difficulty, "status": status,
                        "confidence": confidence, "mistake": mistake,
                        "due": due, "q": q}})

    @app.get("/random")
    def random_practice():
        import random as _random
        refs = [r for r in catalog.load_all(cfg()) if not r["archived"]]
        if not refs:
            return RedirectResponse("/", status_code=303)
        pick = _random.choice(refs)
        return RedirectResponse(f"/practice/{pick['root']}/{pick['dir']}",
                                status_code=303)

    # ------------------------------------------------------------ practice now
    @app.post("/practice-now")
    def practice_now():
        pick = catalog.pick_practice_now(catalog.load_all(cfg()),
                                         cfg().default_language)
        if pick is None:
            return RedirectResponse("/add", status_code=303)
        ref = pick["ref"]
        if pick["action"] == "continue":
            a = ref["open_attempt"]
            return RedirectResponse(
                f"/session/{ref['root']}/{ref['dir']}/{a['attempt_dir']}?reopen=1",
                status_code=303)
        return _start_attempt(ref, pick["language"])

    def _start_attempt(ref: dict, language: str):
        """Create attempt + launch editor, redirect to the session page.
        If an open attempt already exists, redirect to IT (idempotent)."""
        existing = ref.get("open_attempt")
        if existing:
            return RedirectResponse(
                f"/session/{ref['root']}/{ref['dir']}/{existing['attempt_dir']}",
                status_code=303)
        root = cfg().root(ref["root"])
        if language not in ref["languages"]:
            language = next((l for l in ref["languages"] if l in ("python", "r")),
                            "python")
        attempt = attempts_svc.create_attempt(
            root.path, Path(ref["path"]), ref["id"], ref["title"], language)
        result = editor.launch(cfg().editor_command,
                               Path(attempt["work_file"]), Path(ref["path"]))
        launched = 1 if result["launched"] else 0
        return RedirectResponse(
            f"/session/{ref['root']}/{ref['dir']}/{attempt['attempt_dir']}"
            f"?launched={launched}", status_code=303)

    @app.post("/start/{root_key}/{dir_name}")
    async def start(request: Request, root_key: str, dir_name: str):
        form = await request.form()
        language = str(form.get("language") or cfg().default_language)
        return _start_attempt(_ref(root_key, dir_name), language)

    @app.get("/start/{root_key}/{dir_name}")
    def start_get(root_key: str, dir_name: str):
        """GET never creates attempts (refresh/bookmark safety)."""
        ref = _ref(root_key, dir_name)
        if ref["open_attempt"]:
            return RedirectResponse(
                f"/session/{root_key}/{dir_name}/{ref['open_attempt']['attempt_dir']}",
                status_code=303)
        return RedirectResponse(f"/practice/{root_key}/{dir_name}", status_code=303)

    # ------------------------------------------------------------ session
    @app.get("/session/{root_key}/{dir_name}/{attempt_dir}",
             response_class=HTMLResponse)
    def session(request: Request, root_key: str, dir_name: str,
                attempt_dir: str, launched: int = -1, reopen: int = 0):
        ref = _ref(root_key, dir_name)
        _, meta = attempts_svc.find_attempt(Path(ref["path"]), attempt_dir)
        work_file = Path(ref["path"]) / "attempts" / attempt_dir / "attempt.qmd"
        cmd = editor.build_command(cfg().editor_command, work_file,
                                   Path(ref["path"]))
        return render(request, "session.html", {
            "ref": ref, "attempt": meta, "attempt_dir": attempt_dir,
            "work_file": str(work_file),
            "elapsed_minutes": attempts_svc.elapsed_minutes(meta),
            "launched": launched, "reopen": reopen,
            "editor_ok": editor.editor_available(cfg().editor_command) is not None,
            "command_str": " ".join(f'"{a}"' if " " in a else a for a in cmd)})

    @app.post("/reopen/{root_key}/{dir_name}/{attempt_dir}")
    def reopen(root_key: str, dir_name: str, attempt_dir: str):
        """Reopen the EXISTING attempt file in the editor - never creates."""
        ref = _ref(root_key, dir_name)
        path, meta = attempts_svc.find_attempt(Path(ref["path"]), attempt_dir)
        result = editor.launch(cfg().editor_command, path / "attempt.qmd",
                               Path(ref["path"]))
        launched = 1 if result["launched"] else 0
        return RedirectResponse(
            f"/session/{root_key}/{dir_name}/{attempt_dir}?launched={launched}",
            status_code=303)

    @app.post("/abandon/{root_key}/{dir_name}/{attempt_dir}")
    async def abandon(request: Request, root_key: str, dir_name: str,
                      attempt_dir: str):
        ref = _ref(root_key, dir_name)
        form = await request.form()
        attempts_svc.abandon_attempt(
            cfg().root(root_key).path, Path(ref["path"]), attempt_dir,
            reason=str(form.get("reason", "")))
        return RedirectResponse(f"/practice/{root_key}/{dir_name}",
                                status_code=303)

    # ------------------------------------------------------------ add
    @app.get("/add", response_class=HTMLResponse)
    def add_form(request: Request):
        if needs_setup():
            return RedirectResponse("/setup", status_code=303)
        refs = catalog.load_all(cfg())
        return render(request, "add.html", {
            "error": None, "form_token": secrets.token_urlsafe(16),
            "topics": sorted({t for r in refs for t in r["topics"]
                              if t != "inbox"}),
            "max_file_mb": creation.MAX_FILE_BYTES // (1024 * 1024),
            "max_total_mb": creation.MAX_TOTAL_BYTES // (1024 * 1024)})

    @app.post("/add")
    async def add_submit(request: Request):
        if needs_setup():
            return RedirectResponse("/setup", status_code=303)
        form = await request.form()

        # Idempotency: refresh/back/double-submit of the same form re-uses the
        # already-created practice instead of creating another one.
        token = str(form.get("form_token", ""))
        if token and token in app.state.add_tokens:
            return RedirectResponse(app.state.add_tokens[token], status_code=303)

        root = cfg().private_root or cfg().demo_root
        uploads: list[tuple[str, bytes]] = []
        total = 0
        try:
            for upload in form.getlist("attachments"):
                if isinstance(upload, UploadFile) and upload.filename:
                    data = await upload.read()
                    total += len(data)
                    if total > creation.MAX_TOTAL_BYTES:
                        raise creation.CreationError(
                            f"Attachments exceed the total limit of "
                            f"{creation.MAX_TOTAL_BYTES // (1024 * 1024)} MB.")
                    uploads.append((upload.filename, data))
            summary = creation.create_practice(
                root,
                title=str(form.get("title", "")),
                problem_text=str(form.get("problem_text", "")),
                attachment_names=[n for n, _ in uploads],
                topics=str(form.get("topics", "")).split(","),
                languages=form.getlist("languages") or [cfg().default_language],
                difficulty=int(form.get("difficulty") or 2),
                estimated_minutes=int(form.get("estimated_minutes")
                                      or cfg().default_minutes),
                source=str(form.get("source", "")),
                learning_objectives=str(form.get("learning_objectives", "")),
                prerequisites=[p.strip() for p in
                               str(form.get("prerequisites", "")).split(",")
                               if p.strip()],
                starter_code=str(form.get("starter_code", "")),
                official_solution=str(form.get("official_solution", "")),
                tests_code=str(form.get("tests_code", "")),
                expected_output=str(form.get("expected_output", "")),
                hint1=str(form.get("hint1", "")),
                hint2=str(form.get("hint2", "")),
                review_questions=str(form.get("review_questions", "")))
            for name, data in uploads:
                creation.save_attachment(root, summary["dir"], name, data)
        except (creation.CreationError, UnsafePathError, ValueError) as exc:
            refs = catalog.load_all(cfg())
            return render(request, "add.html", {
                "error": str(exc), "form_token": secrets.token_urlsafe(16),
                "topics": sorted({t for r in refs for t in r["topics"]
                                  if t != "inbox"}),
                "max_file_mb": creation.MAX_FILE_BYTES // (1024 * 1024),
                "max_total_mb": creation.MAX_TOTAL_BYTES // (1024 * 1024)},
                status_code=400)

        if str(form.get("action", "inbox")) == "start":
            ref = catalog.find(cfg(), summary["root"], summary["dir"])
            language = (form.getlist("languages") or [cfg().default_language])[0]
            response = _start_attempt(ref, language)
        else:
            response = RedirectResponse(
                f"/practice/{summary['root']}/{summary['dir']}", status_code=303)
        if token:
            app.state.add_tokens[token] = response.headers["location"]
            if len(app.state.add_tokens) > 200:   # bounded memory
                app.state.add_tokens.pop(next(iter(app.state.add_tokens)))
        return response

    # ------------------------------------------------------------ history/edit
    @app.get("/practice/{root_key}/{dir_name}", response_class=HTMLResponse)
    def practice(request: Request, root_key: str, dir_name: str):
        ref = _ref(root_key, dir_name)
        all_attempts = attempts_svc.list_attempts(Path(ref["path"]))
        completed = [a for a in all_attempts if a.get("completed_at")]
        improvement = None
        if len(completed) >= 2:
            improvement = {
                "first": completed[0], "last": completed[-1],
                "confidence_delta": (completed[-1].get("confidence") or 0)
                                     - (completed[0].get("confidence") or 0),
                "time_delta": (completed[-1].get("time_spent_minutes") or 0)
                               - (completed[0].get("time_spent_minutes") or 0)}
        return render(request, "practice.html", {
            "ref": ref, "attempts": all_attempts, "improvement": improvement})

    @app.get("/edit/{root_key}/{dir_name}", response_class=HTMLResponse)
    def edit_form(request: Request, root_key: str, dir_name: str):
        ref = _ref(root_key, dir_name)
        directory = Path(ref["path"])
        prompt = directory / "prompt.md"
        meta = load_yaml(directory / "metadata.yml")
        return render(request, "edit.html", {
            "ref": ref, "meta": meta,
            "prompt_text": prompt.read_text(encoding="utf-8")
                           if prompt.exists() else "",
            "error": None, "saved": False})

    @app.post("/edit/{root_key}/{dir_name}")
    async def edit_submit(request: Request, root_key: str, dir_name: str):
        ref = _ref(root_key, dir_name)
        root = cfg().root(root_key)
        directory = ensure_inside(root.path, Path(ref["path"]))
        form = await request.form()
        meta = load_yaml(directory / "metadata.yml")
        error = None
        try:
            title = str(form.get("title", "")).strip()
            if title:
                meta["title"] = title
            topics = [t.strip() for t in str(form.get("topics", "")).split(",")
                      if t.strip()]
            meta["topics"] = topics or ["inbox"]
            meta["difficulty"] = int(form.get("difficulty") or meta["difficulty"])
            meta["estimated_minutes"] = int(form.get("estimated_minutes")
                                            or meta["estimated_minutes"])
            meta["source"] = str(form.get("source", ""))
            meta["archived"] = form.get("archived") == "on"
            meta["date_updated"] = dt.date.today().isoformat()
            from ..schema import validate_metadata
            problems = validate_metadata(meta, directory)
            if problems:
                raise ValueError("; ".join(problems))
            dump_yaml(meta, directory / "metadata.yml")
            prompt_text = str(form.get("prompt_text", ""))
            if prompt_text.strip():
                (directory / "prompt.md").write_text(
                    prompt_text.strip() + "\n", encoding="utf-8")
        except (ValueError, UnsafePathError) as exc:
            error = str(exc)
        ref = _ref(root_key, dir_name)
        return render(request, "edit.html", {
            "ref": ref, "meta": load_yaml(directory / "metadata.yml"),
            "prompt_text": str(form.get("prompt_text", "")),
            "error": error, "saved": error is None},
            status_code=400 if error else 200)

    # ------------------------------------------------------------ finish
    @app.get("/finish/{root_key}/{dir_name}/{attempt_dir}",
             response_class=HTMLResponse)
    def finish_form(request: Request, root_key: str, dir_name: str,
                    attempt_dir: str):
        ref = _ref(root_key, dir_name)
        _, meta = attempts_svc.find_attempt(Path(ref["path"]), attempt_dir)
        if meta.get("completed_at"):     # stale link -> show the result page
            return RedirectResponse(
                f"/finished/{root_key}/{dir_name}/{attempt_dir}", status_code=303)
        return render(request, "finish.html", {
            "ref": ref, "attempt": meta, "attempt_dir": attempt_dir,
            "elapsed_minutes": attempts_svc.elapsed_minutes(meta),
            "rating_labels": RATING_LABELS,
            "confidence_suggestion": CONFIDENCE_SUGGESTION,
            "mistake_categories": MISTAKE_CATEGORIES,
            "independence_levels": attempts_svc.INDEPENDENCE_LEVELS,
            "error": None})

    @app.post("/finish/{root_key}/{dir_name}/{attempt_dir}")
    async def finish_submit(request: Request, root_key: str, dir_name: str,
                            attempt_dir: str):
        ref = _ref(root_key, dir_name)
        root = cfg().root(root_key)
        form = await request.form()
        try:
            rating = str(form.get("rating", ""))
            if rating not in reviewing.RATING_RULES:
                raise ValueError(f"Pick a rating ({'/'.join(reviewing.RATING_RULES)}).")
            # Validate + write the attempt FIRST; only then touch the schedule
            # (a rejected form must never advance the review interval).
            progress = reviewing.load_progress(root)
            prev = int(progress["practices"].get(ref["id"], {})
                       .get("interval_days") or 0)
            interval = reviewing.next_interval(rating, prev)
            next_review = (dt.date.today()
                           + dt.timedelta(days=interval)).isoformat()
            _, meta = attempts_svc.find_attempt(Path(ref["path"]), attempt_dir)
            elapsed = attempts_svc.elapsed_minutes(meta)
            attempts_svc.finish_attempt(
                root.path, Path(ref["path"]), attempt_dir,
                rating=rating,
                solved_independently=str(form.get("solved_independently", "")),
                hints_used=int(form.get("hints_used") or 0),
                confidence=int(form.get("confidence")
                               or CONFIDENCE_SUGGESTION[rating]),
                time_spent_minutes=int(form.get("time_spent_minutes") or elapsed),
                mistake_categories=form.getlist("mistake_categories"),
                mistake=str(form.get("mistake", "")),
                lesson=str(form.get("lesson", "")),
                notes=str(form.get("notes", "")),
                solution_opened=form.get("solution_opened") == "on",
                next_review=next_review)
            reviewing.record_review(root, ref["id"], rating)
        except ValueError as exc:
            _, meta = attempts_svc.find_attempt(Path(ref["path"]), attempt_dir)
            return render(request, "finish.html", {
                "ref": ref, "attempt": meta, "attempt_dir": attempt_dir,
                "elapsed_minutes": attempts_svc.elapsed_minutes(meta),
                "rating_labels": RATING_LABELS,
                "confidence_suggestion": CONFIDENCE_SUGGESTION,
                "mistake_categories": MISTAKE_CATEGORIES,
                "independence_levels": attempts_svc.INDEPENDENCE_LEVELS,
                "error": str(exc)}, status_code=400)
        return RedirectResponse(
            f"/finished/{root_key}/{dir_name}/{attempt_dir}", status_code=303)

    @app.get("/finished/{root_key}/{dir_name}/{attempt_dir}",
             response_class=HTMLResponse)
    def finished(request: Request, root_key: str, dir_name: str,
                 attempt_dir: str):
        ref = _ref(root_key, dir_name)
        _, meta = attempts_svc.find_attempt(Path(ref["path"]), attempt_dir)
        refs = catalog.load_all(cfg())
        today = dt.date.today().isoformat()
        next_due = [r for r in refs if not r["archived"] and r["next_review"]
                    and r["next_review"] <= today
                    and not (r["root"] == root_key and r["dir"] == dir_name)]
        return render(request, "finished.html", {
            "ref": ref, "attempt": meta, "attempt_dir": attempt_dir,
            "next_due": min(next_due, key=lambda r: r["next_review"])
                        if next_due else None})

    # ------------------------------------------------------------ review
    @app.get("/review", response_class=HTMLResponse)
    def review_page(request: Request):
        if needs_setup():
            return RedirectResponse("/setup", status_code=303)
        refs = catalog.load_all(cfg())
        return render(request, "review.html", {
            "groups": catalog.review_groups(refs),
            "pick": catalog.pick_practice_now(refs, cfg().default_language)})

    @app.post("/snooze/{root_key}/{dir_name}")
    def snooze(root_key: str, dir_name: str):
        ref = _ref(root_key, dir_name)
        reviewing.snooze(cfg().root(root_key), ref["id"])
        return RedirectResponse("/review", status_code=303)

    @app.post("/archive/{root_key}/{dir_name}")
    async def archive(request: Request, root_key: str, dir_name: str):
        ref = _ref(root_key, dir_name)
        root = cfg().root(root_key)
        directory = ensure_inside(root.path, Path(ref["path"]))
        form = await request.form()
        meta = load_yaml(directory / "metadata.yml")
        meta["archived"] = form.get("unarchive") != "1"
        dump_yaml(meta, directory / "metadata.yml")
        return RedirectResponse(str(form.get("back") or "/review"), status_code=303)

    # ------------------------------------------------------------ mistakes
    @app.get("/mistakes", response_class=HTMLResponse)
    def mistakes(request: Request, category: str = "", topic: str = "",
                 language: str = "", rating: str = "", q: str = ""):
        if needs_setup():
            return RedirectResponse("/setup", status_code=303)
        refs = catalog.load_all(cfg())
        rows = catalog.all_completed_attempts(refs)

        def keep(row: dict) -> bool:
            p = row["practice"]
            if category and category not in row.get("mistake_categories", []):
                return False
            if topic and topic not in p["topics"]:
                return False
            if language and row.get("language") != language:
                return False
            if rating and row.get("rating") != rating:
                return False
            if q:
                blob = " ".join([str(row.get("mistake") or ""),
                                 str(row.get("lesson") or ""),
                                 str(row.get("notes") or ""),
                                 p["title"] or ""]).lower()
                if q.strip().lower() not in blob:
                    return False
            return True

        filtered = [r for r in rows if keep(r)]
        from collections import Counter
        cat_counts = Counter(c for r in rows
                             for c in r.get("mistake_categories", []))
        low_conf_topics = Counter()
        for r in rows:
            if (r.get("confidence") or 3) <= 2:
                low_conf_topics.update(r["practice"]["topics"])
        hint_heavy = Counter()
        for r in rows:
            if int(r.get("hints_used") or 0) > 0:
                hint_heavy[r["practice"]["title"]] += int(r["hints_used"])
        return render(request, "mistakes.html", {
            "rows": filtered, "total": len(rows),
            "cat_counts": cat_counts.most_common(6),
            "low_conf_topics": low_conf_topics.most_common(5),
            "hint_heavy": hint_heavy.most_common(5),
            "mistake_categories": MISTAKE_CATEGORIES,
            "topics": sorted({t for r in refs for t in r["topics"]}),
            "filters": {"category": category, "topic": topic,
                        "language": language, "rating": rating, "q": q}})

    return app
