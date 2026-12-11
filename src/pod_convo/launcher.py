"""The Pod_Convo launcher app (built on this Mac by the install line) and what a click does.

A click: start the server if it isn't running, then show the app. If a window is already open it comes
forward instead, so there is never a second server or a second window.
"""

import fcntl
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from pod_convo.instance import Instance

START_SECONDS = 60  # the first start after install can be slow
WINDOW_SECONDS = 20  # how long a new window may take to connect
RECONNECT_SECONDS = 3  # after a crash, open windows reconnect by themselves within this
ENV_KEPT = ("POD_CONVO_SETTINGS_DIR", "POD_CONVO_PORT", "POD_CONVO_BROWSER_ARGS")  # development and testing


def open_app(settings_dir: Path, port: int, open_window: Callable[[str], None] | None = None) -> None:
    open_window = open_window or browser()
    instance = Instance(settings_dir)
    settings_dir.mkdir(parents=True, exist_ok=True)
    with open(settings_dir / "launch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one click at a time, so two quick clicks still make one window
        token = instance.token()
        running = instance.running()
        if running:
            port = running["port"]
            if _show(port, token):
                return
        else:
            died = instance.died()
            _start_server(settings_dir, port)
            if not _wait(lambda: _show(port, token) is not None, START_SECONDS):
                raise SystemExit("Pod_Convo didn't start. See server.log in its settings folder.")
            if died and _wait(lambda: _show(port, token), RECONNECT_SECONDS):
                return  # the window that was open when it died is back
        open_window(f"http://127.0.0.1:{port}/open?token={token}")
        _wait(lambda: _show(port, token), WINDOW_SECONDS)


def browser() -> Callable[[str], None]:
    """Its own window (no address bar) in Chrome or Edge; otherwise a tab in the default browser."""
    extra = shlex.split(os.environ.get("POD_CONVO_BROWSER_ARGS", ""))
    for name in ("Google Chrome", "Microsoft Edge"):
        for folder in (Path("/Applications"), Path.home() / "Applications"):
            app = folder / f"{name}.app"
            if app.exists():
                return lambda url: subprocess.run(
                    ["/usr/bin/open", "-na", str(app), "--args", *extra, f"--app={url}"], check=True)
    return lambda url: subprocess.run(["/usr/bin/open", url], check=True)


def make_launcher(pod_convo: Path, apps: Path | None = None) -> Path:
    """Build Pod_Convo.app in ~/Applications (Spotlight finds it; it can go in the Dock).
    Built here with macOS's own osacompile, so Gatekeeper never asks about it."""
    apps = apps or Path.home() / "Applications"
    apps.mkdir(parents=True, exist_ok=True)
    env = {"HOME": str(Path.home())} | {key: os.environ[key] for key in ENV_KEPT if key in os.environ}
    command = " ".join(
        [f"{key}={shlex.quote(value)}" for key, value in env.items()] + [shlex.quote(str(pod_convo)), "open"])
    script = (
        "try\n"
        f'  do shell script "{_applescript_string(command)}"\n'
        "on error errorText\n"
        '  display alert "Pod_Convo couldn\'t open." message errorText\n'
        "end try"
    )
    app = apps / "Pod_Convo.app"
    subprocess.run(["/usr/bin/osacompile", "-o", str(app), "-e", script], check=True, capture_output=True)
    return app


def _start_server(settings_dir: Path, port: int) -> None:
    env = os.environ | {"POD_CONVO_SETTINGS_DIR": str(settings_dir), "POD_CONVO_PORT": str(port)}
    with open(settings_dir / "server.log", "a") as log:
        subprocess.Popen(
            [sys.executable, "-m", "pod_convo"], env=env, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,  # stdout has the opening URL (the token)
            stderr=log,
        )


def _show(port: int, token: str) -> int | None:
    """Open windows (and bring them forward), or None if the server doesn't answer."""
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/show", method="POST",
        headers={"Host": f"127.0.0.1:{port}", "Cookie": f"pod_convo_token={token}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            return json.load(response)["windows"]
    except (OSError, ValueError, KeyError):
        return None


def _wait(done: Callable[[], object], seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if done():
            return True
        time.sleep(0.2)
    return False


def _applescript_string(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')
