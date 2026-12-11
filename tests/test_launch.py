import os
import signal
import subprocess
import threading
from pathlib import Path

import httpx
import pytest

from pod_convo import launcher
from pod_convo.instance import Instance


def test_show_counts_open_windows_and_brings_them_forward(opened):
    _, client = opened
    assert client.post("/api/show").json() == {"windows": 0}

    seen: list[str] = []
    connected = threading.Event()

    def window() -> None:  # one open app window = one live-updates stream
        with httpx.Client(base_url=str(client.base_url), cookies=client.cookies) as own:
            with own.stream("GET", "/api/events") as stream:
                for line in stream.iter_lines():
                    if line.startswith("event: "):
                        seen.append(line.removeprefix("event: "))
                        connected.set()
                    if "focus" in seen:
                        return

    thread = threading.Thread(target=window, daemon=True)
    thread.start()
    assert connected.wait(5)

    assert client.post("/api/show").json() == {"windows": 1}
    thread.join(5)
    assert seen == ["hello", "focus"]


@pytest.fixture
def launch(settings_dir, free_port):
    """Clicks the launcher (temp settings, a free port) with a fake browser whose windows really connect.
    Stops the server it started."""
    windows: list[str] = []

    def browser(url: str) -> None:  # a window: follow the opening URL, then hold the live-updates stream
        windows.append(url)
        threading.Thread(target=hold_window, args=(url,), daemon=True).start()

    def click() -> None:
        launcher.open_app(settings_dir, free_port, open_window=browser)

    click.windows = windows
    yield click
    running = Instance(settings_dir).running()
    if running:
        os.kill(running["pid"], signal.SIGKILL)


def hold_window(url: str) -> None:
    try:
        with httpx.Client(follow_redirects=True) as window:
            window.get(url)
            with window.stream("GET", url.split("/open")[0] + "/api/events") as stream:
                for _ in stream.iter_lines():
                    pass
    except httpx.HTTPError:
        pass  # the server was stopped at the end of the test


def test_clicking_the_launcher_twice_gives_one_server_and_one_window(launch, settings_dir, free_port):
    launch()
    server = Instance(settings_dir).running()
    assert server["port"] == free_port
    assert len(launch.windows) == 1
    assert launch.windows[0].startswith(f"http://127.0.0.1:{free_port}/open?token=")

    launch()
    assert Instance(settings_dir).running() == server
    assert len(launch.windows) == 1


def test_make_launcher_builds_an_app_that_runs_pod_convo_open(tmp_path):
    app = launcher.make_launcher(Path("/Users/someone/.local/bin/pod-convo"), apps=tmp_path)
    assert app == tmp_path / "Pod_Convo.app"
    script = subprocess.run(["/usr/bin/osadecompile", str(app / "Contents/Resources/Scripts/main.scpt")],
                            capture_output=True, text=True, check=True).stdout
    assert "/Users/someone/.local/bin/pod-convo open" in script
