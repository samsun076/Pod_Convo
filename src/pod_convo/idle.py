"""Idle quit: the server stops itself after 30 minutes with no window open and nothing working."""

import time
from collections.abc import Callable

IDLE_SECONDS = 30 * 60


class Idle:
    def __init__(
        self,
        windows: Callable[[], int],
        busy: Callable[[], bool],
        clock: Callable[[], float] = time.monotonic,
        after: float = IDLE_SECONDS,
    ) -> None:
        self._windows, self._busy, self._clock, self._after = windows, busy, clock, after
        self._since: float | None = None

    def should_quit(self) -> bool:
        """Ask now and then. True once it has been idle (no window, no work) for the whole time."""
        if self._windows() > 0 or self._busy():
            self._since = None
            return False
        if self._since is None:
            self._since = self._clock()
        return self._clock() - self._since >= self._after
