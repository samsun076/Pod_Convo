"""The speaker-labels slot (spec §3, §6.3): audio in, who spoke when out.

The Mac plug-in is a small prebuilt Swift helper (`helper/`, FluidAudio + Core ML), built and released by CI.
The app downloads one pinned version itself, checks its checksum and keeps it in Application Support. Because
the app (not a browser) downloads it, it isn't quarantined and Gatekeeper never asks; its ad-hoc signature is enough.
Other operating systems later = another engine here; the rest of the app doesn't change.
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from pod_convo.speech import EngineFailed, EngineStopped

NAME = "pod-convo-speakers"
URL_SWITCH = "POD_CONVO_HELPER_URL"  # development and testing only: download the pinned helper from elsewhere


@dataclass(frozen=True)
class Release:
    version: str
    url: str  # a .tar.gz holding the helper, as CI attaches it to a GitHub release
    sha256: str  # of that .tar.gz


def pinned() -> Release:
    """The helper version this Pod_Convo uses (`.github/workflows/speaker-helper.yml` makes it)."""
    version = "0.1.0"
    url = (f"https://github.com/samsun076/Pod_Convo/releases/download/helper-v{version}/"
           f"{NAME}-{version}-macos-arm64.tar.gz")
    return Release(version, os.environ.get(URL_SWITCH, url), "698c699798b9c49a886f86c79f411a6c068911345319bc15451dad03ee29cbe0")


class HelperDownloadFailed(Exception):
    """The helper couldn't be downloaded, or what came wasn't the pinned file."""


def helper(settings_dir: Path, release: Release | None = None) -> Path:
    """The helper, downloaded first if it isn't there yet. Raises HelperDownloadFailed."""
    release = release or pinned()
    with _downloading:
        return _helper(settings_dir, release)


_downloading = threading.Lock()  # the start-up fetch and a first Episode may both ask at once


def _helper(settings_dir: Path, release: Release) -> Path:
    folder = settings_dir / "helper"
    path = folder / release.version / NAME
    if path.is_file():
        return path
    try:
        with urllib.request.urlopen(release.url, timeout=60) as response:
            body = response.read()
    except OSError as error:
        raise HelperDownloadFailed(f"Couldn't download the speaker-label helper: {error}") from error
    if hashlib.sha256(body).hexdigest() != release.sha256:
        raise HelperDownloadFailed("The downloaded speaker-label helper isn't the expected file (checksum mismatch).")
    folder.mkdir(parents=True, exist_ok=True)
    # Unpack beside its final place, then move it in whole, so a half-written helper is never used.
    temp = Path(tempfile.mkdtemp(prefix=".download-", dir=folder))
    try:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tar:
            tar.extractall(temp, filter="data")
        unpacked = temp / NAME
        if not unpacked.is_file():
            raise HelperDownloadFailed(f"The speaker-label helper download has no {NAME} in it.")
        unpacked.chmod(0o755)
        subprocess.run(["/usr/bin/xattr", "-d", "com.apple.quarantine", unpacked], capture_output=True)
        temp.chmod(0o755)
        shutil.rmtree(path.parent, ignore_errors=True)
        temp.rename(path.parent)
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    # Older versions are no longer used.
    for old in folder.iterdir():
        if old.name != release.version and not old.name.startswith("."):
            shutil.rmtree(old, ignore_errors=True)
    return path


class HelperEngine:
    """Runs the helper on an Episode's audio. Nemotron 3 by default; the helper falls back to community-1 by itself."""

    def __init__(self, settings_dir: Path, release: Release | None = None, model: str = "nemotron") -> None:
        self._settings_dir = settings_dir
        self._release = release
        self._model = model

    def label(self, audio: Path, stop: threading.Event | None = None) -> dict:
        """`{model, speakers: ["S1", …], turns: [{start, end, speaker}]}`: one Speaker at a time, times in seconds,
        Speakers in the order they first speak. Raises HelperDownloadFailed, EngineFailed or EngineStopped."""
        helper_path = helper(self._settings_dir, self._release)
        wav = audio.parent / ".speakers.tmp.wav"
        out = audio.parent / ".speakers.tmp.json"
        try:
            _to_wav(audio, wav)
            # The helper's models live in the app's own folder; no Hugging Face token is ever passed on.
            env = {k: v for k, v in os.environ.items() if k not in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")}
            process = subprocess.Popen(
                [helper_path, wav, "--model", self._model, "--models-dir", self._settings_dir / "models" / "fluidaudio",
                 "--out", out],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=env,
            )
            stop = stop or threading.Event()

            def watch() -> None:
                while process.poll() is None:
                    if stop.wait(0.2):
                        process.kill()
                        return

            threading.Thread(target=watch, daemon=True).start()
            _, errors = process.communicate()
            if stop.is_set():
                raise EngineStopped()
            if process.returncode != 0:
                raise EngineFailed(errors.strip()[-4000:] or f"exit code {process.returncode}")
            return parse(out.read_text())
        finally:
            wav.unlink(missing_ok=True)
            out.unlink(missing_ok=True)


def _to_wav(audio: Path, wav: Path) -> None:
    """16 kHz mono WAV, which the helper (through macOS's own audio code) can always read. Opus/WebM it can't."""
    import imageio_ffmpeg

    done = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-loglevel", "error", "-y", "-i", audio,
         "-ac", "1", "-ar", "16000", wav],
        capture_output=True, text=True,
    )
    if done.returncode != 0:
        raise EngineFailed(f"ffmpeg couldn't read the audio: {done.stderr.strip()[-4000:]}")


def parse(text: str) -> dict:
    """The helper's JSON, checked. Raises EngineFailed if it isn't what the helper promises."""
    try:
        said = json.loads(text)
        turns = [{"start": float(t["start"]), "end": float(t["end"]), "speaker": str(t["speaker"])}
                 for t in said["turns"]]
        labels = {"model": str(said["model"]), "speakers": [str(s) for s in said["speakers"]], "turns": turns}
    except (ValueError, TypeError, KeyError) as error:
        raise EngineFailed(f"The speaker-label helper gave output Pod_Convo can't read: {error!r}") from error
    if any(t["speaker"] not in labels["speakers"] for t in turns):
        raise EngineFailed("The speaker-label helper gave a turn for a Speaker it didn't list.")
    return labels
