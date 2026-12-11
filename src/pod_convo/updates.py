"""Keeps the app's own yt-dlp up to date, silently. Only a failed update is shown (as a problem)."""

import threading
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
}


class Updates:
    def __init__(self, youtube: YouTube, settings_dir: Path, events: EventBus) -> None:
        self._youtube = youtube
        self._settings_dir = settings_dir
        self._events = events
        self._lock = threading.Lock()
        self._problems: list[dict] = []

    def problems(self) -> list[dict]:
        """App-wide problems to show as a banner on every page."""
        return list(self._problems)

    def daily(self) -> None:
        """Update yt-dlp unless that was done in the last day (at start)."""
        last = settings.read(self._settings_dir).get("ytdlp_updated")
        try:
            if last and datetime.now(UTC) - datetime.fromisoformat(last) < DAILY:
                return
        except ValueError:
            pass
        self.now()

    def now(self) -> bool:
        """Update yt-dlp now (also after every failed download). True if it worked."""
        with self._lock:
            done = self._youtube.update()
            if done.returncode == 0:
                settings.save(self._settings_dir, ytdlp_updated=datetime.now(UTC).isoformat(timespec="seconds"))
                problems = []
            else:
                problems = [FAILED | {"details": (done.stderr or done.stdout or "").strip()[-4000:]}]
            if problems != self._problems:
                self._problems = problems
                self._events.publish("problems", {"problems": problems})
            return done.returncode == 0
