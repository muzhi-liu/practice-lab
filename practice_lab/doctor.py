"""Environment health checks - informational, never blocking.

Used by `practice-lab doctor`, the setup wizard, and the Settings page.
Missing R must not block Python practice; missing Quarto only means the
static site cannot be rendered locally.
"""
from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass

KNOWN_EDITORS = ["code", "positron"]


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    hint: str = ""


def detect_editors() -> list[str]:
    """Editor commands from KNOWN_EDITORS that exist on PATH."""
    return [c for c in KNOWN_EDITORS if shutil.which(c)]


def run_checks(editor_command: str = "code") -> list[Check]:
    checks: list[Check] = []

    exe = shutil.which(editor_command)
    checks.append(Check(
        f"editor ({editor_command})", exe is not None,
        exe or f"'{editor_command}' not found on PATH",
        "Install VS Code and enable 'Add to PATH', or set another editor "
        "in Settings. Without it, Practice Lab shows copyable file paths "
        "instead of opening the editor."))

    checks.append(Check(
        "python", True, sys.executable,
        ""))  # we are running under it, by definition

    quarto = shutil.which("quarto")
    checks.append(Check(
        "quarto", quarto is not None,
        quarto or "not found on PATH",
        "Only needed to render the static site (winget install Posit.Quarto). "
        "Daily practice works without it."))

    rscript = shutil.which("Rscript")
    if rscript is None:
        from pathlib import Path
        candidates = sorted(Path(r"C:\Program Files\R").glob(r"R-*\bin\Rscript.exe"),
                            reverse=True)
        rscript = str(candidates[0]) if candidates else None
    checks.append(Check(
        "r", rscript is not None,
        rscript or "not found",
        "Only needed for R practices (install from cran.r-project.org). "
        "Python practices work without it."))
    return checks
