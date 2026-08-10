"""The `practice-lab` console command.

    practice-lab start        launch the local dashboard (opens the browser)
    practice-lab config       show the resolved configuration
    practice-lab check        validate configuration and exit

Binds only to 127.0.0.1. If a Practice Lab server is already running (its
port is remembered in .practice-lab.port and answers /api/ping), `start`
opens the browser to it instead of starting a duplicate.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import urllib.request
import webbrowser

from .config import PORT_FILE, REPO_ROOT, Config, ConfigError, load_config

HOST = "127.0.0.1"
LOG_FILE = REPO_ROOT / ".practice-lab.log"


def _ensure_streams() -> None:
    """Under pythonw.exe (the windowless Desktop shortcut) stdout/stderr are
    None, which crashes uvicorn's logging setup. Point them at a log file so
    the app runs and problems stay debuggable."""
    if sys.stdout is None or sys.stderr is None:
        log = open(LOG_FILE, "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log


def _open_when_ready(url: str, port: int, timeout_s: float = 20.0) -> None:
    """Open the browser only once the server actually accepts connections -
    otherwise the user lands on ERR_CONNECTION_REFUSED."""
    import threading
    import time

    def poll() -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                with socket.create_connection((HOST, port), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.25)
        webbrowser.open(url)

    threading.Thread(target=poll, daemon=True).start()


def _existing_server(config: Config) -> int | None:
    """Port of a healthy already-running instance, else None."""
    if not PORT_FILE.exists():
        return None
    try:
        port = int(PORT_FILE.read_text().strip())
        with urllib.request.urlopen(
                f"http://{HOST}:{port}/api/ping", timeout=1) as resp:
            if json.load(resp).get("app") == "practice-lab":
                return port
    except Exception:
        pass
    return None


def _free_port(preferred: int) -> int:
    with socket.socket() as sock:
        sock.bind((HOST, preferred))  # preferred==0 -> OS picks one
        return sock.getsockname()[1]


def cmd_start(config: Config, open_browser: bool = True) -> int:
    try:
        import uvicorn
    except ImportError:
        print("uvicorn/fastapi are not installed. From the repository root run:\n"
              "  .venv\\Scripts\\python.exe -m pip install -e .")
        return 1
    existing = _existing_server(config)
    if existing:
        url = f"http://{HOST}:{existing}/"
        if open_browser:
            print(f"Practice Lab is already running at {url} - opening it.")
            webbrowser.open(url)
        else:
            print(f"Practice Lab is already running at {url}")
        return 0

    from .webapp import create_app
    app = create_app(config)
    port = _free_port(config.port)
    url = f"http://{HOST}:{port}/"
    PORT_FILE.write_text(str(port), encoding="utf-8")
    print(f"Practice Lab dashboard: {url}  (Ctrl+C to stop)")
    if open_browser:
        _open_when_ready(url, port)
    try:
        uvicorn.run(app, host=HOST, port=port, log_level="warning")
    except Exception as exc:
        # Windowless launches have no console - leave a diagnosable trace.
        print(f"Practice Lab server failed to start: {exc!r}")
        raise
    finally:
        PORT_FILE.unlink(missing_ok=True)
    return 0


def cmd_config(config: Config) -> int:
    print("Resolved configuration:")
    for root in config.roots:
        print(f"  {root.key:<8} {root.path}  ({root.label})")
    if config.private_root is None:
        print("  (no private root configured - copy practice-lab.sample.toml "
              "to .practice-lab.local.toml to add one)")
    print(f"  editor   {config.editor_command}")
    print(f"  port     {config.port or '(auto)'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="practice-lab",
                                     description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command")
    p_start = sub.add_parser("start", help="launch the local dashboard")
    p_start.add_argument("--no-browser", action="store_true",
                         help="do not open the browser automatically")
    sub.add_parser("config", help="show the resolved configuration")
    sub.add_parser("check", help="validate configuration and exit")
    args = parser.parse_args(argv)
    _ensure_streams()

    if not args.command:
        parser.print_help()
        return 2
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Configuration problem:\n  {exc}")
        return 1

    if args.command == "start":
        return cmd_start(config, open_browser=not args.no_browser)
    if args.command == "config":
        return cmd_config(config)
    if args.command == "check":
        print("Configuration is valid.")
        return cmd_config(config)
    return 2


if __name__ == "__main__":
    sys.exit(main())
