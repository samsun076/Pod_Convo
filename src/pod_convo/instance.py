"""The one running server, as seen through small files in the settings folder.

- `server.lock`: the running server holds a lock on it for its whole life, so there is never a second one.
- `running.json`: its pid and port. Removed on a clean stop, so if it is still there with no server,
  the server died with windows maybe still open.
- `windows_left`: written on a clean stop with windows open.
  After either, the next start waits a moment for those windows to reconnect (they do it by themselves).
- `token`: the secret for the token cookie. Kept across restarts, so an open window keeps working.
"""

import fcntl
import json
import os
import secrets
from pathlib import Path


class Instance:
    def __init__(self, settings_dir: Path) -> None:
        self._dir = settings_dir
        self._lock: int | None = None

    # ── the server's side ───────────────────────────────

    def claim(self) -> bool:
        """Become the one server. False if another one already is."""
        self._dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(self._dir / "server.lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return False
        self._lock = fd
        return True

    def announce(self, port: int) -> None:
        _write_private(self._dir / "running.json", json.dumps({"pid": os.getpid(), "port": port}))
        (self._dir / "windows_left").unlink(missing_ok=True)

    def release(self, windows_open: int = 0) -> None:
        """A clean stop. `windows_open`: how many windows were still open (they will try to reconnect)."""
        if windows_open:
            _write_private(self._dir / "windows_left", str(windows_open))
        (self._dir / "running.json").unlink(missing_ok=True)
        if self._lock is not None:
            os.close(self._lock)  # closing drops the lock
            self._lock = None

    def token(self) -> str:
        path = self._dir / "token"
        try:
            return path.read_text().strip()
        except FileNotFoundError:
            token = secrets.token_urlsafe(32)
            _write_private(path, token)
            return token

    # ── the launcher's side ─────────────────────────────

    def running(self) -> dict | None:
        """{"pid", "port"} of the running server, or None if there is none."""
        if not self._held():
            return None
        try:
            return json.loads((self._dir / "running.json").read_text())
        except (OSError, ValueError):
            return None  # starting: it holds the lock but hasn't said where it is yet

    def windows_may_return(self) -> bool:
        """No server now, but the last one crashed or stopped with windows open."""
        if self._held():
            return False
        return (self._dir / "running.json").exists() or (self._dir / "windows_left").exists()

    def _held(self) -> bool:
        try:
            fd = os.open(self._dir / "server.lock", os.O_RDWR)
        except FileNotFoundError:
            return False
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True
        finally:
            os.close(fd)


def _write_private(path: Path, text: str) -> None:
    """Write a file only this user can read."""
    temp = path.with_name(f".{path.name}.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as file:
        file.write(text)
    temp.replace(path)
