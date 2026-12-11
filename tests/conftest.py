import json
import socket
import subprocess
import threading
import time
import urllib.error

import httpx
import pytest
import uvicorn

from pod_convo.server import create_app
from pod_convo.youtube import YouTube

TOKEN = "test-token"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def video(id="1bR0gtecoHU", **overrides) -> dict:
    """yt-dlp `-J` output for one public English video, as YouTube sends it today."""
    meta = {
        "id": id,
        "title": "Databricks CEO: AGI Is Already Here",
        "channel": "All-In Podcast",
        "uploader": "All-In Podcast",
        "channel_url": "https://www.youtube.com/channel/UCESLZhusAkFfsNsApnjF_Cg",
        "webpage_url": f"https://www.youtube.com/watch?v={id}",
        "upload_date": "20261117",
        "duration": 3726,
        "language": "en-US",
        "live_status": "not_live",
        "description": "Ali Ghodsi joins the besties.",
        "chapters": [{"start_time": 0.0, "end_time": 95.0, "title": "Intro"}],
        "thumbnails": [
            {"url": f"https://i.ytimg.com/vi/{id}/hqdefault.jpg", "preference": -7},
            {"url": f"https://i.ytimg.com/vi/{id}/maxresdefault.jpg", "preference": -1},
            {"url": f"https://i.ytimg.com/vi_webp/{id}/maxresdefault.webp", "preference": 0},
        ],
    }
    return meta | overrides


class FakeYtDlp:
    """Stands in for the yt-dlp command. Answers with metadata, or with an error line."""

    def __init__(self) -> None:
        self.answers: dict[str, dict | str] = {}
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess:
        self.calls.append(args)
        url = args[-1]
        answer = next((a for id, a in self.answers.items() if id in url), None)
        if answer is None:
            return subprocess.CompletedProcess(args, 1, "", "ERROR: [youtube] x: This video is unavailable\n")
        if isinstance(answer, str):
            return subprocess.CompletedProcess(args, 1, "", answer)
        return subprocess.CompletedProcess(args, 0, json.dumps(answer), "")


@pytest.fixture
def ytdlp() -> FakeYtDlp:
    fake = FakeYtDlp()
    fake.answers["1bR0gtecoHU"] = video()
    return fake


@pytest.fixture
def episode_folder(tmp_path):
    return tmp_path / "Pod_Convo"


@pytest.fixture
def missing_thumbnails() -> set[str]:
    """Thumbnail URLs that answer 404, like YouTube does for videos with no HD picture."""
    return set()


@pytest.fixture
def server(tmp_path, ytdlp, episode_folder, missing_thumbnails):
    """A real Pod_Convo server on 127.0.0.1, with a temp settings folder and a fake YouTube."""
    settings_dir = tmp_path / "Application Support"
    settings_dir.mkdir()
    (settings_dir / "settings.json").write_text(json.dumps({"episode_folder": str(episode_folder)}))
    def download(url: str) -> bytes:
        if url in missing_thumbnails:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return b"\xff\xd8 jpeg from " + url.encode()

    youtube = YouTube(run=ytdlp, download=download)
    port = _free_port()
    app = create_app(token=TOKEN, port=port, settings_dir=settings_dir, youtube=youtube)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    while not srv.started:
        time.sleep(0.01)
    yield app, f"http://127.0.0.1:{port}"
    srv.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def opened(server):
    """A client that went through the opening URL, so it holds the token cookie."""
    app, base = server
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?token={TOKEN}")
        yield app, client
