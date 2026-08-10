# Practice Lab

**A local-first practice manager for R and Python** — capture coding
questions in seconds, open fresh attempts directly in VS Code, record
mistakes and lessons after each session, and revisit weak areas through a
transparent spaced-review queue. Everything is plain files on your own
machine: no accounts, no database, no cloud.

Public demo: **<https://muzhi-liu.com/practice-lab/>** · License: MIT

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/muzhi-liu/practice-lab)

## The daily loop

1. **Launch** — double-click the Practice Lab shortcut or run
   `practice-lab start`. The dashboard opens on `127.0.0.1`.
2. **Practice now** — one primary button continues your open attempt, or
   picks the most overdue review, or the easiest unattempted question.
3. **Solve in VS Code** — a fresh, self-contained attempt file opens at the
   first TODO: full problem statement, inline images, links to attached
   data, and starter code. Earlier attempts are never touched.
4. **Finish** — a ten-second form (Again/Hard/Good/Easy, independence,
   confidence, auto-calculated elapsed time) with an optional
   mistakes-and-lessons layer.
5. **Continue** — the result page offers *Start next due review*; the
   `/review` and `/mistakes` pages keep the queue and your error patterns
   visible.

No terminal, YAML, or file-hunting is needed for any of that.

## The three layers

| Layer | What it is |
|---|---|
| **Public demo site** | Static Quarto pages with four synthetic practices and fabricated, build-dated progress — clearly labeled |
| **Local application** | FastAPI + Jinja dashboard, bound to 127.0.0.1 only |
| **Private content** | Your questions, attempts, and progress in a folder you pick during setup — outside this repo; the public build cannot read it (enforced by an automated test) |

## Installation (Windows)

```powershell
git clone https://github.com/muzhi-liu/practice-lab.git   # or Use this template first
cd practice-lab
.\scripts\setup.ps1          # venv + dependencies + package + shortcut hint
.\.venv\Scripts\practice-lab.exe start
```

The browser opens a **one-minute setup wizard**: pick your private folder
(default `Documents\Practice Lab`), your editor, and your default language —
no TOML editing. `scripts\make_shortcut.ps1` adds a Desktop/Start-Menu
shortcut. Mac/Linux: `bash scripts/setup.sh`, then
`./.venv/bin/practice-lab start`.

Health check anytime: `practice-lab doctor` (editor, Python, Quarto, R —
informational only; missing R never blocks Python practice).

## Everyday use beyond the basics

- **Paste and practice**: the Add form needs only question text *or* an
  attachment (screenshots, PDFs, CSVs, notebooks). Titles and topics are
  derived automatically; uncategorized questions land in an **Inbox**.
- **Attempt history**: every session is preserved under
  `<practice>/attempts/`; the History page shows ratings, mistakes,
  lessons, and improvement across attempts. Abandoning a session keeps the
  files and records why.
- **Review scheduling**: again 1d · hard 3d · good max(7, 2×) · easy
  max(21, 2×), capped at 90d — the whole algorithm. Snoozing moves a due
  date one day *without* counting a review. Status (new / learning /
  review / mastered / archived) is computed from your results; `archived:
  true` retires a practice from queues without deleting anything.
- **Terminal workflow (advanced alternative)**: everything remains
  scriptable — `tools/new_practice.py`, `tools/review.py due|complete`,
  `tools/validate_metadata.py`, `tools/check_all.py`, `practice-lab
  migrate` (optional, additive-only prompt.md backfill for old practices).

## Privacy, concretely

- The app binds to 127.0.0.1 and makes no outbound requests.
- `.practice-lab.local.toml` (your config) and all `attempts/` folders are
  gitignored; the public pipeline reads only this repo's `practices/`.
- See [PRIVACY.md](PRIVACY.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q       # app + demo-practice suites
.\scripts\check.ps1                            # + metadata, R tests, render
```

CI runs metadata validation, the full pytest suite, the Quarto render, and
deploys the demo site. **Limitations, honestly:** R tests run locally only
(recipe to add them to CI is in the workflow header); the editor
integration targets the VS Code CLI (`code`/`positron`) — other editors
work via the configurable command or the copy-path fallback; the search
index is rebuilt per request, which is instant at personal scale but not
designed for thousands of practices.

## Contributing

Issues and PRs are welcome. Keep the constraints: plain files as the source
of truth, no database, no hosted backend, no React, 127.0.0.1 only, and
every new behavior covered by a test (`tests/` uses FastAPI's TestClient;
editor launches are always mocked). Run `python -m pytest` before pushing.

## Development notes

I designed the product workflow, data model, privacy architecture, and
evaluation criteria, and used AI-assisted coding tools (Claude Code) during
implementation.
