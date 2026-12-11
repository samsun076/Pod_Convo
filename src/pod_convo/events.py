"""Live updates: an in-process bus that the SSE endpoint streams to the web app."""

import asyncio
import json
import threading
from collections.abc import AsyncIterator

KEEP_ALIVE_SECONDS = 15


class EventBus:
    """Fan-out of events to every open SSE stream. `publish` is safe from any thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()

    def publish(self, kind: str, data: dict) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for loop, queue in subscribers:
            loop.call_soon_threadsafe(queue.put_nowait, (kind, data))

    def close(self) -> None:
        """End every open stream (the server is stopping)."""
        with self._lock:
            subscribers = list(self._subscribers)
        for loop, queue in subscribers:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    def listeners(self) -> int:
        """How many streams are open: one per open app window or tab."""
        with self._lock:
            return len(self._subscribers)

    async def stream(self) -> AsyncIterator[str]:
        """SSE text for one client: a `hello` event, then every published event."""
        entry = (asyncio.get_running_loop(), asyncio.Queue())
        with self._lock:
            self._subscribers.add(entry)
        try:
            yield _format("hello", {})
            while True:
                try:
                    event = await asyncio.wait_for(entry[1].get(), KEEP_ALIVE_SECONDS)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if event is None:
                    return
                yield _format(*event)
        finally:
            with self._lock:
                self._subscribers.discard(entry)


def _format(kind: str, data: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(data)}\n\n"
