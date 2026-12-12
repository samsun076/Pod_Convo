import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import uvicorn

from pod_convo.server import create_app
from pod_convo.speech import EngineFailed, EngineStopped
from pod_convo.youtube import YouTube

TOKEN = "test-token"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(autouse=True)
def no_helper_download(monkeypatch):
    """The app fetches the speaker-label helper from GitHub at start. In tests that goes nowhere (and fails quietly),
    also for a real `pod-convo` run as its own process."""
    monkeypatch.setenv("POD_CONVO_HELPER_URL", "http://127.0.0.1:9/no-helper.tar.gz")


@pytest.fixture(autouse=True)
def own_codex_home(tmp_path, monkeypatch):
    """Codex reads its config (the MCP servers to switch off) from CODEX_HOME. Tests point it at an empty folder, so
    none of them reads the user's real ~/.codex."""
    home = tmp_path / "codex-home"
    home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(home))


@pytest.fixture(autouse=True)
def own_claude_config(tmp_path, monkeypatch):
    """The same for `claude`: a test that starts a real `pod-convo` (its own process, with the real `claude` on PATH)
    and gets it to ask an AI would otherwise run the user's signed-in `claude` with their real config."""
    config = tmp_path / "claude-config"
    config.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))


@pytest.fixture
def free_port() -> int:
    return _free_port()


@pytest.fixture
def fake_uv(tmp_path, monkeypatch):
    """Stands in for uv (and so the network) when a test runs the real `pod-convo` as its own process:
    the yt-dlp update at start goes to this. Returns the file it logs each call to."""
    log, uv = tmp_path / "uv.log", tmp_path / "fake-uv"
    log.touch()
    uv.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\n')
    uv.chmod(0o755)
    monkeypatch.setenv("UV", str(uv))
    return log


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
        self.downloads, self.held, self.downloaded, self.download_args = {}, set(), [], []
        self.updates, self.update_error = 0, None

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess:
        self.calls.append(args)
        url = args[-1]
        answer = next((a for id, a in self.answers.items() if id in url), None)
        if answer is None:
            return subprocess.CompletedProcess(args, 1, "", "ERROR: [youtube] x: This video is unavailable\n")
        if isinstance(answer, str):
            return subprocess.CompletedProcess(args, 1, "", answer)
        return subprocess.CompletedProcess(args, 0, json.dumps(answer), "")

    # Downloads. Each video id gets a list of outcomes, one per try: None = works, a string = yt-dlp's error.
    downloads: dict[str, list[str | None]]
    held: set[str]  # downloads that hang mid-way until stopped (cancel, or the server stops)
    downloaded: list[str]  # video ids, one per download try
    updates: int
    update_error: str | None  # set it and `yt-dlp` updates fail with this text

    def stream(self, args, on_line, cancelled) -> subprocess.CompletedProcess:
        id = args[-1].split("v=")[-1]
        self.downloaded.append(id)
        self.download_args.append(args)
        folder = Path(args[args.index("-P") + 1])
        on_line("[progress] 25/100")
        if id in self.held:
            on_line("[progress] 50/100")
            cancelled.wait(10)
            return subprocess.CompletedProcess(args, -9, "", "")
        outcomes = self.downloads.get(id) or [None]
        outcome = outcomes.pop(0) if len(outcomes) > 1 else outcomes[0]
        if outcome is not None:
            return subprocess.CompletedProcess(args, 1, "", outcome)
        on_line("[progress] 100/100")
        (folder / "audio.webm").write_bytes(b"opus audio")
        return subprocess.CompletedProcess(args, 0, "", "")

    def update(self) -> subprocess.CompletedProcess:
        self.updates += 1
        if self.update_error:
            return subprocess.CompletedProcess([], 1, "", self.update_error)
        return subprocess.CompletedProcess([], 0, "", "")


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


class FakeMac:
    """Stands in for the Mac's Trash, its keep-awake switch, the internet, Finder and Terminal."""

    def __init__(self, trash_dir) -> None:
        self.trash_dir = trash_dir
        self.awake = False
        self.awake_log: list[bool] = []
        self.internet = True
        self.terminal: list[str] = []  # commands run in a new Terminal window
        self.shown: list = []  # paths shown in Finder
        self.free = 100_000_000_000  # bytes free on the disk

    def run_in_terminal(self, command: str) -> None:
        self.terminal.append(command)

    def show_in_finder(self, path) -> None:
        self.shown.append(path)

    def trash(self, path) -> None:
        self.trash_dir.mkdir(exist_ok=True)
        shutil.move(path, self.trash_dir / path.name)

    @contextmanager
    def keep_awake(self):
        self.awake = True
        self.awake_log.append(True)
        try:
            yield
        finally:
            self.awake = False
            self.awake_log.append(False)

    def online(self) -> bool:
        return self.internet

    def free_bytes(self, path) -> int:
        return self.free


RAW = {"segments": [{"start": 0.0, "end": 2.0, "text": "Welcome back.", "words": [
    {"word": "Welcome", "text": "Welcome", "start": 0.0, "end": 0.4},
    {"word": "back.", "text": "back.", "start": 0.5, "end": 0.9},
]}, {"start": 2.0, "end": 35.0, "text": "Today we talk.", "words": [
    {"word": "Today", "text": "Today", "start": 2.5, "end": 2.8},
    {"word": "we", "text": "we", "start": 2.9, "end": 3.0},
    {"word": "talk.", "text": "talk.", "start": 3.1, "end": 3.5},
]}]}


class FakeEngine:
    """Stands in for one speech-to-text engine (a model run in mlx). Gives back `raw`, or fails with `error`.
    On the way it reports its first segment as soon as it has heard it."""

    def __init__(self, name: str, model: str) -> None:
        self.name, self.model = name, model
        self.raw = {"engine": name, "model": model} | RAW
        self.error: str | None = None
        self.downloading = False  # first use: report the model download (and hang there until stopped)
        self.held = False  # hang mid-way until stopped
        self.heard: list = []  # the audio files it was given

    def transcribe(self, audio, progress, stop) -> dict:
        self.heard.append(audio)
        if self.downloading:
            progress(40, downloading=True)
            stop.wait(10)
        if self.error:
            raise EngineFailed(self.error)
        progress(50, segments=self.raw["segments"][:1])  # the first stretch, as soon as it is heard
        if self.held:
            stop.wait(10)
        if stop.is_set():
            raise EngineStopped()
        return self.raw


class FakeSpeech:
    def __init__(self) -> None:
        self.main = FakeEngine("cohere", "CohereLabs/cohere-transcribe-2.0-nano")
        self.fallback = FakeEngine("whisper", "mlx-community/whisper-large-v3-turbo")


@pytest.fixture
def speech() -> FakeSpeech:
    return FakeSpeech()


class FakeLabeller:
    """Stands in for the speaker-label helper run with one model. Gives back `labels`, or fails with `error`.
    In RAW, "Welcome back." is one Speaker and "Today we talk." another."""

    def __init__(self, model: str) -> None:
        self.model = model
        self.labels = {"model": f"{model}-offline", "speakers": ["S1", "S2"], "turns": [
            {"start": 0.0, "end": 2.2, "speaker": "S1"}, {"start": 2.2, "end": 4.0, "speaker": "S2"}]}
        self.error: str | None = None
        self.held = False  # hang until stopped
        self.heard: list = []  # the audio files it was given

    def label(self, audio, stop) -> dict:
        self.heard.append(audio)
        assert audio.is_file()
        if self.held:
            stop.wait(10)
        if stop.is_set():
            raise EngineStopped()
        if self.error:
            raise EngineFailed(self.error)
        return self.labels


class FakeSpeakers:
    def __init__(self) -> None:
        self.main = FakeLabeller("nemotron")
        self.fallback = FakeLabeller("community-1")


@pytest.fixture
def speakers() -> FakeSpeakers:
    return FakeSpeakers()


class FakeClaude:
    """Stands in for the user's own `claude` (see fake_claude.py): a real program the app runs, replaying a
    recorded answer. `set(answer=…, error=…, hold=True)` before asking (`answers=[…]`: one per run, the last one
    again after that; a dict in it is that run's scenario); `runs()` is what each run saw."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir()
        self.path = folder / "claude"
        here = Path(__file__).parent
        self.path.write_text(f"#!{sys.executable}\n" + (here / "fake_claude.py").read_text())
        self.path.chmod(0o755)
        self.set()

    def set(self, **scenario) -> None:
        scenario["replay"] = str(Path(__file__).parent / "claude_stream.jsonl")
        self.path.with_name("claude.json").write_text(json.dumps(scenario))

    def log(self) -> list[dict]:
        log = self.path.with_name("claude.log")
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def runs(self) -> list[dict]:
        """One entry per time the app started it: its args, env, cwd and the system-prompt file's text."""
        return [entry for entry in self.log() if "started" in entry]

    def forget(self) -> None:
        """Forget every run so far (the Episode's own AI jobs, like guessing Speaker names)."""
        self.path.with_name("claude.log").unlink(missing_ok=True)

    def got(self) -> list[dict]:
        """Every message the app sent it on stdin."""
        return [entry["got"] for entry in self.log() if "got" in entry]


class FakeCodex:
    """Stands in for the user's own `codex` (see fake_codex.py): a real program the app runs as `codex app-server`.
    `set(answer=…, signed_out=True, hold=True, …)` before asking; `runs()` is each app-server started, `got()` every
    JSON-RPC message the app sent."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir()
        self.path = folder / "codex"
        self.path.write_text(f"#!{sys.executable}\n" + (Path(__file__).parent / "fake_codex.py").read_text())
        self.path.chmod(0o755)
        self.set()

    def set(self, **scenario) -> None:
        self.path.with_name("codex.json").write_text(json.dumps(scenario))

    def log(self) -> list[dict]:
        log = self.path.with_name("codex.log")
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def runs(self) -> list[dict]:
        return [entry for entry in self.log() if "started" in entry]

    def got(self, method: str | None = None) -> list[dict]:
        return [entry["got"] for entry in self.log() if "got" in entry and method in (None, entry["got"].get("method"))]

    def running(self) -> list[int]:
        """The app-servers still running (their process ids)."""
        alive = []
        for run in self.runs():
            try:
                os.kill(run["pid"], 0)
                alive.append(run["pid"])
            except OSError:
                pass
        return alive

    def forget(self) -> None:
        self.path.with_name("codex.log").unlink(missing_ok=True)


@pytest.fixture
def codex(tmp_path) -> FakeCodex:
    return FakeCodex(tmp_path / "codex-bin")


class FakeSponsorBlock:
    """Stands in for SponsorBlock: `segments[video id]` is what it has for that video (none by default)."""

    def __init__(self) -> None:
        self.segments: dict[str, list[dict]] = {}
        self.asked: list[str] = []

    def __call__(self, video_id: str) -> list[dict]:
        self.asked.append(video_id)
        return self.segments.get(video_id, [])


@pytest.fixture
def sponsorblock() -> FakeSponsorBlock:
    return FakeSponsorBlock()


class FakeModels:
    """Stands in for downloading a speech-to-text model (the network edge). Holds at 40 % until `finish()`;
    then works, or fails with `error`."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.go = threading.Event()
        self.error: str | None = None

    def __call__(self, quality, progress) -> None:
        self.asked.append(quality)
        progress(40)
        self.go.wait(10)
        if self.error:
            raise RuntimeError(self.error)
        progress(100)

    def finish(self) -> None:
        self.go.set()


@pytest.fixture
def models():
    fake = FakeModels()
    yield fake
    fake.finish()


@pytest.fixture
def claude(tmp_path) -> FakeClaude:
    return FakeClaude(tmp_path / "claude-bin")


@pytest.fixture
def mac(tmp_path) -> FakeMac:
    return FakeMac(tmp_path / "Trash")


@pytest.fixture
def steps() -> list | None:
    """The line's steps. [] (the default here): no line runs, Episodes just wait In line. None: the real steps."""
    return []


@pytest.fixture
def settings_dir(tmp_path, episode_folder):
    folder = tmp_path / "Application Support"
    folder.mkdir()
    # The models are already downloaded (a test of a first open takes this out).
    (folder / "settings.json").write_text(json.dumps({"episode_folder": str(episode_folder), "models_ready": True}))
    return folder


@pytest.fixture
def start_server(settings_dir, ytdlp, missing_thumbnails, mac, steps, speech, speakers, claude, codex, sponsorblock,
                 models):
    """Starts a real Pod_Convo server on 127.0.0.1 (temp settings, fake YouTube, Mac, speech engines and speaker-label
    helper, `claude`, SponsorBlock and model downloads). `start.stop()` stops it."""
    running = []

    def download(url: str) -> bytes:
        if url in missing_thumbnails:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return b"\xff\xd8 jpeg from " + url.encode()

    def start(steps=steps):
        youtube = YouTube(run=ytdlp, download=download, stream=ytdlp.stream, update=ytdlp.update)
        port = _free_port()
        app = create_app(token=TOKEN, port=port, settings_dir=settings_dir, youtube=youtube, mac=mac, steps=steps,
                         speech=lambda: (speech.main, speech.fallback),
                         speakers_slot=lambda: (speakers.main, speakers.fallback),
                         claude=str(claude.path), codex=str(codex.path), sponsorblock=sponsorblock, download_model=models)
        srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        thread = threading.Thread(target=srv.run, daemon=True)
        thread.start()
        while not srv.started:
            time.sleep(0.01)
        running.append((srv, thread))
        return app, f"http://127.0.0.1:{port}"

    def stop():
        srv, thread = running.pop()
        srv.should_exit = True
        thread.join(timeout=5)

    start.stop = stop
    yield start
    while running:
        stop()


@pytest.fixture
def server(start_server):
    """A real Pod_Convo server on 127.0.0.1, with a temp settings folder and a fake YouTube."""
    return start_server()


@pytest.fixture
def opened(server):
    """A client that went through the opening URL, so it holds the token cookie."""
    app, base = server
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?code={app.state.codes.new()}")
        yield app, client
