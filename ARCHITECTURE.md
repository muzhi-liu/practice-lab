# Architecture

## Design in one paragraph

Plain files are the database. A practice is a folder of Markdown/YAML/code;
an attempt is a timestamped subfolder; progress is one YAML file per content
root. A small **service layer** (`practice_lab/`) owns all reads and writes;
the **web app** (FastAPI + Jinja, localhost only) and the **CLI scripts**
(`tools/`) are both thin callers of that layer. **Quarto** renders the same
files into a static site — locally for preview, in CI for the public demo.
There is no database, no daemon beyond the dashboard you start, and no
network surface beyond 127.0.0.1.

## Data model

```text
<content-root>/                      # repo itself (demo) or your private dir
  practices/<id>-<slug>/
    metadata.yml                     # schema: practice_lab/schema.py
    concepts.qmd  python.qmd  r.qmd  # canonical instructional documents
    data/  solutions/  tests/
    attempts/<NNN-YYYYMMDD-HHMMSS>/  # one per session, never overwritten
      attempt.yml                    # session record (see below)
      attempt.qmd                    # clean working file
  progress/progress.yml              # spaced-review schedule per practice id
```

`attempt.yml` records: language, started/completed timestamps, time spent,
rating (again/hard/good/easy), independence level, hints used, confidence,
mistake categories (fixed taxonomy in `schema.MISTAKE_CATEGORIES`), free-text
mistake and lesson, whether the official solution was opened, and the next
review date that resulted.

## Module map

| Module | Responsibility |
|---|---|
| `config.py` | `.practice-lab.local.toml` parsing; the demo/private `ContentRoot`s |
| `paths.py` | `ensure_inside` (no file operation escapes a root), `sanitize_filename` |
| `schema.py` | metadata schema + YAML IO (atomic writes) |
| `creation.py` | practice scaffolding from `templates/` (Quick Add + Advanced), attachments |
| `attempts.py` | attempt lifecycle: create fresh, list, finish |
| `reviewing.py` | the four-rating interval arithmetic + progress file IO |
| `catalog.py` | practice refs across roots, filtering, dashboard aggregates |
| `editor.py` | VS Code argv construction (`--reuse-window --goto`), launch, fallback |
| `cli.py` | `practice-lab start/config/check/doctor/migrate`; port reuse via `.practice-lab.port` |
| `doctor.py` | informational environment checks (editor, Python, Quarto, R) |
| `webapp/` | routes `/` (with Practice Now), `/setup`, `/settings`, `/add`, `/start` (POST-only), `/session`, `/reopen`, `/abandon`, `/finish`, `/finished`, `/review`, `/snooze`, `/archive`, `/mistakes`, `/edit`, `/practice`, `/random`, `/api/ping` |

## Public/private separation (the invariant)

The **public pipeline** — `tools/validate_metadata.py`,
`tools/build_dashboard.py`, `quarto render`, and CI — resolves practices
exclusively through the demo root (`tools/practice_lib.py` hard-codes it).
The **local app** additionally reads the private root from configuration.
Nothing in the public pipeline consults the config's private root, and the
test suite proves a configured private practice never leaks into the
generated public JSON. CI runs on GitHub's machines, which do not have your
config file or your private folder at all.

## Why these choices

- **Files over a database**: diffable, greppable, portable, survivable.
  The dashboard recomputes aggregates on request; at personal scale (hundreds
  of practices) that costs milliseconds.
- **Server-rendered pages + a few lines of JS**: the UI is forms and lists;
  a SPA framework would add a build step for no capability.
- **Fresh-attempt folders instead of editing in place**: history is the
  product. Preserving every attempt is what makes improvement visible.
- **Same service layer for CLI and web**: two front doors, one set of rules.

## Final-revision notes

- **Attempts are self-contained**: `attempts.build_attempt_document` embeds
  the canonical prompt (`prompt.md`, falling back to the practice page's
  `## Problem statement` for older practices), inline images, attachment
  links, and starter code (`starter.py`/`starter.R`). The official solution
  is never copied in.
- **Write safety**: attempt creation is POST-only with Post/Redirect/Get;
  the Add form carries an idempotency token; starting a practice with an
  open attempt redirects to that session instead of creating another.
- **Computed status** (see catalog.derive_status docstring) replaces manual
  status upkeep; `status_override` and `archived` in metadata.yml remain
  available and backward compatible.
- **Setup**: `.practice-lab.local.toml` is written by the `/setup` wizard
  and `/settings` page via `config.write_config` (atomic, validated);
  manual editing remains a documented alternative.
