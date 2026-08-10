"""The local Practice Lab web application.

Server-rendered Jinja templates + a little vanilla JavaScript. Binds only to
127.0.0.1 (enforced by the CLI launcher). Every route goes through the same
service layer the CLI uses.
"""
from __future__ import annotations

import datetime as dt
import random
from pathlib import Path

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import attempts as attempts_svc
from .. import catalog, creation, editor, reviewing
from ..config import Config, ConfigError, load_config
from ..paths import UnsafePathError, ensure_inside
from ..schema import MISTAKE_CATEGORIES

HERE = Path(__file__).resolve().parent


def create_app(config: Config | None = None) -> FastAPI:
    config = config or load_config()
    app = FastAPI(title="Practice Lab", docs_url=None, redoc_url=None)
    app.state.config = config
    templates = Jinja2Templates(directory=str(HERE / "templates"))
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    def _ref(root_key: str, dir_name: str) -> dict:
        """Resolve and safety-check a practice reference from URL parts."""
        root = config.root(root_key)
        ensure_inside(root.practices_dir, root.practices_dir / dir_name)
        return catalog.find(config, root_key, dir_name)

    @app.exception_handler(UnsafePathError)
    async def _unsafe(request: Request, exc: UnsafePathError):
        return HTMLResponse(f"<h1>Blocked</h1><p>{exc}</p>", status_code=400)

    # Stale bookmarks or renamed folders should be a 404 page, not a crash.
    @app.exception_handler(KeyError)
    @app.exception_handler(FileNotFoundError)
    @app.exception_handler(ConfigError)
    async def _not_found(request: Request, exc: Exception):
        return HTMLResponse(
            f"<h1>Not found</h1><p>{exc}</p>"
            '<p><a href="/">Back to the dashboard</a></p>', status_code=404)

    @app.get("/api/ping")
    def ping() -> dict:
        return {"app": "practice-lab", "roots": [r.key for r in config.roots]}

    # ------------------------------------------------------------ dashboard
    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request, topic: str = "", language: str = "",
                  difficulty: str = "", status: str = "", confidence: str = "",
                  mistake: str = "", due: str = "", q: str = ""):
        refs = catalog.load_all(config)
        stats = catalog.dashboard_stats(refs)
        filtered = catalog.apply_filters(
            refs, topic=topic, language=language, difficulty=difficulty,
            status=status, confidence=confidence, mistake=mistake,
            due=due, query=q)
        return templates.TemplateResponse(request, "dashboard.html", {
            "config": config, "stats": stats, "refs": filtered,
            "all_count": len(refs), "today": dt.date.today().isoformat(),
            "mistake_categories": MISTAKE_CATEGORIES,
            "filters": {"topic": topic, "language": language,
                        "difficulty": difficulty, "status": status,
                        "confidence": confidence, "mistake": mistake,
                        "due": due, "q": q},
        })

    @app.get("/random")
    def random_practice():
        refs = catalog.load_all(config)
        if not refs:
            return RedirectResponse("/", status_code=303)
        pick = random.choice(refs)
        return RedirectResponse(f"/practice/{pick['root']}/{pick['dir']}",
                                status_code=303)

    # ------------------------------------------------------------ add
    @app.get("/add", response_class=HTMLResponse)
    def add_form(request: Request):
        return templates.TemplateResponse(request, "add.html", {
            "config": config, "error": None})

    @app.post("/add")
    async def add_submit(request: Request):
        form = await request.form()
        action = form.get("action", "inbox")
        root = config.private_root or config.demo_root
        try:
            summary = creation.create_practice(
                root,
                title=str(form.get("title", "")),
                problem_text=str(form.get("problem_text", "")),
                topics=str(form.get("topics", "")).split(","),
                languages=form.getlist("languages"),
                difficulty=int(form.get("difficulty") or 2),
                estimated_minutes=int(form.get("estimated_minutes") or 60),
                source=str(form.get("source", "")),
                learning_objectives=str(form.get("learning_objectives", "")),
                prerequisites=[p.strip() for p in
                               str(form.get("prerequisites", "")).split(",") if p.strip()],
                starter_code=str(form.get("starter_code", "")),
                official_solution=str(form.get("official_solution", "")),
                tests_code=str(form.get("tests_code", "")),
                expected_output=str(form.get("expected_output", "")),
                review_questions=str(form.get("review_questions", "")),
            )
            for upload in form.getlist("attachments"):
                if isinstance(upload, UploadFile) and upload.filename:
                    creation.save_attachment(root, summary["dir"],
                                             upload.filename, await upload.read())
        except (creation.CreationError, UnsafePathError, ValueError) as exc:
            return templates.TemplateResponse(request, "add.html", {
                "config": config, "error": str(exc)}, status_code=400)

        if action == "start":
            lang = (form.getlist("languages") or ["python"])[0]
            return RedirectResponse(
                f"/start/{summary['root']}/{summary['dir']}?language={lang}",
                status_code=303)
        return RedirectResponse(f"/practice/{summary['root']}/{summary['dir']}",
                                status_code=303)

    # ------------------------------------------------------------ start
    @app.api_route("/start/{root_key}/{dir_name}", methods=["GET", "POST"],
                   response_class=HTMLResponse)
    async def start(request: Request, root_key: str, dir_name: str,
                    language: str = "python"):
        if request.method == "POST":
            form = await request.form()
            language = str(form.get("language") or language)
        ref = _ref(root_key, dir_name)
        if language not in ref["languages"]:
            language = ref["languages"][0] if ref["languages"] else "python"
        root = config.root(root_key)
        attempt = attempts_svc.create_attempt(
            root.path, Path(ref["path"]), ref["id"], ref["title"], language)
        result = editor.launch(config.editor_command,
                               Path(attempt["work_file"]), Path(ref["path"]))
        return templates.TemplateResponse(request, "started.html", {
            "config": config, "ref": ref, "attempt": attempt,
            "editor": result,
            "command_str": " ".join(f'"{a}"' if " " in a else a
                                    for a in result["command"]),
        })

    # ------------------------------------------------------------ history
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
                               - (completed[0].get("time_spent_minutes") or 0),
            }
        return templates.TemplateResponse(request, "practice.html", {
            "config": config, "ref": ref, "attempts": all_attempts,
            "improvement": improvement})

    # ------------------------------------------------------------ finish
    @app.get("/finish/{root_key}/{dir_name}/{attempt_dir}",
             response_class=HTMLResponse)
    def finish_form(request: Request, root_key: str, dir_name: str,
                    attempt_dir: str):
        ref = _ref(root_key, dir_name)
        _, meta = attempts_svc.find_attempt(Path(ref["path"]), attempt_dir)
        return templates.TemplateResponse(request, "finish.html", {
            "config": config, "ref": ref, "attempt": meta,
            "attempt_dir": attempt_dir,
            "mistake_categories": MISTAKE_CATEGORIES,
            "independence_levels": attempts_svc.INDEPENDENCE_LEVELS,
            "error": None})

    @app.post("/finish/{root_key}/{dir_name}/{attempt_dir}")
    async def finish_submit(request: Request, root_key: str, dir_name: str,
                            attempt_dir: str):
        ref = _ref(root_key, dir_name)
        root = config.root(root_key)
        form = await request.form()
        try:
            rating = str(form.get("rating", ""))
            if rating not in reviewing.RATING_RULES:
                raise ValueError(
                    f"rating must be one of {sorted(reviewing.RATING_RULES)}")
            # Compute the schedule WITHOUT writing progress yet: finish_attempt
            # runs all form validation first, so a rejected form can never
            # advance the review schedule (or double-count on a re-submit).
            progress = reviewing.load_progress(root)
            prev = int(progress["practices"].get(ref["id"], {})
                       .get("interval_days") or 0)
            interval = reviewing.next_interval(rating, prev)
            next_review = (dt.date.today()
                           + dt.timedelta(days=interval)).isoformat()
            attempts_svc.finish_attempt(
                root.path, Path(ref["path"]), attempt_dir,
                rating=rating,
                solved_independently=str(form.get("solved_independently", "")),
                hints_used=int(form.get("hints_used") or 0),
                confidence=int(form.get("confidence") or 3),
                time_spent_minutes=int(form.get("time_spent_minutes") or 0),
                mistake_categories=form.getlist("mistake_categories"),
                mistake=str(form.get("mistake", "")),
                lesson=str(form.get("lesson", "")),
                notes=str(form.get("notes", "")),
                solution_opened=form.get("solution_opened") == "on",
                next_review=next_review,
            )
            reviewing.record_review(root, ref["id"], rating)
        except ValueError as exc:
            _, meta = attempts_svc.find_attempt(Path(ref["path"]), attempt_dir)
            return templates.TemplateResponse(request, "finish.html", {
                "config": config, "ref": ref, "attempt": meta,
                "attempt_dir": attempt_dir,
                "mistake_categories": MISTAKE_CATEGORIES,
                "independence_levels": attempts_svc.INDEPENDENCE_LEVELS,
                "error": str(exc)}, status_code=400)
        return RedirectResponse("/", status_code=303)

    return app
