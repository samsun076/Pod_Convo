"""The speech-to-text slot (spec §3, §6.2): audio in, words with times out.

The Mac plug-in runs each engine in its own Python process (`pod_convo.speech_worker`), so a crash
can't take the server down, Cancel can stop it at once, and its memory is given back when it ends.
Other operating systems later = other `Engine`s here; the rest of the app doesn't change.
"""

import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pod_convo import settings

FAIL_SWITCH = "POD_CONVO_FAIL_SPEECH"  # debug only: "1" makes the main engine fail, so the fallback runs


@dataclass(frozen=True)
class Model:
    engine: str  # which code runs it: "cohere" (mlx-audio) or "whisper" (mlx-whisper)
    repo: str  # Hugging Face repo
    revision: str  # pinned commit, so a new upload can't change our output


# Transcript quality (Settings › Transcript): Fast (default) or Best. Cohere 2 is brand-new, so it stays behind the slot.
MODELS = {
    "fast": Model("cohere", "CohereLabs/cohere-transcribe-2.0-nano", "5c711e69110b7a9759876fe2e1ad4d831ab7bdc8"),
    "best": Model("cohere", "CohereLabs/cohere-transcribe-2.0", "48365bd792a8542f8a833ee468c261106a9dc80d"),
}
# Hidden fallback, used silently if the main engine fails; downloaded only then.
FALLBACK = Model("whisper", "mlx-community/whisper-large-v3-turbo", "a4aaeec0636e6fef84abdcbe3544cb2bf7e9f6fb")


class EngineFailed(Exception):
    """The engine broke. `details` is its own error text."""

    def __init__(self, details: str) -> None:
        super().__init__(details)
        self.details = details


class EngineStopped(Exception):
    """The engine was stopped on purpose (Cancel, or the server is stopping)."""


def kill_on_stop(process: subprocess.Popen, stop: threading.Event) -> None:
    """Kill the child process as soon as `stop` is set (in the background, until the process ends)."""
    def watch() -> None:
        while process.poll() is None:
            if stop.wait(0.2):
                process.kill()
                return

    threading.Thread(target=watch, daemon=True).start()


def failed(errors: str, returncode: int) -> EngineFailed:
    """What a child process that broke said: the end of its error text, or its exit code."""
    return EngineFailed(errors.strip()[-4000:] or f"exit code {returncode}")


# progress(percent 0–100, downloading=True while the model itself is still downloading,
#          segments=[…] the segments heard since the last call, so the Transcript can fill in as it goes)
Progress = Callable[..., None]


class Engine(Protocol):
    model: str  # what made the Transcript, saved in episode.json

    def transcribe(self, audio: Path, progress: Progress, stop: threading.Event) -> dict:
        """The engine's own output: `{engine, model, …, segments: [{start, end, text, words: [{word, start, end}]}]}`.
        Times are seconds from the start of the audio. Raises EngineFailed or EngineStopped."""
        ...


def engines(settings_dir: Path) -> tuple[Engine, Engine]:
    """(main engine, fallback engine) for the current settings. Models live in the app's own folder."""
    quality = settings.read(settings_dir).get("transcript_quality", "fast")
    models_dir = settings_dir / "models"
    main: Engine = WorkerEngine(MODELS.get(quality, MODELS["fast"]), models_dir)
    if os.environ.get(FAIL_SWITCH) == "1":
        main = Broken(main.model)
    return main, WorkerEngine(FALLBACK, models_dir)


def _env(models_dir: Path) -> dict[str, str]:
    """Hugging Face keeps everything (models, its caches) in the app's own folder, never the user's."""
    return os.environ | {"HF_HOME": str(models_dir), "HF_HUB_DISABLE_TELEMETRY": "1",
                         "HF_HUB_DISABLE_XET": "1", "TOKENIZERS_PARALLELISM": "false"}


def download(settings_dir: Path, quality: str, progress: Callable[[float], None]) -> None:
    """Download a quality's model now (resuming; quick if it is already here), reporting % of bytes.
    Raises EngineFailed."""
    model = MODELS[quality]
    job = {"fetch_only": True, "repo": model.repo, "revision": model.revision}
    process = subprocess.Popen(
        [sys.executable, "-m", "pod_convo.speech_worker", json.dumps(job)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1, env=_env(settings_dir / "models"),
    )
    errors: list[str] = []
    threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True).start()
    for line in process.stdout:
        try:
            said = json.loads(line)
        except ValueError:
            continue
        if "download" in said:
            progress(said["download"])
    if process.wait() != 0:
        raise failed("".join(errors), process.returncode)


class Broken:
    """The main engine, forced to fail by the debug switch."""

    def __init__(self, model: str) -> None:
        self.model = model

    def transcribe(self, audio: Path, progress: Progress, stop: threading.Event) -> dict:
        raise EngineFailed(f"Forced to fail by {FAIL_SWITCH}=1 (debug switch).")


class WorkerEngine:
    """One model, run in a child process. It prints one JSON line per progress change."""

    def __init__(self, model: Model, models_dir: Path) -> None:
        self.model = model.repo
        self._spec = model
        self._models_dir = models_dir

    def transcribe(self, audio: Path, progress: Progress, stop: threading.Event) -> dict:
        out = audio.parent / ".speech-to-text.tmp.json"
        job = {"engine": self._spec.engine, "repo": self._spec.repo, "revision": self._spec.revision,
               "audio": str(audio), "out": str(out)}
        process = subprocess.Popen(
            [sys.executable, "-m", "pod_convo.speech_worker", json.dumps(job)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1, env=_env(self._models_dir),
        )
        errors: list[str] = []
        threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True).start()
        kill_on_stop(process, stop)
        for line in process.stdout:
            try:
                said = json.loads(line)
            except ValueError:
                continue
            if "download" in said:
                progress(said["download"], downloading=True)
            elif "progress" in said:
                if said.get("segments"):
                    progress(said["progress"], segments=said["segments"])
                else:
                    progress(said["progress"])
        process.wait()
        try:
            if stop.is_set():
                raise EngineStopped()
            if process.returncode != 0:
                raise failed("".join(errors), process.returncode)
            return json.loads(out.read_text())
        finally:
            out.unlink(missing_ok=True)
