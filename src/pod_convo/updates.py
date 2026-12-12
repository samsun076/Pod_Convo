"""Keeps the app's own yt-dlp up to date, silently. Only a failed update is shown (as a problem).

A failed update is saved in settings.json, so its banner stays across restarts until a good update.
"""

import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pod_convo import settings
from pod_convo.events import EventBus
from pod_convo.youtube import YouTube

DAILY = timedelta(days=1)
FAILED = {
    "id": "ytdlp_update",
    "message": "Pod_Convo couldn't update its YouTube downloader.",
    "advice": "Downloads may fail until it can. It tries again by itself.",
    "button": "Try again",
}


class Updates:
    def __init__(self, youtube: YouTube, settings_dir: Path, events: EventBus,
                 changed: Callable[[], None] | None = None) -> None:
        """`changed()` runs when the problems change (default: publish them)."""
        self._youtube = youtube
        self._changed = changed or (lambda: events.publish("problems", {"problems": self.problems()}))
        self._settings_dir = settings_dir
        self._events = events
        self._lock = threading.Lock()
        failed = settings.read(settings_dir).get("ytdlp_update_failed")
        self._problems: list[dict] = [_failed(failed)] if isinstance(failed, str) else []

    def problems(self) -> list[dict]:
        """App-wide problems to show as a banner on every page."""
        return list(self._problems)

    def daily(self) -> None:
        """Update yt-dlp unless that was done in the last day (at start). After a failed update, always try."""
        if not self._problems and self._updated_today():
            return
        self.now()

    def _updated_today(self) -> bool:
        last = settings.read(self._settings_dir).get("ytdlp_updated")
        try:
            return bool(last) and datetime.now(UTC) - datetime.fromisoformat(last) < DAILY
        except (TypeError, ValueError):
            return False

    def now(self) -> bool:
        """Update yt-dlp now (also after every failed download). True if it worked."""
        with self._lock:
            done = self._youtube.update()
            if done.returncode == 0:
                now = datetime.now(UTC).isoformat(timespec="seconds")
                settings.save(self._settings_dir, ytdlp_updated=now, ytdlp_update_failed=None)
                problems = []
            else:
                details = (done.stderr or done.stdout or "").strip()[-4000:]
                settings.save(self._settings_dir, ytdlp_update_failed=details)
                problems = [_failed(details)]
            if problems != self._problems:
                self._problems = problems
                self._changed()
            return done.returncode == 0


def _failed(details: str) -> dict:
    return FAILED | {"details": details}
