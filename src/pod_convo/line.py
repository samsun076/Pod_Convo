"""The line: heavy Mac work runs one Episode at a time, in paste order.

Each step's status is saved in episode.json, so after a crash or restart every Episode
resumes from its last finished step. Later steps plug in as more `Step`s.
"""

import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pod_convo.events import EventBus
from pod_convo.library import Library, card

RESCAN_SECONDS = 30  # also notice copied-in Episode folders now and then
INTERNET_POLL_SECONDS = 2
CANCEL_WAIT_SECONDS = 30
ROOM_CHECK_SECONDS = 60  # while the Mac is almost full, look again this often


class Cancelled(Exception):
    """The step stopped because it was asked to (Cancel, or the server is stopping)."""


class Offline(Exception):
    """The step needs the internet and there is none. The line waits, then runs the step again."""


class WaitForModels(Exception):
    """The step needs the models and they aren't all downloaded yet. The Episode waits ("Waiting for models…") and the
    line moves on; it goes back in line, in its old place, once the line's `models_ready()` says so."""


WAITING_FOR_MODELS = "Waiting for models…"


class WaitForAI(Exception):
    """An AI step can't run yet: no AI, signed out, or at its usage limit. The Episode waits (the line moves on) and
    carries on by itself once its step says it can (`Step.ready_again`)."""

    def __init__(self, reason: str, details: str = "", resets_at: float | None = None, ai: str | None = None) -> None:
        super().__init__(reason)
        # reason: "no_ai" · "signed_out" · "usage_limit"; resets_at: when a usage limit lifts (Unix time), if known;
        # ai: the AI it waits for ("claude", "codex"), if there is one
        self.wait = {"reason": reason, "details": details, "resets_at": resets_at, "since": time.time(), "ai": ai}


class StepFailed(Exception):
    """The step broke for good. The Episode turns red with Retry; the line moves on."""

    def __init__(self, message: str, advice: str, details: str = "") -> None:
        super().__init__(message)
        self.error = {"message": message, "advice": advice, "details": details}


@dataclass
class Job:
    """One step's view of one Episode."""

    folder: Path
    episode: dict  # the step may add keys; the line saves them when the step finishes
    progress: Callable[..., None]  # progress(0–100, note=None); a note replaces the step's own words on the card
    cancelled: threading.Event

    def stop_if_cancelled(self) -> None:
        if self.cancelled.is_set():
            raise Cancelled()


class Step:
    """One step of the line. `run` raises StepFailed, Offline or Cancelled, or returns when done."""

    id: str

    def run(self, job: Job) -> None:
        raise NotImplementedError

    def after_done(self, job: Job) -> None:
        """Runs once the step is saved as done, so a quit or crash before that save loses nothing it needs."""

    def ready_again(self, wait: dict) -> bool:
        """After WaitForAI (its `wait`): can the step run again now? Asked now and then while the Episode waits."""
        return True


class Mac(Protocol):
    def trash(self, path: Path) -> None: ...
    def keep_awake(self): ...  # a context manager
    def online(self) -> bool: ...
    def free_bytes(self, path: Path) -> int: ...
    def run_in_terminal(self, command: str) -> None: ...
    def show_in_finder(self, path: Path) -> None: ...


def waits_for_models(episode: dict) -> bool:
    # `waiting_for` says so; older episode.json files only had the note
    return episode["status"] == "waiting" and (episode.get("waiting_for") == "models" or
                                               episode.get("note") == WAITING_FOR_MODELS)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


class Line:
    def __init__(self, library: Callable[[], Library], steps: list[Step], events: EventBus, mac: Mac,
                 models_ready: Callable[[], bool] = lambda: True, room: Callable[[], bool] = lambda: True,
                 room_seconds: float = ROOM_CHECK_SECONDS, saved: Callable[[dict], None] = lambda episode: None) -> None:
        """`models_ready()`: are the models all downloaded? Episodes waiting for them stay out of line until then
        (call `wake()` when they become ready). `room()`: is there room on the disk? Asked before each Episode; if
        not, the whole line pauses and asks again every `room_seconds` (or at `wake()`). `saved(episode)` runs after
        each episode.json the line saves."""
        self._saved = saved
        self._library = library
        self._models_ready = models_ready
        self._room, self._room_seconds = room, room_seconds
        self._steps = steps
        self._events = events
        self._mac = mac
        self._lock = threading.Lock()  # guards every episode.json change and the current Episode
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._current: str | None = None
        self._working: dict | None = None  # the current Episode's episode.json, as the line holds it
        self._cancel = threading.Event()
        self._idle = threading.Event()  # set while no Episode is being worked on
        self._idle.set()
        self._cancelling: set[str] = set()
        self._thread: threading.Thread | None = None

    # ── control ──────────────────────────────────────────

    def start(self, first: Callable[[], None] | None = None) -> None:
        """Start working through the line in the background. `first` runs once before the first Episode."""
        def run() -> None:
            if first:
                first()
            self._loop()
        self._thread = threading.Thread(target=run, name="line", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the current step where it is. Its status stays saved, so the next start resumes it."""
        self._stopping.set()
        self._cancel.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=10)

    @contextmanager
    def held(self):
        """While inside, no Episode starts or changes. Gives True if none is being worked on right now."""
        with self._lock:
            yield self._current is None

    def wake(self) -> None:
        """Something changed (an Episode was added or retried): look at the line again."""
        self._wake.set()

    def retry(self, id: str) -> dict | None:
        """A failed Episode goes to the end of the line and resumes from the failed step. None if it can't."""
        with self._lock:
            found = self._library().find(id)
            if not found or found[1]["status"] != "failed":
                return None
            folder, episode = found
            episode.update(status="in_line", error=None, progress=None, line_at=now())
            self._save(folder, episode)
        self.wake()
        return episode

    def again(self, id: str, step: str) -> dict | None:
        """Run a done step again (a Rewrite of the Summary): a ready Episode goes to the end of the line with that
        step to do. None if it isn't ready."""
        with self._lock:
            found = self._library().find(id)
            if not found or found[1]["status"] != "ready" or step not in found[1].get("steps_done", []):
                return None
            folder, episode = found
            episode["steps_done"].remove(step)
            if not episode.get("ready_at"):  # it was ready; older Episodes didn't say when
                episode["ready_at"] = episode.get("added") or now()
            episode.update(status="in_line", step=step, error=None, progress=None, line_at=now())
            self._save(folder, episode)
        self.wake()
        return episode

    def opened(self, id: str) -> dict | None:
        """The user opened the Episode's Hub: note when. None if there is no such Episode."""
        with self._lock:
            found = self._library().find(id)
            if not found:
                return None
            folder, episode = found  # as last saved (under this lock), never the dict a step may be changing
            episode["opened"] = now()
            if self._current == id and self._working is not None:
                self._working["opened"] = episode["opened"]  # the line saves that dict whole, so it keeps the time
            self._save(folder, episode)
            return episode

    def cancel(self, id: str) -> bool:
        """Stop the Episode's work and move its folder to the Trash. False once its Transcript is done."""
        with self._lock:
            found = self._library().find(id)
            if not found or found[1].get("transcript_done"):
                return False
            self._cancelling.add(id)
            working_on_it = self._current == id
            if working_on_it:
                self._cancel.set()
        try:
            if working_on_it:
                self._idle.wait(CANCEL_WAIT_SECONDS)
            self._mac.trash(found[0])
            self._events.publish("episode_removed", {"id": id})
        finally:
            with self._lock:
                self._cancelling.discard(id)
        return True

    # ── the work ─────────────────────────────────────────

    def _loop(self) -> None:
        while not self._stopping.is_set():
            self._unwait()
            picked = self._next()
            if not picked:
                self._wake.wait(RESCAN_SECONDS)
                self._wake.clear()
                continue
            paused = False
            try:
                if self._room():
                    self._process(*picked)
                else:
                    paused = True
            finally:
                with self._lock:
                    self._current, self._working = None, None
                    self._idle.set()
            if paused:  # the Mac is almost full: nothing starts until there is room again
                self._wake.wait(self._room_seconds)
                self._wake.clear()

    def _next(self) -> tuple[Path, dict] | None:
        """The Episode that was put in line first and still has steps to do."""
        with self._lock:
            models_ready = self._models_ready()
            waiting = [
                (folder, episode) for folder, episode in self._library().episodes()
                if episode["status"] not in ("failed", "waiting_ai")
                and (models_ready or not waits_for_models(episode))
                and episode["id"] not in self._cancelling
                # steps to do, or all done but not saved as ready (stopped between those two saves)
                and (any(step.id not in episode.get("steps_done", []) for step in self._steps)
                     or episode["status"] != "ready")
            ]
            if not waiting:
                return None
            folder, episode = min(waiting, key=lambda item: item[1].get("line_at") or item[1].get("added", ""))
            self._current, self._working = episode["id"], episode
            self._cancel = threading.Event()
            self._idle.clear()
            if self._stopping.is_set():
                self._cancel.set()
            return folder, episode

    def _process(self, folder: Path, episode: dict) -> None:
        cancelled = self._cancel
        last = [None]

        def progress(pct: float, note: str | None = None) -> None:
            whole = max(0, min(100, int(pct)))
            if (whole, note) != last[0]:
                last[0] = (whole, note)
                self._change(folder, episode, cancelled, progress=whole, note=note)

        episode.setdefault("steps_done", [])
        for step in self._steps:
            if step.id in episode["steps_done"]:
                step.after_done(Job(folder, episode, progress, cancelled))  # in case a stop came before it ran
                continue
            job = Job(folder, episode, progress, cancelled)
            while True:
                if not self._change(folder, episode, cancelled, status="working", step=step.id, progress=0, note=None,
                                    error=None, waiting_for_ai=None, waiting_for=None):
                    return
                try:
                    with self._mac.keep_awake():
                        step.run(job)
                    break
                except Cancelled:
                    return
                except Offline:
                    if not self._wait_until(self._mac.online, folder, episode, cancelled):
                        return
                except WaitForModels:
                    self._change(folder, episode, cancelled, status="waiting", progress=None, note=WAITING_FOR_MODELS,
                                 waiting_for="models")
                    return
                except WaitForAI as waiting:
                    self._change(folder, episode, cancelled, status="waiting_ai", progress=None, note=None,
                                 waiting_for_ai=waiting.wait)
                    return
                except StepFailed as failed:
                    self._change(folder, episode, cancelled, status="failed", progress=None, note=None,
                                 error=failed.error)
                    return
            episode["steps_done"].append(step.id)
            if not self._change(folder, episode, cancelled):
                return
            step.after_done(job)
            if not self._change(folder, episode, cancelled):
                return
        # Finished while no window was open: Home marks it New until it is opened.
        self._change(folder, episode, cancelled, status="ready", step=None, progress=None, note=None,
                     ready_at=now(), finished_away=self._events.listeners() == 0)

    def _unwait(self) -> None:
        """Every Episode waiting for an AI whose step can run again goes back in line, in its old place."""
        for _, episode in self._library().episodes():
            if episode["status"] != "waiting_ai":
                continue
            step = next((step for step in self._steps if step.id == episode.get("step")), None)
            if step and not step.ready_again(episode.get("waiting_for_ai") or {}):
                continue
            with self._lock:
                found = self._library().find(episode["id"])
                if found and found[1]["status"] == "waiting_ai":
                    found[1].update(status="in_line", waiting_for_ai=None)
                    self._save(*found)

    def _wait_until(self, ready: Callable[[], bool], folder: Path, episode: dict, cancelled: threading.Event,
                    note: str | None = None) -> bool:
        """Status "waiting" (for the internet, or with `note` for what else) until `ready()`. False if cancelled."""
        if not self._change(folder, episode, cancelled, status="waiting", progress=None, note=note):
            return False
        while not ready():
            if cancelled.wait(INTERNET_POLL_SECONDS):
                return False
        return True

    def _change(self, folder: Path, episode: dict, cancelled: threading.Event, **changes) -> bool:
        """Save changes to the Episode and tell the web app. False (and nothing saved) once cancelled."""
        with self._lock:
            if cancelled.is_set():
                return False
            episode.update(changes)
            self._save(folder, episode)
        return True

    def _save(self, folder: Path, episode: dict) -> None:
        Library.save(folder, episode)
        self._events.publish("episode", card(episode))
        self._saved(episode)
