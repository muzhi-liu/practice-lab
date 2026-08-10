"""Configuration for Practice Lab.

Two content roots:

* the DEMO root - the public repository itself (practices/ + progress/),
  used by the public Quarto build and available locally;
* an optional PRIVATE root - configured in `.practice-lab.local.toml`
  (gitignored), normally OUTSIDE the repository, holding your real
  practices and progress. The public build never reads it.

`.practice-lab.local.toml` format (see practice-lab.sample.toml):

    [content]
    private_root = "C:/Users/you/practice-content"

    [editor]
    command = "code"          # anything on PATH, or a full path

    [server]
    port = 0                  # 0 = pick a free port
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILENAME = ".practice-lab.local.toml"
PORT_FILE = REPO_ROOT / ".practice-lab.port"


class ConfigError(Exception):
    """Raised when the local configuration file is invalid."""


@dataclass(frozen=True)
class ContentRoot:
    key: str            # "demo" | "private"
    path: Path          # directory containing practices/ and progress/
    label: str

    @property
    def practices_dir(self) -> Path:
        return self.path / "practices"

    @property
    def progress_file(self) -> Path:
        return self.path / "progress" / "progress.yml"


@dataclass(frozen=True)
class Config:
    demo_root: ContentRoot
    private_root: ContentRoot | None
    editor_command: str = "code"
    port: int = 0
    default_language: str = "python"    # prefill for capture + practice-now
    show_demo: bool = True              # show demo practices in the local app
    default_minutes: int = 30           # estimated-minutes default for capture
    # Explicit development/test escape hatch: without it, question capture is
    # refused until a private root exists (never silently write demo content).
    allow_demo_writes: bool = False

    @property
    def roots(self) -> list[ContentRoot]:
        """All readable roots, private first (it is the daily driver)."""
        out = []
        if self.private_root is not None:
            out.append(self.private_root)
        out.append(self.demo_root)
        return out

    def root(self, key: str) -> ContentRoot:
        for r in self.roots:
            if r.key == key:
                return r
        raise ConfigError(
            f"Unknown content root '{key}'. Available: "
            + ", ".join(r.key for r in self.roots)
        )


def _init_content_root(path: Path) -> None:
    """Make a directory usable as a content root (idempotent)."""
    (path / "practices").mkdir(parents=True, exist_ok=True)
    (path / "progress").mkdir(parents=True, exist_ok=True)
    progress = path / "progress" / "progress.yml"
    if not progress.exists():
        progress.write_text("practices: {}\n", encoding="utf-8")


def load_config(repo_root: Path | None = None) -> Config:
    """Load configuration, validating every value with a clear message."""
    root = repo_root or REPO_ROOT
    demo = ContentRoot(key="demo", path=root, label="Public demo")

    cfg_path = root / CONFIG_FILENAME
    if not cfg_path.exists():
        return Config(demo_root=demo, private_root=None)

    try:
        # utf-8-sig: Windows editors and PowerShell's Set-Content often write
        # a BOM, which strict tomllib parsing would reject.
        raw = tomllib.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{cfg_path} is not valid TOML: {exc}") from exc

    private: ContentRoot | None = None
    private_raw = (raw.get("content") or {}).get("private_root")
    if private_raw is not None:
        if not isinstance(private_raw, str) or not private_raw.strip():
            raise ConfigError(
                f"[content].private_root must be a non-empty path string, "
                f"got {private_raw!r} in {cfg_path}")
        ppath = Path(private_raw).expanduser()
        if not ppath.is_absolute():
            raise ConfigError(
                f"[content].private_root must be an ABSOLUTE path "
                f"(got {private_raw!r}) so behavior never depends on the "
                "current working directory.")
        try:
            _init_content_root(ppath)
        except OSError as exc:
            raise ConfigError(
                f"Cannot create/access private content root {ppath}: {exc}\n"
                "Fix the path in .practice-lab.local.toml.") from exc
        private = ContentRoot(key="private", path=ppath, label="My practices")

    editor = (raw.get("editor") or {}).get("command", "code")
    if not isinstance(editor, str) or not editor.strip():
        raise ConfigError(f"[editor].command must be a non-empty string, got {editor!r}")

    port = (raw.get("server") or {}).get("port", 0)
    if not isinstance(port, int) or port < 0 or port > 65535:
        raise ConfigError(f"[server].port must be an integer 0-65535, got {port!r}")

    prefs = raw.get("preferences") or {}
    language = prefs.get("default_language", "python")
    if language not in ("python", "r"):
        raise ConfigError(f"[preferences].default_language must be 'python' or 'r', got {language!r}")
    show_demo = prefs.get("show_demo", True)
    if not isinstance(show_demo, bool):
        raise ConfigError(f"[preferences].show_demo must be true/false, got {show_demo!r}")
    minutes = prefs.get("default_minutes", 30)
    if not isinstance(minutes, int) or not (1 <= minutes <= 600):
        raise ConfigError(f"[preferences].default_minutes must be 1-600, got {minutes!r}")

    import os
    return Config(demo_root=demo, private_root=private,
                  editor_command=editor.strip(), port=port,
                  default_language=language, show_demo=show_demo,
                  default_minutes=minutes,
                  allow_demo_writes=os.environ.get("PRACTICE_LAB_ALLOW_DEMO_WRITES") == "1")


def default_private_root() -> Path:
    """Suggested location for the setup wizard (Documents on Windows)."""
    docs = Path.home() / "Documents"
    return (docs if docs.is_dir() else Path.home()) / "Practice Lab"


def write_config(repo_root: Path | None = None, *, private_root: str,
                 editor_command: str = "code", default_language: str = "python",
                 show_demo: bool = True, default_minutes: int = 30,
                 port: int = 0) -> Path:
    """Write .practice-lab.local.toml atomically, then validate by reloading.

    Used by the setup wizard and Settings page so nobody has to hand-edit
    TOML. Raises ConfigError (leaving any previous file intact) if the result
    would be invalid.
    """
    root = repo_root or REPO_ROOT
    ppath = Path(private_root).expanduser()
    if not str(private_root).strip():
        raise ConfigError("The private content path must not be empty.")
    if not ppath.is_absolute():
        raise ConfigError(f"The private content path must be absolute, got {private_root!r}")
    body = (
        "# Practice Lab local configuration - written by the setup wizard.\n"
        "# Safe to edit by hand; see practice-lab.sample.toml for reference.\n\n"
        "[content]\n"
        f'private_root = "{ppath.as_posix()}"\n\n'
        "[editor]\n"
        f'command = "{editor_command.strip()}"\n\n'
        "[preferences]\n"
        f'default_language = "{default_language}"\n'
        f"show_demo = {'true' if show_demo else 'false'}\n"
        f"default_minutes = {int(default_minutes)}\n\n"
        "[server]\n"
        f"port = {int(port)}\n"
    )
    # Validate the candidate BEFORE replacing the real file.
    try:
        tomllib.loads(body)
    except tomllib.TOMLDecodeError as exc:  # pragma: no cover - body is ours
        raise ConfigError(f"Generated configuration is invalid TOML: {exc}") from exc
    _init_content_root(ppath)
    cfg_path = root / CONFIG_FILENAME
    tmp = cfg_path.with_suffix(".toml.tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(cfg_path)
    load_config(root)  # raises ConfigError if anything is off
    return cfg_path
