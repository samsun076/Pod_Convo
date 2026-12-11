"""The Pod_Convo launcher app (built on this Mac by the install line) and what a click does.

A click: start the server if it isn't running, then show the app. If a window is already open it is brought
to the front instead, so there is never a second server or a second window.
"""

import fcntl
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from pod_convo.instance import Instance

START_SECONDS = 60  # the first start after install can be slow
ANSWER_SECONDS = 10  # how long a busy server may take to say how many windows are open
RECONNECT_SECONDS = 5  # windows left open when the server stopped reconnect by themselves within this
WINDOW_SECONDS = 20  # how long a new window may take to connect
BUNDLE_ID = "local.pod-convo.launcher"  # gives macOS something to remember the user's "Allow" by
WHY_CONTROL = "Pod_Convo brings its open window to the front when you click it again."
ENV_KEPT = ("POD_CONVO_SETTINGS_DIR", "POD_CONVO_PORT", "POD_CONVO_BROWSER_ARGS")  # development and testing


class Browser(Protocol):
    def open(self, url: str) -> None: ...
    def bring_forward(self, origin: str) -> bool | None:
        """Bring the window showing `origin` to the front. False: there is none. None: can't tell."""


def open_app(settings_dir: Path, port: int, browser: Browser | None = None) -> None:
    browser = browser or find_browser()
    instance = Instance(settings_dir)
    settings_dir.mkdir(parents=True, exist_ok=True)
    with open(settings_dir / "launch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one click at a time, so two quick clicks still make one window
        token = instance.token()
        running = instance.running()
        if running:
            port = running["port"]
        else:
            may_return = instance.windows_may_return()
            _start_server(settings_dir, port)
            if not _wait(lambda: _windows(port, token) is not None, START_SECONDS):
                raise SystemExit("Pod_Convo didn't start. See server.log in its settings folder.")
            if may_return:
                _wait(lambda: _windows(port, token), RECONNECT_SECONDS)
        origin = f"http://127.0.0.1:{port}"
        windows = _answer(port, token)
        if windows:
            browser.bring_forward(origin)
            return
        if windows is None and browser.bring_forward(origin) is not False:
            return  # too busy to say, and a window may be open: never risk a second one
        code = _code(port, token)
        if code is None:
            raise SystemExit("Pod_Convo isn't answering. Try again in a moment.")
        browser.open(f"{origin}/open?code={code}")
        _wait(lambda: _windows(port, token), WINDOW_SECONDS)


APPS = (("Google Chrome", "com.google.Chrome"), ("Microsoft Edge", "com.microsoft.edgemac"))


def find_browser() -> Browser:
    """Chrome or Edge: its own window, no address bar. Otherwise the default browser: a tab."""
    for name, bundle in APPS:
        for folder in (Path("/Applications"), Path.home() / "Applications"):
            if (folder / f"{name}.app").exists():
                return AppWindow(folder / f"{name}.app", bundle)
    return DefaultBrowser()


class AppWindow:
    def __init__(self, app: Path, bundle: str) -> None:
        self.app, self.bundle = app, bundle
        self.extra = shlex.split(os.environ.get("POD_CONVO_BROWSER_ARGS", ""))

    def open(self, url: str) -> None:
        subprocess.run(["/usr/bin/open", "-na", str(self.app), "--args", *self.extra, f"--app={url}"],
                       check=True, capture_output=True)

    def bring_forward(self, origin: str) -> bool | None:
        """Through the browser's own scripting (browsers ignore window.focus() for a top-level window).
        The first time, macOS asks the user once to let Pod_Convo control the browser."""
        try:  # long timeout: the first time, macOS waits for the user to click Allow
            done = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", RAISE, self._target(), origin],
                                  capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            return None
        answer = done.stdout.strip()
        return True if answer == "raised" else False if answer == "none" else None

    def _target(self) -> str:
        """The browser's bundle id; or, when POD_CONVO_BROWSER_ARGS gives its own --user-data-dir
        (development and testing), the pid of that one browser process, so the user's own browser is left alone."""
        profile = next((arg for arg in self.extra if arg.startswith("--user-data-dir=")), None)
        if not profile:
            return self.bundle
        binary = str(self.app / "Contents" / "MacOS") + "/"
        listing = subprocess.run(["/bin/ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
        for line in listing.splitlines():
            pid, _, command = line.strip().partition(" ")
            if command.startswith(binary) and profile in command.split() and "--type=" not in command:
                return pid
        return self.bundle


# Raise the window that shows `origin`: "raised", or "none" if the browser has no such window.
RAISE = """
function run([target, origin]) {
  const browser = Application(/^[0-9]+$/.test(target) ? Number(target) : target)
  if (!browser.running()) return "none"
  for (const window of browser.windows()) {
    if (window.tabs().some((tab) => tab.url().startsWith(origin + "/"))) {
      if (window.minimized()) window.minimized = false
      window.index = 1
      browser.activate()
      return "raised"
    }
  }
  return "none"
}
"""


class DefaultBrowser:
    def open(self, url: str) -> None:
        subprocess.run(["/usr/bin/open", url], check=True, capture_output=True)

    def bring_forward(self, origin: str) -> bool | None:
        return None  # a tab in some browser: no way to find it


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
    info = app / "Contents" / "Info.plist"
    for key, value in (("CFBundleIdentifier", BUNDLE_ID), ("NSAppleEventsUsageDescription", WHY_CONTROL)):
        subprocess.run(["/usr/bin/plutil", "-replace", key, "-string", value, str(info)], check=True)
    # Changing Info.plist breaks osacompile's ad-hoc signature: sign it again (still ad-hoc, built here).
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(app)], check=True, capture_output=True)
    return app


def _start_server(settings_dir: Path, port: int) -> None:
    env = os.environ | {"POD_CONVO_SETTINGS_DIR": str(settings_dir), "POD_CONVO_PORT": str(port)}
    with open(settings_dir / "server.log", "a") as log:
        subprocess.Popen(
            [sys.executable, "-m", "pod_convo"], env=env, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,  # stdout has the opening URL
            stderr=log,
        )


def _windows(port: int, token: str, timeout: float = 2) -> int | None:
    """How many windows are open, or None if the server doesn't answer."""
    answer = _api("GET", port, token, "/api/windows", timeout)
    return answer["windows"] if answer else None


def _answer(port: int, token: str) -> int | None:
    """Like _windows, but gives a busy server a while to answer."""
    end = time.monotonic() + ANSWER_SECONDS
    while True:
        windows = _windows(port, token, timeout=min(2, ANSWER_SECONDS))
        if windows is not None or time.monotonic() >= end:
            return windows
        time.sleep(0.2)


def _code(port: int, token: str) -> str | None:
    answer = _api("POST", port, token, "/api/code", 5)
    return answer["code"] if answer else None


def _api(method: str, port: int, token: str, path: str, timeout: float) -> dict | None:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", method=method,
        headers={"Host": f"127.0.0.1:{port}", "Cookie": f"pod_convo_token={token}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except (OSError, ValueError):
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
