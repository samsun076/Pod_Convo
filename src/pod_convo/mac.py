"""The Mac edge: the Trash, keeping the Mac awake, and whether the internet is there."""

import os
import socket
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path


class Mac:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._holders = 0
        self._caffeinate: subprocess.Popen | None = None

    def trash(self, path: Path) -> None:
        """Move a file or folder to the macOS Trash (macOS 15+ ships /usr/bin/trash)."""
        subprocess.run(["/usr/bin/trash", str(path)], check=True, capture_output=True, timeout=60)

    @contextmanager
    def keep_awake(self):
        """Keep the Mac from idle-sleeping while inside. `caffeinate -w` also ends if Pod_Convo dies."""
        with self._lock:
            self._holders += 1
            if self._holders == 1:
                self._caffeinate = subprocess.Popen(
                    ["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
        try:
            yield
        finally:
            with self._lock:
                self._holders -= 1
                if self._holders == 0 and self._caffeinate:
                    self._caffeinate.terminate()
                    self._caffeinate.wait(timeout=5)
                    self._caffeinate = None

    def online(self) -> bool:
        try:
            socket.create_connection(("www.youtube.com", 443), timeout=5).close()
            return True
        except OSError:
            return False
