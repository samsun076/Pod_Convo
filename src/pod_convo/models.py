"""The models every Episode needs (spec §4 Setup, §12): the speech-to-text model (Cohere Nano), the speaker-label
helper and its model. They start downloading at once on a fresh install, and again at every start until all are here
(each download resumes, and is quick once it is here). A part that fails is tried 3 more times; then the Models row
turns red with Retry, and a banner shows on every page. settings.json remembers once they are all here."""

import threading
import time
from collections.abc import Callable
from pathlib import Path

from pod_convo import settings
from pod_convo.events import EventBus

# The parts, in download order, with about how many bytes each is (for one progress bar over all of them).
PARTS = {"fast": 915_636_154, "helper": 8_000_000, "speakers": 202_000_000}
RETRIES = 3
RETRY_SECONDS = 10
FAILED = {
    "id": "models",
    "message": "Pod_Convo couldn't download its models.",
    "advice": "New Episodes wait until it can. Check your internet, then Retry.",
    "button": "Retry",
}

# fetch(part, progress(percent 0–100)): download one part (resuming; quick if it is already here). Raises on failure.
Fetch = Callable[[str, Callable[[float], None]], None]


class Models:
    def __init__(self, settings_dir: Path, events: EventBus, fetch: Fetch, changed: Callable[[], None],
                 retry_seconds: float = RETRY_SECONDS) -> None:
        """`changed()` runs when they become ready or fail (the line looks again; the banner changes)."""
        self._settings_dir, self._events, self._fetch, self._changed = settings_dir, events, fetch, changed
        self._retry_seconds = retry_seconds
        self._lock = threading.Lock()
        self._running = False
        self._done: dict[str, float] = {}  # part → percent
        self._started: float | None = None
        self._error: str | None = None

    def ready(self) -> bool:
        return bool(settings.read(self._settings_dir).get("models_ready"))

    def state(self) -> dict:
        """`{state: downloading · ready · failed, percent, bytes_done, bytes_total, seconds_left, error}`."""
        total = sum(PARTS.values())
        if self.ready():
            return {"state": "ready", "percent": 100, "bytes_done": total, "bytes_total": total, "seconds_left": None,
                    "error": None}
        with self._lock:
            done = int(sum(PARTS[part] * percent / 100 for part, percent in self._done.items()))
            seconds_left = None
            if self._started and done:
                rate = done / max(time.monotonic() - self._started, 0.001)
                seconds_left = int((total - done) / rate)
            return {"state": "failed" if self._error else "downloading", "percent": int(100 * done / total),
                    "bytes_done": done, "bytes_total": total, "seconds_left": seconds_left, "error": self._error}

    def problems(self) -> list[dict]:
        """The banner while the download has failed for good."""
        error = self.state()["error"]
        return [FAILED | {"details": error}] if error else []

    def start(self) -> None:
        """Download what isn't here yet, in the background. Also Retry. Does nothing while downloading or once ready."""
        with self._lock:
            if self._running or settings.read(self._settings_dir).get("models_ready"):
                return
            self._running, self._error = True, None
            self._started = time.monotonic()
        threading.Thread(target=self._run, name="models", daemon=True).start()
        self._publish()

    def _publish(self) -> None:
        self._events.publish("models", self.state())

    def _progress(self, part: str, percent: float) -> None:
        with self._lock:
            self._done[part] = max(0.0, min(100.0, percent))
        self._publish()

    def _run(self) -> None:
        try:
            for part in PARTS:
                for attempt in range(RETRIES + 1):
                    try:
                        self._fetch(part, lambda percent, part=part: self._progress(part, percent))
                        break
                    except Exception as error:  # the network or the disk
                        if attempt == RETRIES:
                            with self._lock:
                                self._error = f"{part}: {error}"[-2000:]
                            return
                        time.sleep(self._retry_seconds)
                self._progress(part, 100)
            settings.save(self._settings_dir, models_ready=True)
        except Exception as error:  # anything else (the disk, say): red with Retry, never stuck "downloading"
            with self._lock:
                self._error = f"{type(error).__name__}: {error}"[-2000:]
        finally:
            with self._lock:
                self._running = False
            self._publish()
            self._changed()
