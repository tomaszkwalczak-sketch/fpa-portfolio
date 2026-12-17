"""Starts the whole app on this machine for the end-to-end test: the real API and the real website build.

The bot check uses Cloudflare's published TEST keys (they accept everybody), and Claude is the local stand-in.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.request import urlopen

APP = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "out"
# another program may be using these on a PC: E2E_API_PORT and E2E_WEB_PORT choose others
API_PORT, WEB_PORT = int(os.environ.get("E2E_API_PORT", 8765)), int(os.environ.get("E2E_WEB_PORT", 4173))
API_URL, SITE_URL = f"http://127.0.0.1:{API_PORT}", f"http://127.0.0.1:{WEB_PORT}"
TURNSTILE_TEST_SECRET = "1x0000000000000000000000000000000AA"  # published by Cloudflare for tests; not a secret


def _answers(url: str) -> bool:
    try:
        with urlopen(url, timeout=2) as response:  # noqa: S310  (a local address)
            return response.status == 200
    except OSError:
        return False


def _wait(url: str, process: subprocess.Popen, log: Path, seconds: float = 90) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if process.poll() is not None:
            break
        if _answers(url):
            return
        time.sleep(0.5)
    raise RuntimeError(f"{url} did not start. Its log:\n{log.read_text(encoding='utf-8', errors='replace')[-4000:]}")


def _start(name: str, command: list[str], cwd: Path, env: dict) -> tuple[subprocess.Popen, Path]:
    OUT.mkdir(exist_ok=True)
    log = OUT / f"{name}.log"
    with log.open("w", encoding="utf-8") as stream:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)  # noqa: S603
    return process, log


def build_web() -> None:
    """The same build as the deploy, pointed at the local API."""
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("npm is not on the PATH")
    env = {**os.environ, "VITE_API_BASE": API_URL}
    env.pop("VITE_TURNSTILE_SITE_KEY", None)  # without it the page uses Cloudflare's test key
    subprocess.run([npm, "run", "build"], cwd=APP / "web", env=env, check=True)  # noqa: S603


@contextlib.contextmanager
def running(conn_string: str, claude_url: str) -> Iterator[str]:
    """The address of the website while the API and the site run."""
    for url in (f"{API_URL}/api/forecast/health", f"{SITE_URL}/forecast/"):
        if _answers(url):
            raise RuntimeError(f"Something is already running at {url}: stop it first, or the test would use it.")
    env = {
        **os.environ,
        "FINANCEHUB_CONN": conn_string,
        "CORS_ORIGINS": SITE_URL,
        "TURNSTILE_SECRET": TURNSTILE_TEST_SECRET,
        # both are set here, so neither a real key nor a real address can come from the shell or from api/.env
        "ANTHROPIC_API_KEY": "stand-in-not-a-key",
        "ANTHROPIC_BASE_URL": claude_url,
        # every test opens its own browser, so a few more than the five an hour of a real visitor (the limit itself is tested elsewhere)
        "LIMIT_SESSION_START_PER_HOUR": "50",
        # the API reads the database again after this many seconds, so a baseline run stored by a test shows within moments
        "CONTEXT_TTL_SECONDS": "2",
    }
    api = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(API_PORT)]
    vite = APP / "web" / "node_modules" / "vite" / "bin" / "vite.js"
    web = [shutil.which("node") or "node", str(vite), "preview", "--host", "127.0.0.1", "--port", str(WEB_PORT), "--strictPort"]
    started = []
    try:
        for name, command, cwd, url in (
            ("api", api, APP / "api", f"{API_URL}/api/forecast/health"),
            ("web", web, APP / "web", f"{SITE_URL}/forecast/"),
        ):
            process, log = _start(name, command, cwd, env)
            started.append(process)
            _wait(url, process, log)
        yield SITE_URL
    finally:
        for process in started:
            process.terminate()
        for process in started:
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=15)
