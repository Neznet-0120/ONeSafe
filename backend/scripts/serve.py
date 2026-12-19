"""Run the whole backend with one command and keep it running.

Starts the API (uvicorn) and, if TELEGRAM_BOT_TOKEN is set, the Telegram bot. If either
process exits unexpectedly it is restarted (with growing pauses, up to 30 s). Ctrl+C or
SIGTERM stops both cleanly. Output of both goes to this terminal.

Usage (from backend/):  python scripts/serve.py [--host 0.0.0.0] [--port 8000] [--no-bot]
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings

MAX_BACKOFF_S = 30.0
STABLE_AFTER_S = 60.0  # a process that ran this long resets its backoff


@dataclass
class Child:
    name: str
    cmd: list[str]
    env: dict[str, str] = field(default_factory=dict)
    proc: subprocess.Popen | None = None
    started_at: float = 0.0
    backoff: float = 1.0
    restart_at: float = 0.0
    restarts: int = 0

    def start(self) -> None:
        self.proc = subprocess.Popen(self.cmd, cwd=BACKEND, env={**os.environ, **self.env})
        self.started_at = time.monotonic()
        log(f"{self.name} started (pid {self.proc.pid})")

    def check(self) -> None:
        """Restart the process if it died; called once a second."""
        now = time.monotonic()
        if self.proc is None:
            if now >= self.restart_at:
                self.start()
            return
        code = self.proc.poll()
        if code is None:
            if now - self.started_at > STABLE_AFTER_S:
                self.backoff = 1.0
            return
        self.restarts += 1
        log(f"{self.name} exited with code {code}; restart #{self.restarts} in {self.backoff:.0f}s")
        self.proc = None
        self.restart_at = now + self.backoff
        self.backoff = min(self.backoff * 2, MAX_BACKOFF_S)

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            log(f"{self.name} stopped")


def log(text: str) -> None:
    print(f"[serve {time.strftime('%H:%M:%S')}] {text}", flush=True)


def wait_healthy(url: str, timeout_s: float = 60.0) -> dict | None:
    """The /api/health body once the API answers, or None after timeout_s."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:  # local URL
                if r.status == 200:
                    return json.loads(r.read())
        except (OSError, ValueError):
            pass
        time.sleep(1)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-bot", action="store_true", help="run only the API")
    a = ap.parse_args()

    for name in settings.insecure_defaults():
        log(f"WARNING: {name} in .env is still the example value — change it before deploying")

    py = sys.executable
    api = Child("api", [py, "-m", "uvicorn", "app.main:app", "--host", a.host, "--port", str(a.port)])
    children = [api]
    if not a.no_bot and settings.TELEGRAM_BOT_TOKEN:
        children.append(Child("bot", [py, "-m", "bot"], env={"BOT_BACKEND_URL": f"http://127.0.0.1:{a.port}"}))
    elif not a.no_bot:
        log("TELEGRAM_BOT_TOKEN is empty — starting the API only")

    stopping = False

    def on_signal(signum, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)

    api.start()
    health = f"http://127.0.0.1:{a.port}/api/health"
    status = wait_healthy(health)
    if status is None:
        log("API did not answer in 60 s — check the output above")
    elif not status.get("ok"):
        log(f"API is up but NOT ready: {status}. Empty legal base? Run: python scripts/load_legal.py")
    else:
        log(
            f"API is ready: {status['legal_chunks']} legal chunks, {status['reports_indexed']} reports, "
            f"AI {status['llm_state']}"
        )
    for child in children[1:]:
        child.start()

    try:
        while not stopping:
            for child in children:
                child.check()
            time.sleep(1)
    finally:
        for child in reversed(children):
            child.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
