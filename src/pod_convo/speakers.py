"""The speaker-labels slot (spec §3, §6.3): audio in, who spoke when out.

The Mac plug-in is a small prebuilt Swift helper (`helper/`, FluidAudio + Core ML), built and released by CI.
The app downloads one pinned version itself, checks its checksum and keeps it in Application Support. Because
the app (not a browser) downloads it, it isn't quarantined and Gatekeeper never asks; its ad-hoc signature is enough.
Other operating systems later = another engine here; the rest of the app doesn't change.
"""

import hashlib
import http.client
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import threading
import urllib.request
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pod_convo.speech import EngineFailed, EngineStopped, failed, kill_on_stop
from pod_convo.speech_worker import to_16k_mono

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
    except (OSError, http.client.HTTPException) as error:  # incl. a connection dropped mid-download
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


MODELS_BYTES = 202_000_000  # about what Nemotron 3 is on disk; community-1 is ~21 MB more if it is used
NO_SPEECH = "noSpeechDetected"  # what community-1 says about silence (its models are here by then)


def fetch_models(settings_dir: Path, progress: Callable[[float], None], release: Release | None = None) -> None:
    """Download the helper's model now (Setup): the helper run once on a few seconds of silence, which makes it
    download what it needs (Nemotron 3, or community-1 if Nemotron 3 is gated). Progress is the models folder's size.
    Raises HelperDownloadFailed or EngineFailed."""
    helper_path = helper(settings_dir, release)
    models_dir = settings_dir / "models" / "fluidaudio"
    work = Path(tempfile.mkdtemp(prefix=".warm-up-", dir=settings_dir))
    quiet, out = work / "quiet.wav", work / "out.json"
    with wave.open(str(quiet), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(16_000)
        file.writeframes(b"\0\0" * 16_000 * 3)
    done = threading.Event()

    def watch() -> None:
        while not done.wait(0.5):
            have = sum(p.stat().st_size for p in models_dir.rglob("*") if p.is_file()) if models_dir.exists() else 0
            progress(min(99, 100 * have / MODELS_BYTES))

    threading.Thread(target=watch, daemon=True).start()
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")}
        run = subprocess.run([helper_path, quiet, "--model", "nemotron", "--models-dir", models_dir, "--out", out],
                             capture_output=True, text=True, env=env)
        if run.returncode != 0 and NO_SPEECH not in run.stderr:
            raise failed(run.stderr, run.returncode)
    finally:
        done.set()
        shutil.rmtree(work, ignore_errors=True)
    progress(100)


def engines(settings_dir: Path) -> tuple["HelperEngine", "HelperEngine"]:
    """(main, backup): Nemotron 3, then community-1. The helper already falls back to community-1 by itself when
    Nemotron 3 fails; the backup is for when the whole helper run breaks."""
    return HelperEngine(settings_dir, model="nemotron"), HelperEngine(settings_dir, model="community-1")


class HelperEngine:
    """Runs the helper on an Episode's audio. Nemotron 3 by default; the helper falls back to community-1 by itself."""

    def __init__(self, settings_dir: Path, release: Release | None = None, model: str = "nemotron") -> None:
        self._settings_dir = settings_dir
        self._release = release
        self._model = self.model = model

    def label(self, audio: Path, stop: threading.Event | None = None) -> dict:
        """`{model, speakers: ["S1", …], turns: [{start, end, speaker}]}` (plus `fallback_reason` when the helper
        used community-1 because Nemotron 3 failed): one Speaker at a time, times in seconds, Speakers in the order
        they first speak. Raises HelperDownloadFailed, EngineFailed or EngineStopped."""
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
            kill_on_stop(process, stop)
            _, errors = process.communicate()
            if stop.is_set():
                raise EngineStopped()
            if process.returncode != 0:
                raise failed(errors, process.returncode)
            return parse(out.read_text())
        finally:
            wav.unlink(missing_ok=True)
            out.unlink(missing_ok=True)


def _to_wav(audio: Path, wav: Path) -> None:
    """16 kHz mono WAV, which the helper (through macOS's own audio code) can always read. Opus/WebM it can't."""
    try:
        to_16k_mono(audio, wav)
    except RuntimeError as error:
        raise EngineFailed(str(error)) from None


def parse(text: str) -> dict:
    """The helper's JSON, checked. Raises EngineFailed if it isn't what the helper promises."""
    try:
        said = json.loads(text)
        turns = [{"start": float(t["start"]), "end": float(t["end"]), "speaker": str(t["speaker"])}
                 for t in said["turns"]]
        labels = {"model": str(said["model"]), "speakers": [str(s) for s in said["speakers"]], "turns": turns}
        if said.get("fallback_reason"):
            labels["fallback_reason"] = str(said["fallback_reason"])  # why community-1 was used, kept in raw/
    except (ValueError, TypeError, KeyError) as error:
        raise EngineFailed(f"The speaker-label helper gave output Pod_Convo can't read: {error!r}") from error
    if any(t["speaker"] not in labels["speakers"] for t in turns):
        raise EngineFailed("The speaker-label helper gave a turn for a Speaker it didn't list.")
    return labels
