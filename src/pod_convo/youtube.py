"""The YouTube edge: read a pasted link, and ask the app's own yt-dlp for metadata only."""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, urlparse

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
CHANNEL_PREFIXES = ("/@", "/channel/", "/c/", "/user/")
VIDEO_PREFIXES = ("/shorts/", "/live/", "/embed/", "/v/")

NOT_YOUTUBE = "That isn't a YouTube link. Paste a link to one YouTube video."
PLAYLIST = "That's a playlist link. Paste a link to one Episode instead."
CHANNEL = "That's a channel link. Paste a link to one Episode instead."
LIVE = "This video is still live. Try again once it's finished."
UPCOMING = "This video isn't out yet. Try again once it's finished."
NO_ANSWER = "YouTube didn't give us this video. Check the link and your internet, then try again."
BOT_CHECK = "YouTube asked us to prove we're not a bot. Wait a bit, then try again."

# yt-dlp's error lines → what we tell the user. First match wins.
ERRORS = [
    ("private video", "This video is private, so Pod_Convo can't get it."),
    ("members-only", "This video is for channel members only, so Pod_Convo can't get it."),
    ("join this channel", "This video is for channel members only, so Pod_Convo can't get it."),
    ("confirm your age", "This video is age-restricted and needs a YouTube sign-in, so Pod_Convo can't get it."),
    ("age-restricted", "This video is age-restricted and needs a YouTube sign-in, so Pod_Convo can't get it."),
    ("live event will begin", UPCOMING),
    ("premieres in", UPCOMING),
    ("removed", "This video was removed, so Pod_Convo can't get it."),
    ("terminated", "This video was removed, so Pod_Convo can't get it."),
    ("unavailable", "This video is unavailable, so Pod_Convo can't get it."),
    ("not a bot", BOT_CHECK),
]

Runner = Callable[[list[str]], subprocess.CompletedProcess]
Downloader = Callable[[str], bytes]
# Runs yt-dlp, hands each stdout line to the callback, and kills it once the event is set.
Streamer = Callable[[list[str], Callable[[str], None], threading.Event], subprocess.CompletedProcess]
Updater = Callable[[], subprocess.CompletedProcess]

AUDIO_FORMAT = "bestaudio[acodec=opus]/bestaudio"  # no re-encode: the file is kept as YouTube sends it
PROGRESS = re.compile(r"^\[progress\] (\d+)/(\d+)")
YTDLP_PACKAGE = "yt-dlp[curl-cffi,default,deno]"


class Refused(Exception):
    """The link can't become an Episode. `str(error)` is the one line the user sees."""


class DownloadStopped(Exception):
    """The download was stopped on purpose (Cancel, or the server is stopping)."""


class DownloadFailed(Exception):
    """yt-dlp couldn't get the audio. `details` is its own error text."""

    def __init__(self, details: str) -> None:
        super().__init__(details)
        self.details = details
        self.reason = _reason(details)


def video_id(link: str) -> str:
    """The video id in a pasted YouTube link, or `Refused` saying why there isn't one."""
    link = link.strip()
    url = urlparse(link if "://" in link else f"https://{link}")
    host = (url.hostname or "").lower()
    query = parse_qs(url.query)
    if host == "youtu.be":
        candidate = url.path.strip("/").split("/")[0]
    elif host in YOUTUBE_HOSTS:
        if url.path == "/watch":
            candidate = query.get("v", [""])[0]
        elif url.path.startswith(VIDEO_PREFIXES):
            candidate = url.path.split("/")[2]
        elif url.path == "/playlist" or "list" in query:
            raise Refused(PLAYLIST)
        elif url.path.startswith(CHANNEL_PREFIXES) or url.path.strip("/"):
            raise Refused(CHANNEL)
        else:
            raise Refused(NOT_YOUTUBE)
    else:
        raise Refused(NOT_YOUTUBE)
    if len(candidate) != 11 or not all(c.isalnum() or c in "-_" for c in candidate):
        raise Refused(NOT_YOUTUBE)
    return candidate


def _run_ytdlp(args: list[str]) -> subprocess.CompletedProcess:
    # The app's own yt-dlp, from the same uv env as the app (never the user's).
    return subprocess.run([sys.executable, "-m", "yt_dlp", *args], capture_output=True, text=True, timeout=90)


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


def _stream_ytdlp(args: list[str], on_line: Callable[[str], None], stop: threading.Event) -> subprocess.CompletedProcess:
    process = subprocess.Popen(
        [sys.executable, "-m", "yt_dlp", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1
    )
    errors: list[str] = []

    def read_errors() -> None:
        errors.extend(process.stderr)

    def watch() -> None:
        while process.poll() is None:
            if stop.wait(0.2):
                process.kill()
                return

    for target in (read_errors, watch):
        threading.Thread(target=target, daemon=True).start()
    for line in process.stdout:
        on_line(line.rstrip("\n"))
    process.wait()
    return subprocess.CompletedProcess(args, process.returncode, "", "".join(errors))


def _update_ytdlp() -> subprocess.CompletedProcess:
    """Upgrade yt-dlp inside the app's own uv env (never the user's)."""
    uv = os.environ.get("UV") or shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    args = [uv, "pip", "install", "--quiet", "--python", sys.executable, "--upgrade", YTDLP_PACKAGE]
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(args, 1, "", str(error))


class YouTube:
    def __init__(
        self,
        run: Runner = _run_ytdlp,
        download: Downloader = _download,
        stream: Streamer = _stream_ytdlp,
        update: Updater = _update_ytdlp,
    ) -> None:
        self._run = run
        self._download = download
        self._stream = stream
        self.update = update

    def audio(self, id: str, folder: Path, progress: Callable[[float], None], stop: threading.Event) -> str:
        """Download the audio into `folder` as `audio.<ext>`; returns the file name. A stopped download resumes."""
        args = ["-f", AUDIO_FORMAT, "--no-playlist", "--ignore-config", "--no-warnings", "--quiet", "--progress",
                "--newline", "--progress-template",
                "download:[progress] %(progress.downloaded_bytes)s/%(progress.total_bytes,progress.total_bytes_estimate)s",
                "-P", str(folder), "-o", "audio.%(ext)s", f"https://www.youtube.com/watch?v={id}"]

        def on_line(line: str) -> None:
            match = PROGRESS.match(line)
            if match and int(match[2]):
                progress(100 * int(match[1]) / int(match[2]))

        done = self._stream(args, on_line, stop)
        if stop.is_set():
            raise DownloadStopped()
        if done.returncode != 0:
            raise DownloadFailed(done.stderr.strip())
        files = [p.name for p in folder.glob("audio.*") if p.suffix not in (".part", ".ytdl")]
        if not files:
            raise DownloadFailed("yt-dlp finished but left no audio file")
        return files[0]

    def metadata(self, id: str) -> dict:
        """yt-dlp's metadata for one video (no download), or `Refused` with the reason."""
        args = ["-J", "--skip-download", "--no-playlist", "--ignore-config", "--no-warnings",
                f"https://www.youtube.com/watch?v={id}"]
        try:
            done = self._run(args)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Refused(NO_ANSWER) from error
        if done.returncode != 0:
            raise Refused(_reason(done.stderr))
        meta = json.loads(done.stdout)
        if meta.get("live_status") in ("is_live", "post_live"):
            raise Refused(LIVE)
        if meta.get("live_status") == "is_upcoming":
            raise Refused(UPCOMING)
        return meta

    def thumbnail(self, meta: dict) -> bytes | None:
        """The best JPEG thumbnail, or None if YouTube won't give one."""
        jpegs = [t for t in meta.get("thumbnails") or [] if t.get("url", "").split("?")[0].endswith(".jpg")]
        jpegs.sort(key=lambda t: t.get("preference") or 0, reverse=True)
        # hqdefault.jpg exists for every video, even ones with no HD picture; it is always the last try.
        fallback = f"https://i.ytimg.com/vi/{meta['id']}/hqdefault.jpg"
        urls = list(dict.fromkeys([t["url"] for t in jpegs] + [fallback]))
        for url in urls:
            try:
                return self._download(url)
            except OSError:
                continue
        return None


def _reason(stderr: str) -> str:
    text = stderr.lower()
    return next((said for clue, said in ERRORS if clue in text), NO_ANSWER)
