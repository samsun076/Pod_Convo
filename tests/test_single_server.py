import json
import os
import signal
import socket
import subprocess
import sys
import time

import pytest


@pytest.fixture
def run(settings_dir, free_port):
    """Runs the real `pod-convo` command (temp settings folder, a free port). Stops what it started."""
    env = os.environ | {"POD_CONVO_SETTINGS_DIR": str(settings_dir), "POD_CONVO_PORT": str(free_port)}
    started: list[subprocess.Popen] = []

    def start() -> subprocess.Popen:
        process = subprocess.Popen([sys.executable, "-m", "pod_convo"], env=env, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        started.append(process)
        return process

    yield start
    for process in started:
        if process.poll() is None:
            process.kill()
            process.wait()


def opening_url(process: subprocess.Popen) -> str:
    line = process.stdout.readline()
    assert "Pod_Convo is running" in line, line + process.stderr.read()
    return line.split("Open: ")[1].strip()


def wait_until_listening(port: int) -> None:
    for _ in range(300):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    raise AssertionError("the server never listened")


def test_a_second_server_refuses_to_start(run, settings_dir):
    first = run()
    opening_url(first)

    second = run()
    assert second.wait(30) != 0
    assert "already running" in second.stderr.read()
    assert first.poll() is None
    assert json.loads((settings_dir / "running.json").read_text())["pid"] == first.pid


def test_the_token_stays_the_same_after_a_restart(run, settings_dir):
    first = run()
    url = opening_url(first)
    port = int(url.split(":")[2].split("/")[0])
    wait_until_listening(port)
    first.send_signal(signal.SIGTERM)
    first.wait(30)
    assert not (settings_dir / "running.json").exists()  # a clean stop says so

    again = run()
    assert opening_url(again) == url
