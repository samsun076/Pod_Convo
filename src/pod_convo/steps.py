"""The steps of the line. Later tickets add Find who is speaking and Write the Summary."""

import json
import time
from collections.abc import Callable
from pathlib import Path

from pod_convo.line import Cancelled, Job, Offline, Step, StepFailed
from pod_convo.speech import Engine, EngineFailed, EngineStopped
from pod_convo.transcript import build, markdown
from pod_convo.updates import Updates
from pod_convo.youtube import BOT_CHECK, NO_ANSWER, DownloadFailed, DownloadStopped, YouTube

BLOCKED = "YouTube blocked the download."
WAIT_THEN_RETRY = "Wait a bit, then Retry."


class GetAudio(Step):
    """6.1 Get the audio: yt-dlp, best Opus audio, no re-encode. On failure: update yt-dlp, try once more."""

    id = "audio"

    def __init__(self, youtube: YouTube, updates: Updates, online: Callable[[], bool]) -> None:
        self._youtube = youtube
        self._updates = updates
        self._online = online

    def run(self, job: Job) -> None:
        if not self._online():
            raise Offline()
        try:
            self._get(job)
        except DownloadFailed:
            if not self._online():
                raise Offline() from None
            self._updates.now()
            try:
                self._get(job)
            except DownloadFailed as failed:
                if not self._online():
                    raise Offline() from None
                message = BLOCKED if failed.reason in (NO_ANSWER, BOT_CHECK) else failed.reason
                raise StepFailed(message, WAIT_THEN_RETRY, failed.details) from None

    def _get(self, job: Job) -> None:
        try:
            job.episode["audio"] = self._youtube.audio(job.episode["id"], job.folder, job.progress, job.cancelled)
        except DownloadStopped:
            raise Cancelled() from None


COULDNT_TRANSCRIBE = "Pod_Convo couldn't make the Transcript."
TRY_AGAIN = "Retry. If it fails again, quit and reopen Pod_Convo, then Retry."
DOWNLOADING = "Downloading the speech model"
SO_FAR = ".transcript-so-far.json"  # the Transcript while it is being made; gone once transcript.json is written


class MakeTranscript(Step):
    """6.2 Speech-to-text, then the Transcript built from its words (one Speaker for now).

    If the main engine fails, the hidden fallback runs silently. The engine's own output goes in raw/.
    """

    id = "transcript"

    def __init__(self, engines: Callable[[], tuple[Engine, Engine]]) -> None:
        self._engines = engines

    def run(self, job: Job) -> None:
        main, fallback = self._engines()
        audio = job.folder / job.episode["audio"]
        so_far = job.folder / SO_FAR
        started = time.monotonic()
        try:
            raw = self._transcribe(main, audio, job)
        except EngineFailed as first:
            try:
                raw = self._transcribe(fallback, audio, job)
            except EngineFailed as second:
                details = f"{main.model}:\n{first.details}\n\n{fallback.model} (backup):\n{second.details}"
                raise StepFailed(COULDNT_TRANSCRIBE, TRY_AGAIN, details) from None
        transcript = build(raw)
        _write(job.folder / "raw" / "speech-to-text.json", json.dumps(raw, ensure_ascii=False))
        _write(job.folder / "transcript.json", json.dumps(transcript, indent=1, ensure_ascii=False))
        _write(job.folder / "transcript.md", markdown(transcript, job.episode["id"], job.episode["title"]))
        so_far.unlink(missing_ok=True)
        job.episode.setdefault("models", {})["speech_to_text"] = raw.get("model")
        job.episode.setdefault("timings", {})["transcript"] = round(time.monotonic() - started, 1)

    def _transcribe(self, engine: Engine, audio: Path, job: Job) -> dict:
        heard: list[dict] = []  # each engine starts over, so the fallback starts a fresh one
        (job.folder / SO_FAR).unlink(missing_ok=True)

        def progress(percent: float, downloading: bool = False, segments: list | None = None) -> None:
            if segments:
                heard.extend(segments)
                _write(job.folder / SO_FAR, json.dumps(build({"segments": heard}), ensure_ascii=False))
            job.progress(percent, DOWNLOADING if downloading else None)

        try:
            return engine.transcribe(audio, progress, job.cancelled)
        except EngineStopped:
            raise Cancelled() from None


def _write(path: Path, text: str) -> None:
    """Write a whole file via a temp file, so nobody ever reads half of it."""
    path.parent.mkdir(exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(text)
    temp.replace(path)
