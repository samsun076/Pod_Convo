"""The real `pod-convo` command, run as its own process. Its one network edge (the yt-dlp update through
uv) is faked with `fake_uv`."""

import json
import os
import signal
import socket
import subprocess
import sys
import time

import httpx
import pytest

from pod_convo.server import COOKIE


@pytest.fixture
def run(settings_dir, free_port, fake_uv):
    """Runs `pod-convo` (temp settings folder, a free port, fake uv). Stops what it started."""
    env = os.environ | {"POD_CONVO_SETTINGS_DIR": str(settings_dir), "POD_CONVO_PORT": str(free_port)}
    started: list[subprocess.Popen] = []

    def start() -> subprocess.Popen:
        process = subprocess.Popen([sys.executable, "-m", "pod_convo"], env=env, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        started.append(process)
        opening = process.stdout.readline()
        if "Pod_Convo is running" in opening:
            process.opening_url = opening.split("Open: ")[1].strip()
            wait_until_listening(free_port)
        return process

    yield start
    for process in started:
        if process.poll() is None:
            process.kill()
            process.wait()


def wait_until_listening(port: int) -> None:
    for _ in range(300):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    raise AssertionError("the server never listened")


def test_a_second_server_refuses_to_start(run, settings_dir):
    first = run()

    second = run()
    assert second.wait(30) != 0
    assert "already running" in second.stderr.read()
    assert first.poll() is None
    assert json.loads((settings_dir / "running.json").read_text())["pid"] == first.pid


def test_the_opening_url_carries_a_one_time_code_not_the_token(run, settings_dir):
    server = run()
    token = (settings_dir / "token").read_text().strip()
    assert (settings_dir / "token").stat().st_mode & 0o777 == 0o600
    assert "code=" in server.opening_url and token not in server.opening_url
    with httpx.Client(follow_redirects=True) as window:
        assert window.get(server.opening_url).status_code == 200
        assert window.cookies[COOKIE] == token


def test_an_open_window_keeps_working_after_a_clean_restart(run, settings_dir, fake_uv):
    first = run()
    token = (settings_dir / "token").read_text().strip()
    first.send_signal(signal.SIGTERM)
    assert first.wait(30) == 0
    assert not (settings_dir / "running.json").exists()  # a clean stop says so

    again = run()
    with httpx.Client(cookies={COOKIE: token}) as window:  # the cookie the window already holds
        assert window.get(again.opening_url.split("/open")[0] + "/api/problems").status_code == 200
    assert "pip install" in fake_uv.read_text()  # the yt-dlp update went to the fake, not the network


def test_quit_pod_convo_stops_the_server(run, settings_dir):
    server = run()
    with httpx.Client(follow_redirects=True) as client:
        client.get(server.opening_url)
        base = server.opening_url.split("/open")[0]
        assert client.post(f"{base}/api/quit").status_code == 200
    assert server.wait(15) == 0
    assert not (settings_dir / "running.json").exists()
