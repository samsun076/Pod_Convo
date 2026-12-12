"""The Mac edge: the Trash, keeping the Mac awake, whether the internet is there, Finder and Terminal."""

import os
import shutil
import socket
import subprocess
import tempfile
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

    def free_bytes(self, path: Path) -> int:
        """Bytes free on the disk that holds `path` (or the nearest folder above it that is there)."""
        while not path.exists() and path != path.parent:
            path = path.parent
        return shutil.disk_usage(path).free

    def show_in_finder(self, path: Path) -> None:
        """Open a Finder window with `path` picked (or its folder, if it isn't there yet)."""
        if path.exists():
            subprocess.run(["/usr/bin/open", "-R", str(path)], check=True, capture_output=True, timeout=30)
        else:
            subprocess.run(["/usr/bin/open", str(path.parent)], check=True, capture_output=True, timeout=30)

    def run_in_terminal(self, command: str) -> None:
        """Open a new macOS Terminal window running `command` (a shell line). Done by opening a `.command` file
        (it deletes itself), so no "wants to control Terminal" permission is needed, unlike AppleScript."""
        handle, name = tempfile.mkstemp(prefix="pod-convo-", suffix=".command")
        with os.fdopen(handle, "w") as script:
            script.write(f'#!/bin/sh\nrm -f "$0"\n{command}\n')
        os.chmod(name, 0o700)
        subprocess.run(["/usr/bin/open", "-a", "Terminal", name], check=True, capture_output=True, timeout=30)
