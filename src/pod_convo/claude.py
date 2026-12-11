"""The user's own `claude`, in JSON mode (spec §8). One helper process per open Chat.

We speak the CLI's stream-json protocol directly instead of through the Agent SDK: the SDK's wheels bundle a
second `claude` (~140 MB download) that we would never run. Everything about the protocol lives in this file,
behind `Helper`, so the SDK could be swapped back in here alone. Message types we don't know are ignored.
"""

import json
import os
import shutil
import subprocess
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# "My login" mode: these never reach the helper, so it can't bill an API key instead of the user's login.
STRIPPED = ("ANTHROPIC_API_KEY", "CODEX_API_KEY", "OPENAI_API_KEY")
# Clean room, belt and braces on top of `--setting-sources ""`: no CLAUDE.md, no auto-memory.
CLEAN_ROOM = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
# Where `claude` usually is, for when the app was started without the user's shell PATH (the launcher).
USUAL_PLACES = ("~/.local/bin/claude", "~/.claude/local/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude")


def find() -> str | None:
    """The user's installed `claude`, or None."""
    found = shutil.which("claude")
    if found:
        return found
    return next((str(p) for p in map(lambda s: Path(s).expanduser(), USUAL_PLACES) if os.access(p, os.X_OK)), None)


def environment(environ: dict[str, str] | None = None) -> dict[str, str]:
    """The helper's environment: ours, minus every API key, plus the clean-room switches."""
    environ = dict(os.environ if environ is None else environ)
    return {k: v for k, v in environ.items() if k not in STRIPPED} | CLEAN_ROOM


class HelperFailed(Exception):
    """`claude` couldn't start, or stopped before it answered. `str()` is the raw detail."""


@dataclass
class Reply:
    text: str = ""
    session_id: str | None = None
    error: str | None = None  # the CLI's own words when `is_error` (not the result subtype: spec §8)
    stopped: bool = False  # cut short by `interrupt()`


class Helper:
    """One running `claude -p` with stream-json in and out, for one Chat. Ask one question at a time."""

    def __init__(self, cli: str, room: Path, prompt: Path, resume: str | None = None) -> None:
        args = [
            cli, "-p",
            "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--include-partial-messages",
            "--tools", "",  # no tools
            "--setting-sources", "",  # clean room: none of the user's settings (hooks, plugins, CLAUDE.md)
            "--strict-mcp-config",  # …and no MCP servers
            "--disable-slash-commands",
            "--append-system-prompt-file", str(prompt),
        ]
        if resume:
            args += ["--resume", resume]
        room.mkdir(parents=True, exist_ok=True)
        try:
            self._process = subprocess.Popen(
                args, cwd=room, env=environment(), text=True, bufsize=1,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
        except OSError as error:
            raise HelperFailed(str(error)) from error
        self._lock = threading.Lock()
        self._stderr: list[str] = []
        threading.Thread(target=self._read_stderr, daemon=True).start()
        self.session_id = resume

    def ask(self, text: str, on_text: Callable[[str], None]) -> Reply:
        """Send one question; `on_text(all text so far)` as it streams. Returns when the answer is done."""
        self._send({"type": "user", "message": {"role": "user", "content": text}})
        reply, streamed = Reply(session_id=self.session_id), False
        for line in self._process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            kind = message.get("type")
            reply.session_id = message.get("session_id") or reply.session_id
            if kind == "stream_event":
                delta = message.get("event", {}).get("delta", {})
                if delta.get("type") == "text_delta":
                    reply.text += delta.get("text", "")
                    streamed = True
                    on_text(reply.text)
            elif kind == "assistant" and not streamed:  # no partial messages: take the whole one
                said = "".join(b.get("text", "") for b in message.get("message", {}).get("content", [])
                               if b.get("type") == "text")
                if said:
                    reply.text += said
                    on_text(reply.text)
            elif kind == "result":
                if message.get("is_error"):
                    if message.get("subtype") == "error_during_execution" and self._interrupted:
                        reply.stopped = True
                    else:
                        reply.error = str(message.get("result") or message.get("errors") or message)
                elif not reply.text and message.get("result"):
                    reply.text = message["result"]
                    on_text(reply.text)
                self.session_id = reply.session_id
                self._interrupted = False
                return reply
            # anything else (system, rate limits, control replies, types we don't know yet): ignored
        self._process.wait()
        raise HelperFailed("".join(self._stderr).strip() or f"claude stopped (exit {self._process.returncode})")

    _interrupted = False

    def interrupt(self) -> None:
        """Stop the answer being written, with the CLI's own interrupt. The helper stays up for the next one."""
        self._interrupted = True
        self._send({"type": "control_request", "request_id": f"stop-{uuid.uuid4().hex[:8]}",
                    "request": {"subtype": "interrupt"}})

    def close(self) -> None:
        """Stop the helper: end its input, wait a few seconds, then kill."""
        try:
            self._process.stdin.close()
        except OSError:
            pass
        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()

    def alive(self) -> bool:
        return self._process.poll() is None

    def _send(self, message: dict) -> None:
        with self._lock:
            try:
                self._process.stdin.write(json.dumps(message) + "\n")
                self._process.stdin.flush()
            except OSError as error:
                raise HelperFailed("".join(self._stderr).strip() or str(error)) from error

    def _read_stderr(self) -> None:
        for line in self._process.stderr:
            self._stderr.append(line)
            del self._stderr[:-50]  # keep only the last lines
