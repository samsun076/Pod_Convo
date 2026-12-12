"""The steps of the line: Get the audio, Make the Transcript, Find who is speaking, then the AI steps (guess Speaker
names, Write the Summary)."""

import json
import os
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pod_convo import claude, names, summary
from pod_convo.library import writing
from pod_convo.line import Cancelled, Job, Offline, Step, StepFailed, WaitForAI, WaitForModels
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

    def __init__(self, engines: Callable[[], tuple[Engine, Engine]], get_audio: GetAudio,
                 models_ready: Callable[[], bool] = lambda: True) -> None:
        self._engines = engines
        self._get_audio = get_audio
        self._models_ready = models_ready

    def run(self, job: Job) -> None:
        if not self._models_ready():
            raise WaitForModels()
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

    def __init__(self, labellers: Callable[[], tuple[Labeller, Labeller]], get_audio: GetAudio,
                 models_ready: Callable[[], bool] = lambda: True) -> None:
        self._labellers = labellers
        self._get_audio = get_audio
        self._models_ready = models_ready

    def run(self, job: Job) -> None:
        if not self._models_ready():
            raise WaitForModels()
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
    with writing():
        path.parent.mkdir(exist_ok=True)
        temp = path.with_name(f".{path.name}.tmp")
        temp.write_text(text)
        temp.replace(path)


AI_CHECK_SECONDS = 60  # while an Episode waits for sign-in, ask the AI at most this often
LIMIT_WAIT_SECONDS = 30 * 60  # a usage limit that didn't say when it lifts: try again after this long


class AI:
    """The Default AI for the AI steps (Speaker names, the Summary): the user's own `claude` or `codex` login,
    one-shot, in the same clean room as a Chat. No AI, signed out or a usage limit raise WaitForAI: the Episode waits
    and carries on by itself. `ais`: AI id → claude.Claude or codex.Codex; `default()`: the Default AI's id (None:
    none set up); `model(ai id)`: its Model picked in Settings."""

    def __init__(self, ais: dict, default: Callable[[], str | None],
                 model: Callable[[str], str | None] = lambda ai: None) -> None:
        self._ais, self._default, self._model = ais, default, model
        self._checked: tuple[float, str, bool] | None = None  # (when, which AI, signed in?)

    def id(self) -> str | None:
        """The Default AI's id, if it is installed."""
        ai = self._ais.get(self._default() or "")
        return ai.id if ai and ai.installed() else None

    def name(self) -> str:
        """The Default AI's name ("Claude", "Codex"), for messages."""
        ai = self._ais.get(self._default() or "")
        return ai.name if ai else "The AI"

    def ask(self, instructions: str, text: str, job: Job, seconds: float) -> claude.Reply:
        """One question. Raises WaitForAI, Cancelled or claude.HelperFailed."""
        id = self.id()
        if not id:
            raise WaitForAI("no_ai", "No AI is set up")
        reply = self._ais[id].ask_once(job.folder, instructions, text, job.cancelled, seconds, model=self._model(id))
        job.stop_if_cancelled()
        if reply.problem == "signed_out":
            self._checked = None
            raise WaitForAI("signed_out", reply.error or "", ai=id)
        if reply.problem == "usage_limit":
            raise WaitForAI("usage_limit", reply.error or "", reply.resets_at, ai=id)
        reply.ai = id
        return reply

    def ready_again(self, wait: dict) -> bool:
        if wait.get("reason") == "usage_limit":
            return time.time() >= (wait.get("resets_at") or (wait.get("since") or 0) + LIMIT_WAIT_SECONDS)
        id = self.id()
        if not id:
            return False
        if wait.get("reason") != "signed_out":
            return True
        if self._checked and self._checked[1] == id and time.monotonic() - self._checked[0] < AI_CHECK_SECONDS:
            return self._checked[2]
        signed_in = bool(self._ais[id].signed_in())
        self._checked = (time.monotonic(), id, signed_in)
        return signed_in

    def signed_in(self, id: str) -> None:
        """That AI was just seen signed in (the web app checked): waiting Episodes needn't ask again."""
        self._checked = (time.monotonic(), id, True)


NAMES_SECONDS = 3 * 60  # longest the names job may take; after that, names stay "Speaker N"


class GuessNames(Step):
    """6.5 Speaker names, behind the scenes between Find who is speaking and the Summary: one AI job guesses each
    Speaker's name and role. With no AI (or signed out, or at a usage limit) it waits, and the Summary behind it,
    then carries on by itself; meanwhile names stay "Speaker 1", "Speaker 2"… and the user can still name them with
    Edit. It never fails the Episode: with a reply it can't read, names just stay. `changed(id)` runs when it named
    someone."""

    id = "names"

    def __init__(self, ai: AI, changed: Callable[[str], None]) -> None:
        self._ai, self._changed = ai, changed

    def ready_again(self, wait: dict) -> bool:
        return self._ai.ready_again(wait)

    def run(self, job: Job) -> None:
        transcript = json.loads((job.folder / "transcript.json").read_text())
        if _named_by_user(transcript):
            return
        try:
            reply = self._ai.ask(names.INSTRUCTIONS, names.question(job.episode, transcript), job, NAMES_SECONDS)
        except claude.HelperFailed:
            return
        guess = {} if reply.error or reply.stopped else names.guessed(reply.text, transcript)
        if not any(found["name"] for found in guess.values()):
            return

        def apply(now: dict) -> dict | None:
            if _named_by_user(now):  # the user named them while the AI was guessing: theirs win
                return None
            return names.renamed(now, {id: g["name"] for id, g in guess.items()},
                                 {id: g["role"] for id, g in guess.items()})

        with writing():
            changed = names.change(job.folder, job.episode, apply)
        if changed:
            job.episode.setdefault("models", {})["speaker_names"] = reply.ai
            self._changed(job.episode["id"])


def _named_by_user(transcript: dict) -> bool:
    return any(speaker.get("confirmed") for speaker in transcript["speakers"])


SUMMARY_SECONDS = 10 * 60  # longest one try at the Summary may take
DIDNT_COME_OUT = "The Summary didn't come out right."
PRESS_RETRY = "Press Retry to write it again."
TOO_BIG = "This Transcript is too big for {ai}."
FAIL_SWITCH = "POD_CONVO_FAIL_SUMMARY"
PICK_ROOMIER = "Pick a model with more room in Settings › AI, or another AI, then Retry."


class WriteSummary(Step):
    """6.6 Write the Summary: one AI job, after the names. The reply is checked (see summary.checked); bad output is
    tried once more without a word, then the Episode shows "The Summary didn't come out right." with Retry. With no
    AI it waits, like the names. The same job finds the Ad breaks, with SponsorBlock's segments as hints. Saved as
    summary.json + summary.md; a Rewrite runs it again, and the Summary it replaces goes into old-summaries/ (3
    versions in all)."""

    id = "summary"

    def __init__(self, ai: AI, settings_dir: Path, sponsorblock: Callable[[str], list[dict]],
                 seconds: float = SUMMARY_SECONDS) -> None:
        self._ai, self._settings_dir, self._sponsorblock = ai, settings_dir, sponsorblock
        self._seconds = seconds

    def ready_again(self, wait: dict) -> bool:
        return self._ai.ready_again(wait)

    def run(self, job: Job) -> None:
        if os.environ.get(FAIL_SWITCH) == "1":  # debug only: as if the AI's reply was bad twice (no AI is asked)
            raise StepFailed(DIDNT_COME_OUT, PRESS_RETRY, f"Forced to fail by {FAIL_SWITCH}=1 (debug switch).")
        transcript = json.loads((job.folder / "transcript.json").read_text())
        raw = json.loads((job.folder / "raw" / "speech-to-text.json").read_text())
        instructions = summary.instructions(self._settings_dir)
        hints = self._sponsorblock(job.episode["id"])  # fetched just before each job (and so each Rewrite)
        asked = summary.question(job.episode, transcript, hints)
        started = time.monotonic()
        problems = []
        ai = self._ai.name()
        message = DIDNT_COME_OUT  # what the last try's trouble says to the user
        for _ in range(2):  # one silent retry
            try:
                reply = self._ai.ask(instructions, asked, job, self._seconds)
            except claude.HelperFailed as failed:
                problems.append(f"The AI stopped: {failed}")
                message = f"{ai} stopped before the Summary was done."
                continue
            if reply.problem == "too_big":
                raise StepFailed(TOO_BIG.format(ai=ai), PICK_ROOMIER, reply.error or "")
            if reply.error or reply.stopped:
                problems.append(reply.error or f"No answer after {self._seconds:g} s.")
                message = f"{ai} couldn't write the Summary." if reply.error else \
                    f"{ai} took too long to write the Summary."
                continue
            try:
                made = summary.checked(reply.text, transcript, raw, job.episode.get("description") or "",
                                       summary.not_ads(transcript))
            except summary.BadOutput as bad:
                problems.append(f"{bad}\n\n{reply.text}")
                message = DIDNT_COME_OUT
                continue
            made = {"written": datetime.now(UTC).isoformat(timespec="microseconds"), "ai": reply.ai} | made
            with writing():  # names may have changed meanwhile, but not while it is written
                now = json.loads((job.folder / "transcript.json").read_text())
                summary.replace(job.folder, made, now, job.episode)  # a Rewrite: the old one is kept as an older one
            job.episode.setdefault("models", {})["summary"] = reply.ai
            job.episode.setdefault("timings", {})["summary"] = round(time.monotonic() - started, 1)
            return
        raise StepFailed(message, PRESS_RETRY, "\n\n---\n\n".join(problems))
