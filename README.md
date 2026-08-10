# Practice Lab

A **local-first practice application** for R and Python: executable practice
documents, self-testing pages with collapsed solutions, per-session mistake
and lesson tracking, and spaced review — organized around Quarto, Git, and a
small FastAPI dashboard that runs only on your machine.

Public demo site: **<https://muzhi-liu.com/practice-lab/>** ·
Built by [Muzhi Liu](https://muzhi-liu.com) with
[Claude Code](https://claude.com/claude-code).

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/muzhi-liu/practice-lab)

## The three layers (read this first)

| Layer | What it is | Where it lives |
|---|---|---|
| **Public demo site** | A static Quarto website with three synthetic example practices. Read-only; clearly labeled as a demo. | GitHub Pages, built by CI from this repo's `practices/` |
| **Local application** | `practice-lab start` — a dashboard on 127.0.0.1 for adding questions, launching attempts in VS Code, recording mistakes, and scheduling reviews. | Your machine only; never exposed to the network |
| **Private content** | Your real practices, attempts, and progress. | A folder **outside** this repo, set in `.practice-lab.local.toml` (gitignored). The public build cannot read it. |

## Quick start (Windows PowerShell)

```powershell
# one-time
git clone https://github.com/muzhi-liu/practice-lab.git   # or "Use this template" first
cd practice-lab
.\scripts\setup.ps1                       # venv + dependencies + package install

# configure your private content folder (recommended)
Copy-Item practice-lab.sample.toml .practice-lab.local.toml
notepad .practice-lab.local.toml          # set [content].private_root

# daily
.\.venv\Scripts\practice-lab.exe start    # or: python -m practice_lab.cli start
```

`practice-lab start` opens the dashboard in your browser. From there:
**Add question** (no terminal needed) → **Create and start** (opens a fresh
attempt in VS Code at the first TODO) → work → **Finish session** (rating,
mistakes, lesson, confidence, time) → the due queue and dashboard update
immediately.

Optional: `.\scripts\make_shortcut.ps1` puts a **Practice Lab** shortcut on
your Desktop and Start Menu so daily launch is a double-click.

Mac/Linux: `bash scripts/setup.sh`, then `./.venv/bin/practice-lab start`.

## How attempts work

Starting a practice never touches your old work. Each session gets a fresh
folder:

```text
<practice>/attempts/001-20260810-091500/
  attempt.yml     # started/finished, rating, confidence, hints, time,
                  # mistake categories, mistake, lesson, notes
  attempt.qmd     # your clean working file (runnable Quarto cells)
```

The history page shows every attempt with dates, durations, ratings,
mistakes, lessons, and your improvement across attempts. Re-practice always
creates attempt N+1.

## The pieces

```text
practice_lab/            # the Python package (service layer + web app)
  config.py  paths.py  schema.py  catalog.py  creation.py
  attempts.py  reviewing.py  editor.py  cli.py
  webapp/                # FastAPI + Jinja templates + one small JS file
practices/               # PUBLIC demo practices (synthetic only)
templates/               # scaffolding used by the Add form and CLI generator
tools/                   # CLI wrappers over the same service layer
progress/progress.yml    # demo progress (fabricated, for the public site)
scripts/                 # setup / preview / check / make_shortcut
docs: ARCHITECTURE.md, PRIVACY.md
```

CLI equivalents remain for everything: `tools/new_practice.py`,
`tools/review.py due|random|show|complete`, `tools/validate_metadata.py`,
`tools/check_all.py`. CLI and web routes call the same functions, so they
can never disagree.

## Privacy, concretely

- The app binds to **127.0.0.1 only** — nothing on your network can reach it.
- Your practices/attempts/progress live in your private folder; the public
  build pipeline (`tools/build_dashboard.py`, the Quarto render, CI) reads
  **only** this repo's `practices/` — enforced by code and covered by a test
  (`tests/test_webapp_and_separation.py::test_public_build_never_reads_private_root`).
- `.practice-lab.local.toml` (your config) is gitignored; `attempts/` folders
  are gitignored; nothing phones home. Details: [PRIVACY.md](PRIVACY.md).

## Editor integration

Start/Re-practice opens the attempt with the VS Code CLI
(`code --reuse-window <practice-folder> --goto <attempt-file>:<first-TODO>`),
launched as an argument list (never through a shell). Set a different editor
in `.practice-lab.local.toml` (`[editor] command = "..."`). If the editor
command is missing, the app shows the file path with Copy-Path/Copy-Command
buttons instead of failing.

## Checks

```powershell
.\scripts\check.ps1        # metadata + ALL pytest suites + testthat + render
.\.venv\Scripts\python.exe -m pytest tests -q    # just the app tests
```

CI (`.github/workflows/check-and-render.yml`) runs metadata validation, the
full pytest suite (app + demo practices), renders the site, and deploys to
GitHub Pages. **Honest limitation:** R tests still run locally only; the
workflow file's header documents the exact recipe to add them to CI.

## The public demo

The three practices under `practices/` (train/validation/test splitting,
as-of price joins, random forest vs XGBoost) are synthetic teaching examples
with fabricated progress data so the public site demonstrates the system.
They are not anyone's real practice history.
