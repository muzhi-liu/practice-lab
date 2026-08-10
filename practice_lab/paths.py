"""Filesystem safety helpers.

Every file the app reads, writes, or opens in an editor must resolve inside
one of the configured content roots. Every uploaded filename is sanitized
before it touches the disk.
"""
from __future__ import annotations

import re
from pathlib import Path


class UnsafePathError(Exception):
    """Raised when a path escapes the approved content roots."""


def ensure_inside(root: Path, candidate: Path) -> Path:
    """Resolve `candidate` and verify it lies inside `root`.

    Returns the resolved path. Raises UnsafePathError on any escape attempt
    (`..`, absolute paths outside the root, symlink tricks resolved away).
    """
    resolved_root = root.resolve()
    resolved = (resolved_root / candidate).resolve() if not candidate.is_absolute() \
        else candidate.resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise UnsafePathError(
            f"Refusing to touch {resolved}: outside the approved content "
            f"root {resolved_root}")
    return resolved


_SAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
_WINDOWS_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10)),
}

ALLOWED_UPLOAD_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp",
    ".pdf", ".csv", ".tsv", ".txt", ".md", ".json", ".yml", ".yaml",
    ".py", ".r", ".sql", ".ipynb", ".qmd", ".parquet",
}


def sanitize_filename(name: str) -> str:
    """Reduce an arbitrary upload name to a safe basename.

    Strips any directory components (defeats ../ traversal), collapses
    disallowed characters, refuses Windows reserved device names, and
    rejects unknown file types.
    """
    base = Path(name.replace("\\", "/")).name  # drop any directory part
    base = base.strip().strip(".")
    if not base:
        raise UnsafePathError(f"Unusable filename {name!r}")
    stem = _SAFE_CHARS.sub("-", Path(base).stem).strip("-") or "file"
    suffix = Path(base).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise UnsafePathError(
            f"File type '{suffix or '(none)'}' is not allowed. Allowed: "
            + ", ".join(sorted(ALLOWED_UPLOAD_SUFFIXES)))
    if stem.lower() in _WINDOWS_RESERVED:
        stem = f"{stem}-file"
    return f"{stem[:80]}{suffix}"
