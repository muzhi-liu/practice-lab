"""Practice Lab - local-first practice application and service layer.

The package is organized as small service modules that BOTH the CLI scripts
in tools/ and the FastAPI web app call, so behavior can never diverge:

    config    - configuration + content roots (public demo vs private)
    paths     - filename sanitization and inside-root validation
    schema    - the metadata.yml schema (single source of truth)
    catalog   - loading practices/progress/attempts across roots, stats
    creation  - creating practices (quick + advanced) and attachments
    attempts  - fresh attempts, finishing sessions, history
    reviewing - the spaced-review arithmetic
    editor    - building and launching the editor (VS Code) command
    webapp    - the FastAPI application (server-rendered Jinja templates)
"""

__version__ = "0.2.0"
