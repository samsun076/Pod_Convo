"""The steps of the line. A later ticket adds Write the Summary (after GuessNames)."""

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from pod_convo import claude, names
from pod_convo.line import Cancelled, Job, Offline, Step, StepFailed
from pod_convo.speakers import HelperDownloadFailed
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
        self._online = self.online = online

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

    def __init__(self, engines: Callable[[], tuple[Engine, Engine]], get_audio: GetAudio) -> None:
        self._engines = engines
        self._get_audio = get_audio

    def run(self, job: Job) -> None:
        main, fallback = self._engines()
        audio = _audio(job, self._get_audio)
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


COULDNT_LABEL = "Pod_Convo couldn't find who is speaking."
COULDNT_GET_HELPER = "Pod_Convo couldn't download its speaker-label helper."
CHECK_INTERNET = "Check your internet connection, then Retry."


class Labeller(Protocol):
    model: str

    def label(self, audio: Path, stop) -> dict:
        """`{model, speakers, turns: [{start, end, speaker}]}`. Raises EngineFailed, EngineStopped or
        HelperDownloadFailed."""
        ...


class FindSpeakers(Step):
    """6.3 Speaker labels, then the Transcript rebuilt from the words with its Speakers and clean-up (6.4).

    Nemotron 3 first (the helper itself falls back to community-1 when Nemotron 3 fails); if the whole helper run
    breaks, community-1 silently. The helper's own output goes in raw/. Once the Transcript is done, the audio is
    deleted: Cancel is no longer offered and Chat can use the Transcript.
    """

    id = "speakers"

    def __init__(self, labellers: Callable[[], tuple[Labeller, Labeller]], get_audio: GetAudio) -> None:
        self._labellers = labellers
        self._get_audio = get_audio

    def run(self, job: Job) -> None:
        main, fallback = self._labellers()
        audio = _audio(job, self._get_audio)
        started = time.monotonic()
        try:
            labels = self._label(main, audio, job)
        except EngineFailed as first:
            try:
                labels = self._label(fallback, audio, job)
            except EngineFailed as second:
                details = f"{main.model}:\n{first.details}\n\n{fallback.model} (backup):\n{second.details}"
                raise StepFailed(COULDNT_LABEL, TRY_AGAIN, details) from None
        raw = json.loads((job.folder / "raw" / "speech-to-text.json").read_text())
        transcript = build(raw, labels)
        _write(job.folder / "raw" / "speaker-labels.json", json.dumps(labels, ensure_ascii=False))
        _write(job.folder / "transcript.json", json.dumps(transcript, indent=1, ensure_ascii=False))
        _write(job.folder / "transcript.md", markdown(transcript, job.episode["id"], job.episode["title"]))
        job.episode.setdefault("models", {})["speaker_labels"] = labels["model"]
        job.episode.setdefault("timings", {})["speakers"] = round(time.monotonic() - started, 1)
        job.episode["transcript_done"] = True

    def after_done(self, job: Job) -> None:
        """The Transcript is saved as done: the audio goes. Downloaded again (<1 min) if a re-run ever needs it."""
        name = job.episode.pop("audio", None)
        if name:
            (job.folder / name).unlink(missing_ok=True)

    def _label(self, labeller: Labeller, audio: Path, job: Job) -> dict:
        try:
            return labeller.label(audio, job.cancelled)
        except EngineStopped:
            raise Cancelled() from None
        except HelperDownloadFailed as failed:
            if not self._get_audio.online():
                raise Offline() from None
            raise StepFailed(COULDNT_GET_HELPER, CHECK_INTERNET, str(failed)) from None


def _audio(job: Job, get_audio: GetAudio) -> Path:
    """The Episode's audio file. If it's gone (deleted after a Transcript was done, or by hand), it is downloaded
    again first (spec §6.1)."""
    name = job.episode.get("audio")
    if not name or not (job.folder / name).is_file():
        get_audio.run(job)
    return job.folder / job.episode["audio"]


def _write(path: Path, text: str) -> None:
    """Write a whole file via a temp file, so nobody ever reads half of it."""
    path.parent.mkdir(exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(text)
    temp.replace(path)


NAMES_SECONDS = 3 * 60  # longest the names job may take; after that, names stay "Speaker N"


class GuessNames(Step):
    """6.5 Speaker names, behind the scenes between Find who is speaking and the Summary: one AI job (the user's
    `claude`, same clean room as a Chat) guesses each Speaker's name and role. It never fails the Episode: with no AI,
    or a reply it can't read, names stay "Speaker 1", "Speaker 2"… and the user can still name them with Edit.
    `changed(id)` runs when it named someone."""

    id = "names"

    def __init__(self, cli: Callable[[], str | None], room: Path, changed: Callable[[str], None]) -> None:
        self._cli, self._room, self._changed = cli, room, changed

    def run(self, job: Job) -> None:
        transcript = json.loads((job.folder / "transcript.json").read_text())
        cli = self._cli()
        if not cli or _named_by_user(transcript):
            return
        try:
            reply = claude.ask_once(cli, self._room, names.INSTRUCTIONS, names.question(job.episode, transcript),
                                    job.cancelled, NAMES_SECONDS)
        except claude.HelperFailed:
            return
        job.stop_if_cancelled()
        guess = {} if reply.error or reply.stopped else names.guessed(reply.text, transcript)
        if not any(found["name"] for found in guess.values()):
            return

        def apply(now: dict) -> dict | None:
            if _named_by_user(now):  # the user named them while the AI was guessing: theirs win
                return None
            return names.renamed(now, {id: g["name"] for id, g in guess.items()},
                                 {id: g["role"] for id, g in guess.items()})

        if names.change(job.folder, job.episode, apply):
            job.episode.setdefault("models", {})["speaker_names"] = "claude"
            self._changed(job.episode["id"])


def _named_by_user(transcript: dict) -> bool:
    return any(speaker.get("confirmed") for speaker in transcript["speakers"])
