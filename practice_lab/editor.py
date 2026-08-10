"""Editor integration: build and launch the VS Code command safely.

Rules: never shell=True; arguments as a list; the file must already be
validated to live inside a content root before this module is called.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def editor_available(command: str = "code") -> str | None:
    """Full path to the editor executable, or None if not installed."""
    return shutil.which(command)


def _first_todo_line(path: Path) -> int:
    """Line number of the first TODO (1-based) so the editor opens there."""
    try:
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "TODO" in line:
                return i
    except OSError:
        pass
    return 1


def build_command(command: str, work_file: Path, practice_dir: Path) -> list[str]:
    """The exact argument list used to open an attempt in the editor.

    Opens the practice folder (so data/ and the prompt are in the sidebar)
    and jumps to the first TODO line of the attempt file, reusing an
    existing window.
    """
    goto = f"{work_file}:{_first_todo_line(work_file)}:1"
    return [command, "--reuse-window", str(practice_dir), "--goto", goto]


def launch(command: str, work_file: Path, practice_dir: Path) -> dict:
    """Try to open the attempt in the editor; report what happened.

    Returns {"launched": bool, "command": [...], "error": str|None}.
    Never raises for a missing editor - the web UI shows a fallback instead.
    """
    argv = build_command(command, work_file, practice_dir)
    exe = editor_available(command)
    if exe is None:
        return {"launched": False, "command": argv,
                "error": f"Editor command '{command}' was not found on PATH."}
    try:
        # Popen (not run): the editor keeps running after we return.
        subprocess.Popen([exe] + argv[1:])  # noqa: S603 - fixed argv, no shell
        return {"launched": True, "command": argv, "error": None}
    except OSError as exc:
        return {"launched": False, "command": argv, "error": str(exc)}
