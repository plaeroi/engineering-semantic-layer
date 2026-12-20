"""Local-only launcher for ESL Engineering Studio with health checks and process management."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Sequence
from pathlib import Path

import uvicorn

from esl.studio.app import create_studio_app
from esl.version import ESL_VERSION


def _state_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    root = Path(base) / "ESL-Studio" if base else Path.home() / ".esl-studio"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _state_file() -> Path:
    return _state_dir() / "state.json"


def _log_file() -> Path:
    return _state_dir() / "studio.log"


def _write_log(message: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    with _log_file().open("a", encoding="utf-8") as fh:
        fh.write(f"[{ts}] {message}\n")


def _is_port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            return int(resp.status) == 200
    except Exception:
        return False


def _is_pid_esl_owned(pid: int) -> bool:
    if sys.platform == "win32":
        try:
            proc = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine",
                ],
                capture_output=True,
                text=True,
                timeout=5,
            )
            cmdline = (proc.stdout or "").lower()
            return "esl-studio" in cmdline or "esl.studio" in cmdline
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _terminate_pid_tree(pid: int) -> bool:
    if not _is_pid_esl_owned(pid):
        return False
    if sys.platform == "win32":
        res = subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
        )
        return res.returncode == 0
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    except OSError:
        return False


def stop_running_studio() -> int:
    """Safely stop only the ESL-owned Engineering Studio process recorded in state.json."""
    sf = _state_file()
    if not sf.exists():
        print("No running ESL Engineering Studio instance found.")
        return 0
    try:
        data = json.loads(sf.read_text(encoding="utf-8"))
        pid = int(data["pid"])
    except Exception:
        sf.unlink(missing_ok=True)
        print("Cleared stale ESL Engineering Studio state file.")
        return 0

    if _terminate_pid_tree(pid):
        sf.unlink(missing_ok=True)
        _write_log(f"Stopped ESL Engineering Studio process PID={pid}.")
        print(f"[OK] Stopped ESL Engineering Studio (PID {pid}).")
        return 0

    sf.unlink(missing_ok=True)
    print("ESL Engineering Studio process is no longer running (cleaned stale state).")
    return 0


def _read_existing_state() -> dict[str, object] | None:
    sf = _state_file()
    if not sf.exists():
        return None
    try:
        data = json.loads(sf.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "pid" in data and "url" in data:
            return data
    except Exception:
        return None
    return None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="esl-studio", description="Launch local ESL Engineering Studio.")
    parser.add_argument("--backend-port", type=int, default=8765)
    parser.add_argument("--frontend-port", type=int, default=5173)
    parser.add_argument("--backend-only", action="store_true", help="Start only the FastAPI backend.")
    parser.add_argument("--no-browser", action="store_true", help="Do not open the web browser automatically.")
    parser.add_argument("--no-auth", action="store_true", help="Disable local session token (dev only).")
    parser.add_argument("--stop", action="store_true", help="Stop the running ESL Engineering Studio instance.")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.stop:
        return stop_running_studio()

    host = "127.0.0.1"
    backend_url = f"http://{host}:{args.backend_port}"

    # Duplicate-instance detection
    existing = _read_existing_state()
    if existing is not None:
        existing_url = str(existing["url"])
        existing_pid = int(str(existing["pid"]))
        if _is_pid_esl_owned(existing_pid) and _http_ok(f"{backend_url}/api/v1/health"):
            print("============================================================")
            print("  ENGINEERING SEMANTIC LAYER")
            print(f"  Engineering Studio v{ESL_VERSION}")
            print("============================================================")
            print(f"[OK] ESL Engineering Studio is already running at {existing_url}")
            if not args.no_browser:
                webbrowser.open(existing_url)
            return 0
        _state_file().unlink(missing_ok=True)

    if _is_port_in_use(host, args.backend_port):
        print(
            f"[ERROR] Port {args.backend_port} on {host} is already occupied by another process.",
            file=sys.stderr,
        )
        _write_log(f"Startup aborted: port {args.backend_port} occupied.")
        return 1

    print("============================================================")
    print("  ENGINEERING SEMANTIC LAYER")
    print(f"  Engineering Studio v{ESL_VERSION}")
    print("============================================================")
    print(f"[OK] Python environment ({sys.version.split()[0]})")

    # Verify scientific engine
    from esl import Quantity

    _ = Quantity(1.0, "m", kind="length")
    print("[OK] Scientific engine")

    repo_root = Path(__file__).resolve().parents[3]
    studio_dir = repo_root / "studio"
    dist_dir = studio_dir / "dist"
    use_prod_dist = (not args.backend_only) and (dist_dir / "index.html").is_file()

    token = None if args.no_auth else secrets.token_urlsafe(24)
    allowed_origins = (
        f"http://127.0.0.1:{args.backend_port}",
        f"http://localhost:{args.backend_port}",
        f"http://127.0.0.1:{args.frontend_port}",
        f"http://localhost:{args.frontend_port}",
    )
    app = create_studio_app(
        session_token=token,
        allowed_origins=allowed_origins,
        frontend_dist_dir=dist_dir if use_prod_dist else None,
    )

    fe_proc: subprocess.Popen[bytes] | None = None
    target_url = backend_url

    if not args.backend_only and not use_prod_dist:
        if not studio_dir.exists():
            print("[ERROR] Studio frontend directory not found. Run Setup ESL Studio.bat.", file=sys.stderr)
            return 1
        if _is_port_in_use(host, args.frontend_port):
            print(f"[ERROR] Frontend port {args.frontend_port} is already occupied.", file=sys.stderr)
            return 1
        env_vars = {**os.environ, "VITE_ESL_API_URL": backend_url}
        if token:
            env_vars["VITE_ESL_SESSION_TOKEN"] = token
        fe_proc = subprocess.Popen(
            ["npm", "run", "dev", "--", "--port", str(args.frontend_port)],
            cwd=str(studio_dir),
            env=env_vars,
            shell=(sys.platform == "win32"),
        )
        target_url = f"http://{host}:{args.frontend_port}"

    config = uvicorn.Config(app, host=host, port=args.backend_port, log_level="warning")
    server = uvicorn.Server(config)

    _state_file().write_text(
        json.dumps({"pid": os.getpid(), "url": target_url, "backend_port": args.backend_port}),
        encoding="utf-8",
    )
    _write_log(f"Starting ESL Studio on {target_url} (prod_dist={use_prod_dist}).")

    def _wait_and_announce() -> None:
        deadline = time.monotonic() + 20.0
        backend_ready = False
        frontend_ready = args.backend_only
        while time.monotonic() < deadline:
            if not backend_ready and _http_ok(f"{backend_url}/api/v1/health"):
                backend_ready = True
                print(f"[OK] Backend API ({backend_url})")
            if backend_ready and not frontend_ready and _http_ok(target_url):
                frontend_ready = True
                mode_label = "production build" if use_prod_dist else "Vite dev server"
                print(f"[OK] Frontend application ({mode_label})")
            if backend_ready and frontend_ready:
                auth_label = "disabled (--no-auth)" if token is None else "loopback + HttpOnly token"
                print(f"[OK] Session authorization ({auth_label})")
                print("")
                print("ENGINEERING STUDIO READY")
                print(f"URL: {target_url}")
                print("Close this window or run Stop ESL Studio.bat to shut down.")
                print("============================================================")
                if not args.no_browser:
                    webbrowser.open(target_url)
                return
            time.sleep(0.25)
        print("[ERROR] Studio health check timed out.", file=sys.stderr)
        _write_log("Startup health check timed out.")
        server.should_exit = True

    watcher = threading.Thread(target=_wait_and_announce, daemon=True)
    watcher.start()

    try:
        server.run()
    finally:
        _state_file().unlink(missing_ok=True)
        if fe_proc is not None and fe_proc.poll() is None:
            fe_proc.terminate()
            fe_proc.wait(timeout=5)
        _write_log("ESL Engineering Studio shut down cleanly.")
    return 0
