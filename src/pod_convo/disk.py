"""Room on the disk (spec §6 The line, §12): before each Episode there must be at least 2 GB free. If there isn't, the
whole line pauses with a banner ("Your Mac is almost full.") and carries on by itself once there is room again."""

import threading
from collections.abc import Callable

MIN_FREE = 2_000_000_000  # bytes
FULL = {
    "id": "disk_full",
    "message": "Your Mac is almost full.",
    "advice": "Free up 2 GB and Pod_Convo carries on by itself.",
    "button": "Check again",
}


class Disk:
    def __init__(self, free: Callable[[], int], where: Callable[[], str], changed: Callable[[], None]) -> None:
        """`free()`: bytes free where the Episodes live (`where()`); `changed()` runs when the banner comes or goes."""
        self._free, self._where, self._changed = free, where, changed
        self._lock = threading.Lock()
        self._full: str | None = None  # the banner's details while the Mac is almost full

    def room(self) -> bool:
        """Look now: is there room for the next Episode? Also Check again."""
        try:
            free = self._free()
        except OSError:
            return True  # can't tell: don't stop the line over it
        full = f"{free / 1e9:.1f} GB free on the disk that holds {self._where()}." if free < MIN_FREE else None
        with self._lock:
            before, self._full = self._full, full
        if (before is None) != (full is None):
            self._changed()
        return full is None

    def problems(self) -> list[dict]:
        with self._lock:
            return [FULL | {"details": self._full}] if self._full else []
