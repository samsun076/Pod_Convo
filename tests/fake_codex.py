"""Stands in for the user's `codex` (an AI CLI, the outer edge). Run as a program by the app, as `codex app-server`.

It speaks the app-server's JSON-RPC (one JSON per line on stdin/stdout) like the real one. The message shapes are
copied from the real `codex` 0.172 (signed in, signed out, a failed resume, a 401 mid-turn).
What it does is set by `<this file>.json` next to it; what it saw goes to `<this file>.log` (one JSON per line).
"""

import json
import os
import sys
import threading
import time
from pathlib import Path

me = Path(sys.argv[0])
log = Path(f"{me}.log").open("a")
lock = threading.Lock()


def scenario() -> dict:
    return json.loads(Path(f"{me}.json").read_text())  # read again each time: a test may change it meanwhile


def note(**what) -> None:
    with lock:
        log.write(json.dumps(what) + "\n")
        log.flush()


def say(message: dict) -> None:
    with lock:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()


def notify(method: str, params: dict) -> None:
    say({"method": method, "params": params})


env = {k: v for k, v in os.environ.items() if k.endswith("_API_KEY") or k == "CODEX_HOME"}
note(started=sys.argv[1:], env=env, cwd=os.getcwd(), pid=os.getpid())

threads: dict[str, dict] = {}  # thread id → its start params
interrupted = threading.Event()
turns = 0


def answer(thread: str, turn: str, text: str) -> None:
    now = scenario()
    time.sleep(now.get("seconds", 0))
    if now.get("hold"):  # a long answer: goes on until interrupted (or forever, with "ignore_interrupt")
        notify("item/agentMessage/delta", {"threadId": thread, "turnId": turn, "itemId": "m1", "delta": "Partly"})
        while not (interrupted.wait(0.05) and not now.get("ignore_interrupt")):
            pass
        interrupted.clear()
        notify("turn/completed", {"threadId": thread, "turn": {"id": turn, "items": [], "status": "interrupted",
                                                               "error": None}})
        return
    if now.get("unauthorized"):  # the login went bad mid-chat: the real one retries, then gives up like this
        error = {"message": "unexpected status 401 Unauthorized: Missing bearer or basic authentication in header",
                 "codexErrorInfo": {"httpConnectionFailed": {"httpStatusCode": 401}}, "additionalDetails": None}
        notify("error", {"error": error, "willRetry": False, "threadId": thread, "turnId": turn})
        notify("turn/completed", {"threadId": thread, "turn": {"id": turn, "items": [], "status": "failed",
                                                               "error": error}})
        return
    said = now.get("answer", "Bees.")
    if now.get("answers"):  # one answer per question, in order (the last one again after that)
        said = now["answers"][min(turns, len(now["answers"])) - 1]
    item = {"type": "agentMessage", "id": "m1", "text": "", "phase": "final_answer"}
    notify("item/started", {"item": {"type": "reasoning", "id": "r1", "summary": [], "content": []},
                            "threadId": thread, "turnId": turn})
    notify("item/started", {"item": item, "threadId": thread, "turnId": turn})
    half = len(said) // 2
    for delta in (said[:half], said[half:]):
        notify("item/agentMessage/delta", {"threadId": thread, "turnId": turn, "itemId": "m1", "delta": delta})
    notify("item/completed", {"item": item | {"text": said}, "threadId": thread, "turnId": turn})
    usage = {"totalTokens": 11257, "inputTokens": 10823, "cachedInputTokens": 8448, "cacheWriteInputTokens": 0,
             "outputTokens": 434, "reasoningOutputTokens": 391}
    notify("thread/tokenUsage/updated", {"threadId": thread, "turnId": turn, "tokenUsage": {
        "total": usage, "last": usage, "modelContextWindow": 475000}})
    notify("turn/completed", {"threadId": thread, "turn": {"id": turn, "items": [item | {"text": said}],
                                                           "status": "completed", "error": None}})


for line in sys.stdin:
    message = json.loads(line)
    note(got=message)
    method, id, params = message.get("method"), message.get("id"), message.get("params") or {}
    if id is None:
        continue  # a notification (`initialized`)
    if method == "initialize":
        say({"id": id, "result": {"userAgent": "fake/0.172.0", "codexHome": "/tmp/fake-codex",
                                  "platformFamily": "unix", "platformOs": "macos"}})
    elif method == "account/read":
        time.sleep(scenario().get("account_seconds", 0))  # a slow answer
        account = None if scenario().get("signed_out") else {"type": "chatgpt", "email": "you@example.com",
                                                             "planType": "plus", "workspaceName": None}
        say({"id": id, "result": {"account": account, "userId": None, "requiresOpenaiAuth": True}})
    elif method == "thread/resume" and scenario().get("resume_fails"):
        say({"error": {"code": -32600, "message": f"no rollout found for thread id {params['threadId']}"}, "id": id})
    elif method in ("thread/start", "thread/resume"):
        thread = params.get("threadId") or f"t-{os.getpid()}-{len(threads) + 1}"
        threads[thread] = params
        say({"id": id, "result": {"thread": {"id": thread, "ephemeral": bool(params.get("ephemeral"))},
                                  "model": "gpt-fake", "cwd": params.get("cwd"), "instructionSources": [],
                                  "approvalPolicy": params.get("approvalPolicy"),
                                  "sandbox": {"type": "readOnly", "networkAccess": False}}})
    elif method == "turn/start":
        turns += 1
        turn = f"u-{turns}"
        say({"id": id, "result": {"turn": {"id": turn, "items": [], "status": "inProgress", "error": None}}})
        text = "".join(part.get("text", "") for part in params["input"])
        threading.Thread(target=answer, args=(params["threadId"], turn, text), daemon=True).start()
    elif method == "turn/interrupt":
        interrupted.set()
        say({"id": id, "result": {}})
    else:
        say({"id": id, "result": {}})
time.sleep(scenario().get("exit_seconds", 0))  # its input ended: it takes this long to stop
