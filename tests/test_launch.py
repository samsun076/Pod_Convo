"""The launcher: what a click on Pod_Convo.app does. The browser is faked (its windows really connect, and
reconnect like the web app does); the server is the real `pod-convo`, with a fake uv for its network edge."""

import os
import plistlib
import signal
import subprocess
import threading
from pathlib import Path

import httpx
import pytest

from pod_convo import launcher
from pod_convo.instance import Instance


def test_windows_counts_open_live_update_streams(opened):
    _, client = opened
    assert client.get("/api/windows").json() == {"windows": 0}
    with httpx.Client(base_url=str(client.base_url), cookies=client.cookies) as window:
        with window.stream("GET", "/api/events") as stream:
            lines = stream.iter_lines()  # keep it: a dropped iterator closes the stream
            next(lines)  # connected
            assert client.get("/api/windows").json() == {"windows": 1}


class FakeWindow:
    """One app window: follows the opening URL, then holds the live-updates stream and reconnects
    by itself whenever the server goes away, like the web app's Stopped page."""

    def __init__(self, url: str) -> None:
        self.url, self.origin = url, url.split("/open")[0]
        self.closed = threading.Event()
        self.client = httpx.Client(follow_redirects=True, timeout=5)
        threading.Thread(target=self._live, daemon=True).start()

    def _live(self) -> None:
        self.client.get(self.url)
        while not self.closed.is_set():
            try:
                with self.client.stream("GET", f"{self.origin}/api/events") as stream:
                    for _ in stream.iter_lines():
                        if self.closed.is_set():
                            return
            except httpx.HTTPError:
                pass
            self.closed.wait(1.5)  # like the real page: it takes a moment to notice the server is back


class FakeBrowser:
    def __init__(self) -> None:
        self.windows: list[FakeWindow] = []
        self.raised = 0

    def open(self, url: str) -> None:
        self.windows.append(FakeWindow(url))

    def bring_forward(self, origin: str) -> bool:
        found = any(w.origin == origin and not w.closed.is_set() for w in self.windows)
        self.raised += found
        return found


@pytest.fixture
def launch(settings_dir, free_port, fake_uv):
    """Clicks the launcher (temp settings, a free port, a fake browser). Stops the server it started."""
    browser = FakeBrowser()

    def click() -> None:
        launcher.open_app(settings_dir, free_port, browser=browser)

    click.browser = browser
    click.server = lambda: Instance(settings_dir).running()
    yield click
    for window in browser.windows:
        window.closed.set()
    server = click.server()
    if server:
        os.kill(server["pid"], signal.SIGKILL)


def stop(pid: int, sig: int) -> None:
    os.kill(pid, sig)
    os.waitpid(pid, 0)  # the launcher ran in this test process, so the server is our child: reap it


def test_clicking_twice_gives_one_server_and_one_window_brought_forward(launch, free_port):
    launch()
    server = launch.server()
    assert server["port"] == free_port
    assert len(launch.browser.windows) == 1
    assert launch.browser.windows[0].url.startswith(f"http://127.0.0.1:{free_port}/open?code=")

    launch()
    assert launch.server() == server
    assert len(launch.browser.windows) == 1
    assert launch.browser.raised == 1


@pytest.mark.parametrize("how", [signal.SIGTERM, signal.SIGKILL], ids=["clean stop", "crash"])
def test_after_the_server_stopped_with_a_window_open_a_click_reuses_that_window(launch, how):
    launch()
    old = launch.server()
    stop(old["pid"], how)

    launch()
    assert launch.server()["pid"] != old["pid"]
    assert len(launch.browser.windows) == 1  # the open window reconnected; no second one
    assert launch.browser.raised == 1


def test_a_server_too_busy_to_answer_never_gets_a_second_window(launch, monkeypatch):
    monkeypatch.setattr(launcher, "ANSWER_SECONDS", 1)
    launch()
    pid = launch.server()["pid"]
    os.kill(pid, signal.SIGSTOP)  # frozen: it holds the lock but answers nothing
    try:
        launch()
    finally:
        os.kill(pid, signal.SIGCONT)
    assert len(launch.browser.windows) == 1
    assert launch.browser.raised == 1


def test_make_launcher_builds_an_app_that_runs_pod_convo_open(tmp_path):
    app = launcher.make_launcher(Path("/Users/someone/.local/bin/pod-convo"), apps=tmp_path)
    assert app == tmp_path / "Pod_Convo.app"
    script = subprocess.run(["/usr/bin/osadecompile", str(app / "Contents/Resources/Scripts/main.scpt")],
                            capture_output=True, text=True, check=True).stdout
    assert "/Users/someone/.local/bin/pod-convo open" in script
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == "local.pod-convo.launcher"  # so macOS remembers "Allow" for it
    assert "front" in info["NSAppleEventsUsageDescription"]
    subprocess.run(["/usr/bin/codesign", "--verify", str(app)], check=True)
