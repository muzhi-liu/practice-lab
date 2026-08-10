# Practice Lab

A local-first system for practicing **R and Python** with executable
documents, self-testing pages, and structured record keeping — built on
[Quarto](https://quarto.org), Jupyter/knitr cells, and Git. No accounts, no
database, no cloud service: everything is plain text and runs on your own
machine.

Documentation site: **<https://muzhi-liu.com/practice-lab/>**
Built by [Muzhi Liu](https://muzhi-liu.com) with
[Claude Code](https://claude.com/claude-code).

This repository is a **template**: it ships with the complete system and an
*empty* practice catalog. Click **Use this template** (or clone) to start
your own practice log. Everything you then create — practices, attempts,
review history — lives only in your copy. Nothing is transmitted to the
template's author.

## What the system gives you

- **Executable practice documents** (`.qmd`): problem statement, your-attempt
  cells you run interactively in Positron/VS Code, hints and official
  solutions **collapsed by default**, explanations, and review questions.
- **A generator** that scaffolds a new practice with valid metadata:
  `python tools/new_practice.py --title "..." --topics ... --languages python,r --difficulty 2`
- **A spaced-review scheduler** (`python tools/review.py due|random|show|complete`)
  storing plain YAML in `progress/progress.yml` — four ratings, transparent
  arithmetic (documented on the Review Queue page), no hidden ease factors.
- **A dashboard and searchable website** rendered by Quarto from your files.
- **Automated checks** (`scripts/check.ps1` / `python tools/check_all.py`):
  metadata validation, pytest, testthat, and a full site render.

```text
practice-lab/
  _quarto.yml  index.qmd  dashboard.qmd  review-queue.qmd  guide.qmd
  practices/               # your practices go here (ships empty)
  templates/               # what new_practice.py copies
  tools/                   # new_practice, review, validate_metadata,
                           # build_dashboard, check_all, run_r_tests.R
  progress/progress.yml    # your spaced-review state (yours alone)
  scripts/                 # setup / preview / check (PowerShell + bash)
  .github/workflows/check-and-render.yml
```

## Windows setup (PowerShell), step by step

1. **Install prerequisites** (one-time):

   ```powershell
   winget install Posit.Quarto        # Quarto CLI
   winget install Python.Python.3.12  # if 'py --version' fails
   # R 4.4+ from https://cran.r-project.org (optional but recommended)
   # Positron from https://positron.posit.co (or VS Code + Quarto extension)
   ```

   Open a **new** terminal afterwards and check: `quarto --version`,
   `py --version`, `Rscript --version`.

2. **Get your copy**: click *Use this template* on GitHub, then

   ```powershell
   git clone https://github.com/<your-username>/<your-repo>.git
   cd <your-repo>
   .\scripts\setup.ps1
   ```

   `setup.ps1` creates `.venv`, installs `requirements.txt`, installs any
   missing R packages, and builds the dashboard data. If PowerShell refuses
   to run scripts: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

3. **Open the folder in Positron**, select the interpreter
   `.venv\Scripts\python.exe`, and you are ready.

4. **Preview the site**: `.\scripts\preview.ps1`

5. **Run all checks**: `.\scripts\check.ps1` (add `-NoRender` for the fast
   version)

6. **Create your first practice**:

   ```powershell
   .\.venv\Scripts\python.exe tools\new_practice.py --title "My first practice" `
     --topics statistics --languages python,r --difficulty 2
   ```

7. **Record a review**:

   ```powershell
   .\.venv\Scripts\python.exe tools\review.py complete <id> --rating good
   ```

Mac: `bash scripts/setup.sh`, `bash scripts/preview.sh`,
`./.venv/bin/python tools/check_all.py`.

## The R environment

`scripts/setup.ps1` installs the commonly needed packages (dplyr, readr,
tidyr, lubridate, ranger, pROC, xgboost, testthat, yaml, knitr) into your
user library once; practice pages then only call `library()`. For
bit-for-bit R reproducibility, run `renv::init()` in your copy and commit
the lock file — nothing here conflicts with renv.

## Publishing your copy (optional)

Local preview never requires publishing. If you want your own public site:
push to `main` — `.github/workflows/check-and-render.yml` validates metadata,
runs pytest, renders the site, and deploys `_site/` to `gh-pages`; then set
*Settings → Pages → Deploy from a branch → gh-pages*. Keep your review
history private by adding `progress/progress.yml` to `.gitignore` first if
you wish.

## Honest limitations

- R **tests** do not run in CI (R is installed there only so Quarto can
  render `r.qmd` pages). The exact recipe to add them is at the top of the
  workflow file. Locally, `scripts/check.ps1` runs them whenever R is
  installed.
- With an empty `practices/` folder, pytest reports "no tests collected" —
  the check suite treats that as a pass and says so.
