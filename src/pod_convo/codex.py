"""The user's own `codex`, through **one shared** `codex app-server` (spec §8) for every Codex Chat, the Summary and
Speaker names. It is started when first needed and stopped about a minute after the last user lets go.

The app-server speaks JSON-RPC, one JSON per line on stdin/stdout. Everything about that protocol lives in this file,
behind `Codex` and `Thread`, which look like claude.py's `Claude` and `Helper` to the rest of the app. Messages we
don't know are ignored.

Codex can't drop its shell, so each thread is read-only, has no network, never asks, and runs in the Episode folder.
Clean room: our app-server runs with its own `CODEX_HOME` (in Application Support), so none of the user's config,
global AGENTS.md, skills, hooks or MCP servers load; their skills in `~/.agents/skills` (and Codex's own bundled
ones) are switched off by name, and their other extras by flags on its command line. The login is the user's own: their `auth.json` is linked in (never
copied, moved or changed by us), and every API key is stripped from its environment. If their login is kept in the
Keychain instead (which Codex files under their own `CODEX_HOME`), it runs in their `CODEX_HOME` with the flags only.
"""

import os
import queue
import shlex
import shutil
import subprocess
import threading
import time
import json
import tomllib
from collections.abc import Callable
from pathlib import Path

from pod_convo.claude import STOP_SECONDS, STRIPPED, HelperFailed, Reply, ResumeFailed

NAME = "Codex"
LINGER_SECONDS = 60  # the shared app-server is stopped this long after the last Chat or job lets go of it
REQUEST_SECONDS = 60  # longest one JSON-RPC request may take
USUAL_PLACES = ("~/.local/bin/codex", "/opt/homebrew/bin/codex", "/usr/local/bin/codex")
# The user's own extras, switched off for our app-server (`--disable <feature>`).
FEATURES_OFF = ("hooks", "plugins", "remote_plugin", "apps", "memories", "browser_use", "computer_use",
                "image_generation", "goals", "multi_agent", "tool_suggest", "skill_search", "in_app_browser")
THREAD = {"approvalPolicy": "never", "sandbox": "read-only"}  # never asks; reads only; no network
LOGIN = ("auth.json", "auth.json.lock", "auth.lock")  # the user's Codex login (and its locks), linked into our home


def find() -> str | None:
    """The user's installed `codex`, or None."""
    found = shutil.which("codex")
    if found:
        return found
    return next((str(p) for p in map(lambda s: Path(s).expanduser(), USUAL_PLACES) if os.access(p, os.X_OK)), None)


def environment(environ: dict[str, str] | None = None) -> dict[str, str]:
    """The app-server's environment: ours, minus every API key ("my login" mode)."""
    environ = dict(os.environ if environ is None else environ)
    return {k: v for k, v in environ.items() if k not in STRIPPED}


def login_command(cli: str) -> str:
    """The real `codex login`, for the user to run in Terminal. Same `CODEX_HOME` as the app-server uses."""
    home = os.environ.get("CODEX_HOME")
    return (f"CODEX_HOME={shlex.quote(home)} " if home else "") + f"{shlex.quote(cli)} login"


def _home() -> Path:
    """The user's own Codex folder."""
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def _config(home: Path) -> dict:
    try:
        with (home / "config.toml").open("rb") as config:
            return tomllib.load(config)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def own_home(home: Path) -> Path | None:
    """Make `home` our app-server's own `CODEX_HOME`, holding only links to the user's login (`LOGIN`, the ones that
    exist; a missing `auth.json` is linked anyway, so a later `codex login` is seen). None: their login is in the
    Keychain, which Codex keeps per `CODEX_HOME`, so it can't be shared this way."""
    user = _home()
    store = _config(user).get("cli_auth_credentials_store")
    if store == "keyring" or store == "auto" and not (user / "auth.json").exists():
        return None
    home.mkdir(parents=True, exist_ok=True)
    for name in LOGIN:
        link, target = home / name, user / name
        if not (target.exists() or name == "auth.json"):
            continue
        if link.is_symlink() and os.readlink(link) == str(target):
            continue
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(target)
    return home


def _args(cli: str, own: bool = True) -> list[str]:
    """`codex app-server` in the clean room. Not in its `own` home: the user's MCP servers are each switched off by name
    (read from their config, which is never written)."""
    args = [cli, "app-server"]
    for feature in FEATURES_OFF:
        args += ["--disable", feature]
    args += ["-c", "notify=[]", "-c", "project_doc_max_bytes=0", "-c", 'web_search="disabled"',
             "-c", 'approval_policy="never"', "-c", 'sandbox_mode="read-only"']
    servers = {} if own else _config(_home()).get("mcp_servers") or {}
    for name in servers:  # codex splits the key on dots and takes the parts as they are (no quoting)
        if "." not in name:
            args += ["-c", f"mcp_servers.{name}.enabled=false"]
    skills = _skills([Path.home() / ".agents" / "skills"] + ([] if own else [_home() / "skills"]))
    off = ",".join(f"{{name={json.dumps(name)},enabled=false}}" for name in skills)
    args += ["-c", "skills.bundled.enabled=false", "-c", f"skills.config=[{off}]"]
    return args


def _skills(folders: list[Path]) -> list[str]:
    """The names of the user's own skills in these folders: each SKILL.md's `name:` (or its folder's name)."""
    names = set()
    for folder in folders:
        try:
            found = sorted(folder.rglob("SKILL.md"))
        except OSError:
            continue
        for skill in found:
            try:
                lines = skill.read_text(errors="replace").splitlines()
            except OSError:
                continue
            name = next((line.split(":", 1)[1].strip().strip("'\"") for line in lines[1:30]
                         if line.startswith("name:")), "") if lines[:1] == ["---"] else ""
            names.add(name or skill.parent.name)
    return sorted(names)


class RpcError(Exception):
    """The app-server answered a request with an error. `str()` is its message."""


_GONE, _STOP = object(), object()  # the app-server stopped; Force stop


class Server:
    """The one shared `codex app-server`. `use()` before talking to it and `let_go()` after; it starts on first use
    and stops `linger` seconds after the last user lets go."""

    def __init__(self, cli: Callable[[], str | None], room: Path, linger: float = LINGER_SECONDS,
                 home: Path | None = None) -> None:
        self._cli, self._room, self._linger = cli, room, linger
        self._home = home or room.with_name(room.name + "-home")  # our own CODEX_HOME
        self._lock = threading.RLock()  # held only briefly: the reader thread needs it too
        self._starting = threading.Lock()  # one start at a time
        self._process: subprocess.Popen | None = None
        self._users = 0
        self._next = 0  # the last request id
        # Each run of the app-server answers only its own: when one ends, only what was sent to it fails.
        self._waiting: dict[int, tuple[threading.Event, list, subprocess.Popen | None]] = {}  # id → (done, [reply], run)
        self._listeners: dict[str, tuple[queue.Queue, subprocess.Popen | None]] = {}  # thread id → (notes, run)
        self._stderr: list[str] = []
        self._timer: threading.Timer | None = None
        self.limits: dict = {}  # the last `account/rateLimits/updated`

    def use(self) -> int:
        """Hold the app-server (starting it if needed). Returns which run of it this is (see `running`)."""
        with self._starting:
            with self._lock:
                self._users += 1
                if self._timer:
                    self._timer.cancel()
                    self._timer = None
            try:
                if not self.running():
                    self._start()
            except BaseException:
                with self._lock:
                    self._users -= 1
                raise
            return self._process.pid

    def let_go(self) -> None:
        with self._lock:
            self._users = max(0, self._users - 1)
            if self._users or not self._process:
                return
            self._timer = threading.Timer(self._linger, self._stop_if_unused)
            self._timer.daemon = True
            self._timer.start()

    def running(self, run: int | None = None) -> bool:
        process = self._process
        return bool(process and process.poll() is None and run in (None, process.pid))

    def request(self, method: str, params: dict, seconds: float = REQUEST_SECONDS) -> dict:
        """Send one request and wait for its result. Raises RpcError (its error) or HelperFailed (it stopped)."""
        with self._lock:
            self._next += 1
            id, done, got = self._next, threading.Event(), []
            self._waiting[id] = (done, got, self._process)
        try:
            self._send({"id": id, "method": method, "params": params})
            if not done.wait(seconds):
                raise HelperFailed(f"codex didn't answer {method} in {seconds:.0f} s")
        finally:
            with self._lock:
                self._waiting.pop(id, None)
        if not got or got[0] is _GONE:
            raise HelperFailed(self._said() or "codex stopped")
        if "error" in got[0]:
            raise RpcError((got[0]["error"] or {}).get("message") or str(got[0]["error"]))
        return got[0].get("result") or {}

    def listen(self, thread: str) -> queue.Queue:
        with self._lock:
            return self._listeners.setdefault(thread, (queue.Queue(), self._process))[0]

    def unlisten(self, thread: str) -> None:
        with self._lock:
            self._listeners.pop(thread, None)

    def close(self) -> None:
        """Stop it now (the server is stopping)."""
        with self._lock:
            if self._timer:
                self._timer.cancel()
            process, self._process = self._process, None
        if process:
            _end(process)

    # ── inside ──

    def _start(self) -> None:
        cli = self._cli()
        if not cli:
            raise HelperFailed("codex isn't installed")
        self._room.mkdir(parents=True, exist_ok=True)
        env, own = environment(), own_home(self._home)
        if own:
            env["CODEX_HOME"] = str(own)
        try:
            process = subprocess.Popen(_args(cli, bool(own)), cwd=self._room, env=env, text=True, bufsize=1,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as error:
            raise HelperFailed(str(error)) from error
        self._process, self._stderr = process, []
        threading.Thread(target=self._read, args=(process,), daemon=True).start()
        threading.Thread(target=self._read_stderr, args=(process,), daemon=True).start()
        try:
            self.request("initialize", {"clientInfo": {"name": "pod_convo", "title": "Pod_Convo", "version": "1"},
                                        "capabilities": {"experimentalApi": False, "requestAttestation": False}})
            self._send({"method": "initialized"})
        except (HelperFailed, RpcError) as error:
            self._process = None
            _end(process)
            raise HelperFailed(str(error)) from error

    def _stop_if_unused(self) -> None:
        with self._lock:
            if self._users:
                return
            process, self._process, self._timer = self._process, None, None
        if process:
            _end(process)

    def _send(self, message: dict) -> None:
        with self._lock:
            process = self._process
            try:
                if not process:
                    raise OSError("codex isn't running")
                process.stdin.write(json.dumps(message) + "\n")
                process.stdin.flush()
            except (OSError, ValueError) as error:
                raise HelperFailed(self._said() or str(error)) from error

    def _read(self, process: subprocess.Popen) -> None:
        for line in process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue
            if "id" in message and "method" in message:  # it asks us something (an approval): never
                self._answer(message)
            elif "id" in message:
                with self._lock:
                    found = self._waiting.get(message["id"])
                if found:
                    found[1].append(message)
                    found[0].set()
            elif message.get("method") == "account/rateLimits/updated":
                self.limits = (message.get("params") or {}).get("rateLimits") or {}
            else:
                thread = (message.get("params") or {}).get("threadId")
                with self._lock:
                    listener = self._listeners.get(thread)
                if listener:
                    listener[0].put(message)
        with self._lock:  # it stopped: nobody waits for it any more
            waiting = [(done, got) for done, got, run in self._waiting.values() if run is process]
            listeners = [notes for notes, run in self._listeners.values() if run is process]
        for done, got in waiting:
            got.append(_GONE)
            done.set()
        for notes in listeners:
            notes.put(_GONE)

    def _answer(self, message: dict) -> None:
        """Approvals are declined (it never asks: approval policy "never"); anything else is refused."""
        if message["method"].endswith("requestApproval"):
            reply = {"id": message["id"], "result": {"decision": "decline"}}
        else:
            reply = {"id": message["id"], "error": {"code": -32601, "message": "Pod_Convo doesn't do that"}}
        try:
            self._send(reply)
        except HelperFailed:
            pass

    def _read_stderr(self, process: subprocess.Popen) -> None:
        for line in process.stderr:
            self._stderr.append(line)
            del self._stderr[:-50]

    def _said(self) -> str:
        return "".join(self._stderr).strip()[-2000:]


def _end(process: subprocess.Popen) -> None:
    """End its input, wait a few seconds, then kill."""
    try:
        process.stdin.close()
    except OSError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def signed_in(server: Server) -> bool:
    """Is `codex` signed in? `account/read` says `account: null` when it isn't."""
    server.use()
    try:
        return _account(server) is not None
    finally:
        server.let_go()


def _account(server: Server) -> dict | None:
    try:
        return server.request("account/read", {}).get("account")
    except RpcError as error:
        raise HelperFailed(str(error)) from error


class Thread:
    """One Codex thread on the shared app-server, for one Chat (or one job, `ephemeral`). Ask one question at a time.
    Its thread is started (or resumed) at the first question, after `account/read`."""

    def __init__(self, server: Server, cwd: Path, instructions: str, resume: str | None = None,
                 model: str | None = None, ephemeral: bool = False) -> None:
        self._server, self._cwd, self._instructions = server, cwd, instructions
        self._model, self._ephemeral = model, ephemeral
        self._run = server.use()
        self._lock = threading.Lock()
        self._thread: str | None = None
        self._turn: str | None = None
        self._busy = self._stopping = self._closed = False
        self._asked = 0
        self._events: queue.Queue | None = None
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
        reply = Reply(session_id=self.session_id)
        if not self._thread:
            if _account(self._server) is None:  # always account/read first
                reply.error, reply.problem = "Not signed in (account/read: no account).", "signed_out"
                return reply
            self._open()
            reply.session_id = self.session_id
        events = self._events
        while not events.empty():  # anything left from an answer cut short
            events.get_nowait()
        try:
            turn = self._server.request("turn/start", {"threadId": self._thread,
                                                       "input": [{"type": "text", "text": text}]})
        except RpcError as error:
            reply.error = str(error)
            return reply
        self._turn = (turn.get("turn") or {}).get("id")
        if self._stopping:  # Stop came before the turn had an id
            self.stop(force=False)
        said: dict[str, str] = {}  # agent message id → its text so far (their commentary left out)
        commentary: set[str] = set()
        failed = None
        while True:
            message = events.get()
            if message is _STOP:
                reply.stopped = True
                break
            if message is _GONE:
                if self._stopping:
                    reply.stopped = True
                    break
                raise HelperFailed(self._server._said() or "codex stopped")
            method, params = message.get("method"), message.get("params") or {}
            item = params.get("item") or {}
            if params.get("turnId") not in (None, self._turn) and method != "turn/completed":
                continue
            if method in ("item/started", "item/completed") and item.get("type") == "agentMessage":
                if item.get("phase") == "commentary":
                    commentary.add(item["id"])
                elif method == "item/completed":
                    said[item["id"]] = item.get("text") or said.get(item["id"], "")
                    reply.text = "\n\n".join(said.values())
                    on_text(reply.text)
                else:
                    said.setdefault(item["id"], "")
            elif method == "item/started" and item.get("type") == "contextCompaction" or method == "thread/compacted":
                reply.compacted = True
            elif method == "item/agentMessage/delta" and params.get("itemId") not in commentary:
                said[params["itemId"]] = said.get(params["itemId"], "") + (params.get("delta") or "")
                reply.text = "\n\n".join(t for t in said.values() if t)
                on_text(reply.text)
            elif method == "thread/tokenUsage/updated":
                usage = params.get("tokenUsage") or {}
                reply.used = (usage.get("last") or {}).get("totalTokens") or None
                reply.size = usage.get("modelContextWindow") or None
            elif method == "error" and not params.get("willRetry"):
                failed = params.get("error") or {}
            elif method == "turn/completed" and (params.get("turn") or {}).get("id") == self._turn:
                turn = params["turn"]
                if turn.get("status") == "interrupted":
                    reply.stopped = True
                elif turn.get("status") == "failed":
                    failed = turn.get("error") or failed or {"message": "codex couldn't answer"}
                break
        if failed and not reply.stopped:
            reply.error = failed.get("message") or str(failed)
            reply.problem, reply.resets_at = _problem(failed.get("codexErrorInfo"), self._server.limits)
        self._turn = None
        return reply

    def _open(self) -> None:
        """Start the thread, or resume the Chat's earlier one (`session_id`)."""
        params = THREAD | {"cwd": str(self._cwd), "developerInstructions": self._instructions}
        if self._model:
            params["model"] = self._model
        try:
            if self.session_id:
                found = self._server.request("thread/resume", params | {"threadId": self.session_id})
            else:
                found = self._server.request("thread/start", params | {"ephemeral": self._ephemeral})
        except RpcError as error:
            if self.session_id:
                raise ResumeFailed(str(error)) from error
            raise HelperFailed(str(error)) from error
        self._thread = self.session_id = found["thread"]["id"]
        self._events = self._server.listen(self._thread)

    def stop(self, force: bool = False) -> None:
        """Stop the answer being written: the CLI's own interrupt (`turn/interrupt`); if it is still going
        `STOP_SECONDS` later, or with `force`, stop waiting for it. (The app-server is shared, so it is never killed
        for one Chat.)"""
        with self._lock:
            if not self._busy:
                return
            self._stopping, asked = True, self._asked
        if force:
            self._give_up()
            return
        if self._thread and self._turn:
            try:
                self._server.request("turn/interrupt", {"threadId": self._thread, "turnId": self._turn}, 10)
            except (RpcError, HelperFailed):
                self._give_up()
                return

        def give_up_if_still_going() -> None:
            if self._busy and self._asked == asked:
                self._give_up()

        timer = threading.Timer(STOP_SECONDS, give_up_if_still_going)
        timer.daemon = True
        timer.start()

    def _give_up(self) -> None:
        if self._events:
            self._events.put(_STOP)
        if self._thread and self._turn:
            threading.Thread(target=self._interrupt_quietly, daemon=True).start()

    def _interrupt_quietly(self) -> None:
        try:
            self._server.request("turn/interrupt", {"threadId": self._thread, "turnId": self._turn}, 10)
        except (RpcError, HelperFailed):
            pass

    def close(self) -> None:
        """Let go of the thread and the app-server (which stops a minute after its last user)."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        if self._busy and self._events:  # an answer is being waited for: it ends here, cut short
            self._stopping = True
            self._events.put(_STOP)
        if self._thread:
            self._server.unlisten(self._thread)
            if self._server.running(self._run):
                try:
                    self._server.request("thread/unsubscribe", {"threadId": self._thread}, 10)
                except (RpcError, HelperFailed):
                    pass
        self._server.let_go()

    def alive(self) -> bool:
        return not self._closed and self._server.running(self._run)


def _problem(info, limits: dict) -> tuple[str | None, float | None]:
    """(problem, resets_at) from a turn's `codexErrorInfo`: "signed_out" (401 / unauthorized) or "usage_limit"."""
    if info == "unauthorized" or isinstance(info, dict) and any(
            isinstance(v, dict) and v.get("httpStatusCode") == 401 for v in info.values()):
        return "signed_out", None
    if info == "contextWindowExceeded":
        return "too_big", None
    if info == "usageLimitExceeded":
        windows = [w for w in (limits.get("primary"), limits.get("secondary")) if isinstance(w, dict)]
        full = [w.get("resetsAt") for w in windows if (w.get("usedPercent") or 0) >= 100 and w.get("resetsAt")]
        return "usage_limit", max(full, default=None)
    return None, None


class Codex:
    """Codex as one of the app's AIs (see claude.Claude for the same shape)."""

    id, name = "codex", NAME
    INSTALL_COMMAND = "npm install -g @openai/codex"  # the official one-line install

    def __init__(self, cli: Callable[[], str | None], room: Path, linger: float = LINGER_SECONDS) -> None:
        self._cli = cli
        self.server = Server(cli, room / "codex", linger)

    def installed(self) -> bool:
        return bool(self._cli())

    def helper(self, key: str, cwd: Path, instructions: str, resume: str | None = None,
               model: str | None = None) -> Thread:
        return Thread(self.server, cwd, instructions, resume, model)

    def ask_once(self, cwd: Path, instructions: str, text: str, stop: threading.Event, seconds: float,
                 model: str | None = None) -> Reply:
        """One question in a fresh thread (not kept), which is then closed. For one-shot AI jobs. It is given up on
        if `stop` is set or it takes longer than `seconds` (the Reply is then `stopped`)."""
        thread = Thread(self.server, cwd, instructions, model=model, ephemeral=True)
        done = threading.Event()

        def watch() -> None:
            deadline = time.monotonic() + seconds
            while not done.wait(0.1):
                if stop.is_set() or time.monotonic() > deadline:
                    thread.stop(force=True)

        threading.Thread(target=watch, daemon=True).start()
        try:
            return thread.ask(text, lambda said: None)
        finally:
            done.set()
            thread.close()

    def signed_in(self) -> bool | None:
        if not self._cli():
            return None
        try:
            return signed_in(self.server)
        except HelperFailed:
            return None

    def login_command(self) -> str | None:
        cli = self._cli()
        return login_command(cli) if cli else None

    def close(self) -> None:
        self.server.close()
