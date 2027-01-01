"""Start TimeFold with one command: python run.py

It creates its own Python environment, installs what is missing, and switches the machine on in your browser.
Python is all you need. There is nothing to build.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(cmd: list, cwd: Path) -> None:
    if subprocess.run([str(c) for c in cmd], cwd=cwd, check=False).returncode:
        sys.exit(f"\nThis step failed: {' '.join(map(str, cmd))}\nRead the message above, fix it, and start again.")


def main() -> None:
    p = argparse.ArgumentParser(description="Start TimeFold")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true", help="do not open the browser")
    a = p.parse_args()
    if sys.version_info < (3, 11):  # noqa: UP036
        sys.exit("TimeFold needs Python 3.11 or newer.")

    stamp, req = VENV / ".installed", ROOT / "requirements.txt"
    want = f"{sys.version_info[0]}.{sys.version_info[1]}\n{req.read_text()}"
    if not stamp.exists() or stamp.read_text() != want:
        print("Creating a Python environment")
        # --clear also repairs an environment that was left unfinished or made by another Python version.
        run([sys.executable, "-m", "venv", "--clear", VENV], ROOT)
        print("Installing Python packages. This happens once and takes a few minutes.")
        run([PY, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", req], ROOT)
        stamp.write_text(want)

    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", a.port)) == 0:
            sys.exit(
                f"Port {a.port} is already in use. TimeFold may already be running.\n"
                f"Open http://localhost:{a.port} or start with: python run.py --port 8001"
            )

    url = f"http://localhost:{a.port}"
    print(f"\nTimeFold is starting at {url}\nKeep this window open. Press Ctrl+C to stop.\n")

    def open_when_ready() -> None:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{a.port}/api/health", timeout=1)
                webbrowser.open(url)
                return
            except OSError:
                time.sleep(0.5)

    if not a.no_browser:
        threading.Thread(target=open_when_ready, daemon=True).start()
    server = [str(PY), "-m", "uvicorn", "timefold.server:app", "--port", str(a.port), "--log-level", "warning"]
    with contextlib.suppress(KeyboardInterrupt):
        subprocess.run(server, cwd=ROOT, check=False)


if __name__ == "__main__":
    main()
