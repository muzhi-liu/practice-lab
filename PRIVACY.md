# Privacy

## Summary

Practice Lab is local-first by construction. Nothing you do with the local
application leaves your machine, and your real practice content cannot enter
the public website.

## The local application

- Binds only to `127.0.0.1` — unreachable from your network or the internet.
- No accounts, no telemetry, no analytics, no outbound requests.
- All state is plain files you can read: your content folder and
  `progress/progress.yml` inside it.

## Your content vs the public repo

- Your real practices live in the folder you choose in the browser setup
  wizard (stored as `[content].private_root` in `.practice-lab.local.toml`)
  — normally **outside** this repository. Changing it later never moves or
  deletes content.
- `.practice-lab.local.toml` is gitignored: your path never gets committed.
- `attempts/` folders are gitignored even inside the repo, so demo-root
  experiments cannot be pushed by accident.
- The public build (dashboard JSON, Quarto render, CI) reads only the repo's
  own `practices/` folder. This is covered by an automated test
  (`tests/test_webapp_and_separation.py::test_public_build_never_reads_private_root`).
- CI runs on GitHub-hosted machines that do not have your config file or
  private folder.

## The public demo site

- Static HTML. It stores nothing and collects nothing.
- Its three example practices are synthetic, and their "progress" records
  are fabricated demonstration data — no real practice history is published.
- If a future demo feature stores anything interactive, it must use browser
  localStorage only and label itself demo-only; nothing is transmitted.

## If you publish your own copy

Publishing is opt-in (push to your GitHub + enable Pages). Before doing so,
decide whether `progress/progress.yml` and your practice pages' Personal
reflection sections are things you want public. To keep the progress file
private, uncomment the `progress/progress.yml` line already present in
`.gitignore`; the "Keeping your records private" section of the How to Use
page covers the details.
