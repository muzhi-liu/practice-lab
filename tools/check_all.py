"""Run every automated check the local machine can support, and say so.

Usage:
    python tools/check_all.py            # everything available
    python tools/check_all.py --no-render   # skip the Quarto render (fastest)

Checks, in order:
    1. Metadata validation           (always)
    2. Dashboard data build          (always)
    3. Python tests via pytest       (always; includes running solution.py)
    4. R tests via testthat          (skipped with a notice if Rscript absent)
    5. Quarto site render            (skipped with a notice if quarto absent)

The script never pretends: every skipped check is reported as SKIPPED with the
reason, and the exit code is non-zero if any executed check fails.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys

from practice_lib import REPO_ROOT

RESULTS: list[tuple[str, str, str]] = []  # (name, status, detail)


def run(name: str, cmd: list[str], cwd=None) -> bool:
    """Run one check, streaming output, and record the result."""
    print(f"\n=== {name} ===\n$ {' '.join(cmd)}")
    try:
        proc = subprocess.run(cmd, cwd=cwd or REPO_ROOT)
    except FileNotFoundError:
        RESULTS.append((name, "SKIPPED", f"'{cmd[0]}' not found on PATH"))
        print(f"SKIPPED: '{cmd[0]}' is not installed or not on PATH.")
        return True
    ok = proc.returncode == 0
    RESULTS.append((name, "PASS" if ok else "FAIL", f"exit code {proc.returncode}"))
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-render", action="store_true",
                        help="skip the (slow) Quarto site render")
    args = parser.parse_args()

    ok = True
    ok &= run("metadata validation",
              [sys.executable, str(REPO_ROOT / "tools" / "validate_metadata.py")])
    ok &= run("dashboard data build",
              [sys.executable, str(REPO_ROOT / "tools" / "build_dashboard.py")])
    # pytest exit code 5 means "no tests collected" - normal for a fresh
    # template copy with an empty practices/ folder, so treat it as a pass.
    print("\n=== python tests (pytest) ===")
    # No path argument: pyproject testpaths covers tests/ (the app) AND
    # practices/ (official demo solutions).
    proc = subprocess.run([sys.executable, "-m", "pytest",
                           "-v", "--tb=short"], cwd=REPO_ROOT)
    if proc.returncode == 5:
        RESULTS.append(("python tests (pytest)", "PASS",
                        "no tests collected (empty practices/)"))
    else:
        RESULTS.append(("python tests (pytest)",
                        "PASS" if proc.returncode == 0 else "FAIL",
                        f"exit code {proc.returncode}"))
        ok &= proc.returncode == 0

    # CRAN's Windows installer does not put Rscript on PATH, so fall back to
    # the newest R under Program Files (any version), like setup.ps1 does.
    from pathlib import Path
    rscript = shutil.which("Rscript")
    if rscript is None:
        candidates = sorted(Path(r"C:\Program Files\R").glob(r"R-*\bin\Rscript.exe"),
                            reverse=True)
        rscript = str(candidates[0]) if candidates else None
    if rscript is None:
        RESULTS.append(("r tests (testthat)", "SKIPPED", "Rscript not found"))
        print("\n=== r tests (testthat) ===\nSKIPPED: Rscript not found on PATH "
              "or under C:\\Program Files\\R. Install R and re-run to test the "
              "R solutions.")
    else:
        ok &= run("r tests (testthat)",
                  [rscript, str(REPO_ROOT / "tools" / "run_r_tests.R")])

    if args.no_render:
        RESULTS.append(("quarto render", "SKIPPED", "--no-render flag"))
    else:
        ok &= run("quarto render", ["quarto", "render", str(REPO_ROOT)])

    print("\n" + "=" * 60)
    print("SUMMARY")
    for name, status, detail in RESULTS:
        print(f"  {status:<8} {name}  ({detail})")
    print("=" * 60)
    if not ok:
        print("At least one check FAILED - see output above.")
        return 1
    print("All executed checks passed. (SKIPPED checks are listed honestly above.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
