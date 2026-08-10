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

    return Config(demo_root=demo, private_root=private,
                  editor_command=editor.strip(), port=port)
