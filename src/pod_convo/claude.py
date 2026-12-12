"""The user's own `claude`, in JSON mode (spec §8). One helper process per open Chat.

We speak the CLI's stream-json protocol directly instead of through the Agent SDK: the SDK's wheels bundle a
second `claude` (~140 MB download) that we would never run. Everything about the protocol lives in this file,
behind `Helper`, so the SDK could be swapped back in here alone. Message types we don't know are ignored.
"""

import json
import os
import shlex
import shutil
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# "My login" mode: these never reach the helper, so it can't bill an API key instead of the user's login.
STRIPPED = ("ANTHROPIC_API_KEY", "CODEX_API_KEY", "OPENAI_API_KEY")
# Clean room, belt and braces on top of `--setting-sources ""`: no CLAUDE.md, no auto-memory.
CLEAN_ROOM = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
# Where `claude` usually is, for when the app was started without the user's shell PATH (the launcher).
STOP_SECONDS = 5  # after Stop's interrupt, how long an answer may go on before its helper is killed
# The official one-line install (Setup shows it with Copy when no AI CLI is found). The app never runs it.
INSTALL_COMMAND = "curl -fsSL https://claude.ai/install.sh | bash"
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


def login_command(cli: str) -> str:
    """The real `claude auth login`, for the user to run in Terminal. Same config folder as the helpers use."""
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (f"CLAUDE_CONFIG_DIR={shlex.quote(config)} " if config else "") + f"{shlex.quote(cli)} auth login"


def _args(cli: str) -> list[str]:
    """`claude` in JSON mode, in the clean room: no tools, none of the user's settings, hooks, plugins or MCP."""
    return [
        cli, "-p",
        "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
        "--include-partial-messages",
        "--tools", "",  # no tools
        "--setting-sources", "",  # clean room: none of the user's settings (hooks, plugins, CLAUDE.md)
        "--strict-mcp-config",  # …and no MCP servers
        "--disable-slash-commands",
    ]


def signed_in(cli: str, room: Path, seconds: float = 15) -> bool:
    """Is `claude` signed in? Asks its startup reply (`initialize`), which says `tokenSource: "none"` when it isn't.
    No question is sent. Started exactly like a helper, so it sees the same login."""
    room.mkdir(parents=True, exist_ok=True)
    try:
        process = subprocess.Popen(_args(cli), cwd=room, env=environment(), text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as error:
        raise HelperFailed(str(error)) from error
    timer = threading.Timer(seconds, process.kill)
    timer.start()
    try:
        process.stdin.write(json.dumps({"type": "control_request", "request_id": "sign-in",
                                        "request": {"subtype": "initialize"}}) + "\n")
        process.stdin.flush()
        for line in process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            response = message.get("response") or {}
            if message.get("type") == "control_response" and response.get("request_id") == "sign-in":
                return (response.get("response") or {}).get("account", {}).get("tokenSource") != "none"
        raise HelperFailed(f"claude stopped (exit {process.wait()})")
    except OSError as error:
        raise HelperFailed(str(error)) from error
    finally:
        timer.cancel()
        process.kill()
        process.wait()


class HelperFailed(Exception):
    """`claude` couldn't start, or stopped before it answered. `str()` is the raw detail."""


class ResumeFailed(HelperFailed):
    """`--resume <session id>` didn't work (the CLI no longer has that session)."""


@dataclass
class Reply:
    text: str = ""
    session_id: str | None = None
    error: str | None = None  # the CLI's own words when `is_error` (not the result subtype: spec §8)
    stopped: bool = False  # cut short by `interrupt()`
    problem: str | None = None  # with `error`: "signed_out", "usage_limit" or "too_big" (the Transcript doesn't fit)
    resets_at: float | None = None  # usage limit: when it lifts (Unix time), if the CLI said
    used: int | None = None  # tokens the session holds after this answer (its last API call: what went in and out)
    size: int | None = None  # tokens the AI can hold (its context window), if the CLI said
    compacted: bool = False  # the CLI compacted the session on the way
    ai: str | None = None  # which AI wrote it ("claude", "codex"), for the AI steps


class Helper:
    """One running `claude -p` with stream-json in and out, for one Chat. Ask one question at a time."""

    def __init__(self, cli: str, room: Path, prompt: Path, resume: str | None = None, model: str | None = None) -> None:
        args = _args(cli) + ["--append-system-prompt-file", str(prompt)]
        if model:  # picked in Settings; none: claude's own default ("Recommended")
            args += ["--model", model]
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
        self._lock = threading.RLock()
        self._resume, self._started = resume, False  # `_started`: the CLI said it's up (its `init` message)
        self._asked, self._busy, self._stopping = 0, False, False
        self._stderr: list[str] = []
        threading.Thread(target=self._read_stderr, daemon=True).start()
        self.session_id = resume

    def ask(self, text: str, on_text: Callable[[str], None]) -> Reply:
        """Send one question; `on_text(all text so far)` as it streams. Returns when the answer is done."""
        with self._lock:
            self._asked += 1
            self._busy, self._stopping = True, False
        try:
            return self._ask(text, on_text)
        finally:
            self._busy = False

    def _ask(self, text: str, on_text: Callable[[str], None]) -> Reply:
        try:
            self._send({"type": "user", "message": {"role": "user", "content": text}})
        except HelperFailed:
            pass  # it already stopped: what it said on the way out is read below
        reply, streamed, refused = Reply(session_id=self.session_id), False, None
        for line in self._process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            kind = message.get("type")
            reply.session_id = message.get("session_id") or reply.session_id
            if kind == "system" and message.get("subtype") == "init":
                self._started = True
            elif kind == "system" and message.get("subtype") == "compact_boundary":
                reply.compacted = True
            elif kind == "stream_event":
                delta = message.get("event", {}).get("delta", {})
                if delta.get("type") == "text_delta":
                    reply.text += delta.get("text", "")
                    streamed = True
                    on_text(reply.text)
            elif kind == "assistant" and message.get("error"):  # the API refused: its words go in `error`
                refused = message["error"]
            elif kind == "rate_limit_event":
                limit = message.get("rate_limit_info") or {}
                if limit.get("status") == "rejected":
                    refused, reply.resets_at = "rate_limit", limit.get("resetsAt")
            elif kind == "assistant" and not streamed:  # no partial messages: take the whole one
                said = "".join(b.get("text", "") for b in message.get("message", {}).get("content", [])
                               if b.get("type") == "text")
                if said:
                    reply.text += said
                    on_text(reply.text)
            elif kind == "result":
                if message.get("is_error"):
                    if self._stopping and message.get("subtype") == "error_during_execution":
                        reply.stopped = True
                    elif self._resume and not self._started:  # `--resume` failed: the session is gone
                        raise ResumeFailed(str(message.get("errors") or message.get("result") or message))
                    else:
                        reply.error = str(message.get("result") or message.get("errors") or message)
                        if refused == "authentication_failed" or message.get("api_error_status") == 401 or \
                                _signed_out(reply.error):
                            reply.problem = "signed_out"
                        elif refused == "rate_limit":
                            reply.problem = "usage_limit"
                        elif "prompt is too long" in reply.error.lower():
                            reply.problem = "too_big"
                elif not reply.text and message.get("result"):
                    reply.text = message["result"]
                    on_text(reply.text)
                reply.used, reply.size = _fullness(message)
                self.session_id = reply.session_id
                return reply
            # anything else (system, control replies, types we don't know yet): ignored
        self._process.wait()
        if self._stopping:  # killed by Stop: keep what came before
            reply.stopped = True
            self.session_id = reply.session_id
            return reply
        raise HelperFailed("".join(self._stderr).strip() or f"claude stopped (exit {self._process.returncode})")

    def stop(self, force: bool = False) -> None:
        """Stop the answer being written: the CLI's own interrupt, and if it is still going `STOP_SECONDS` later,
        kill the helper. `force`: kill it now. Either way the next question starts a new one with `--resume`."""
        with self._lock:
            if not self._busy:
                return
            self._stopping, asked = True, self._asked
        if force:
            self._process.kill()
            return
        try:
            self._send({"type": "control_request", "request_id": f"stop-{uuid.uuid4().hex[:8]}",
                        "request": {"subtype": "interrupt"}})
        except HelperFailed:
            self._process.kill()
            return

        def kill_if_still_going() -> None:
            if self._busy and self._asked == asked:
                self._process.kill()

        timer = threading.Timer(STOP_SECONDS, kill_if_still_going)
        timer.daemon = True
        timer.start()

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


def _signed_out(said: str) -> bool:
    """The CLI's words for a login that has expired or been revoked (it doesn't always flag those with a 401)."""
    said = said.lower()
    return "please run /login" in said or "oauth token has expired" in said or "authentication_error" in said


def _fullness(result: dict) -> tuple[int | None, int | None]:
    """(tokens the session holds now, tokens it can hold) from a `result` message, as far as it says."""
    try:
        last = (result.get("usage") or {}).get("iterations")[-1]
        used = sum(int(last.get(key) or 0) for key in ("input_tokens", "cache_read_input_tokens",
                                                       "cache_creation_input_tokens", "output_tokens"))
    except (TypeError, IndexError, AttributeError, ValueError):
        used = None
    sizes = [m.get("contextWindow") for m in (result.get("modelUsage") or {}).values() if isinstance(m, dict)]
    sizes = [size for size in sizes if isinstance(size, int) and size > 0]
    return used or None, max(sizes, default=None)


def ask_once(cli: str, room: Path, instructions: str, text: str, stop: threading.Event, seconds: float,
             model: str | None = None) -> Reply:
    """One question to a fresh helper (the same clean room as a Chat's), which is then closed. For one-shot AI jobs.
    It is killed if `stop` is set or it takes longer than `seconds` (the Reply is then `stopped`)."""
    room.mkdir(parents=True, exist_ok=True)
    prompt = room / f"once-{uuid.uuid4().hex[:8]}.md"
    prompt.write_text(instructions)
    done = threading.Event()
    try:
        helper = Helper(cli, room, prompt, model=model)

        def watch() -> None:
            deadline = time.monotonic() + seconds
            while not done.wait(0.1):
                if stop.is_set() or time.monotonic() > deadline:
                    helper.stop(force=True)  # does nothing until the question is on its way

        threading.Thread(target=watch, daemon=True).start()
        try:
            return helper.ask(text, lambda said: None)
        finally:
            done.set()
            helper.close()
    finally:
        prompt.unlink(missing_ok=True)


class Claude:
    """Claude as one of the app's AIs: the user's own `claude`, one helper process per open Chat. Codex
    (codex.Codex) has the same shape, so Chats, the Summary and Speaker names work with either."""

    id, name = "claude", "Claude"
    INSTALL_COMMAND = INSTALL_COMMAND

    def __init__(self, cli: Callable[[], str | None], room: Path) -> None:
        self._cli, self._room = cli, room

    def installed(self) -> bool:
        return bool(self._cli())

    def helper(self, key: str, cwd: Path, instructions: str, resume: str | None = None,
               model: str | None = None) -> Helper:
        """A helper for one Chat (`key`). It runs in the clean room, not `cwd`: it has no tools to look anywhere."""
        cli = self._cli()
        if not cli:
            raise HelperFailed("claude isn't installed")
        self._room.mkdir(parents=True, exist_ok=True)
        prompt = self._room / f"{key}.md"
        prompt.write_text(instructions)
        return Helper(cli, self._room, prompt, resume=resume, model=model)

    def ask_once(self, cwd: Path, instructions: str, text: str, stop: threading.Event, seconds: float,
                 model: str | None = None) -> Reply:
        cli = self._cli()
        if not cli:
            raise HelperFailed("claude isn't installed")
        return ask_once(cli, self._room, instructions, text, stop, seconds, model)

    def signed_in(self) -> bool | None:
        """None: no `claude`, or it wouldn't say."""
        cli = self._cli()
        if not cli:
            return None
        try:
            return signed_in(cli, self._room)
        except HelperFailed:
            return None

    def login_command(self) -> str | None:
        cli = self._cli()
        return login_command(cli) if cli else None

    def close(self) -> None:
        pass  # each helper is closed by its Chat
