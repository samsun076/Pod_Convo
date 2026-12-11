"""Stands in for the user's `claude` (an AI CLI, the outer edge). Run as a program by the app.

It speaks stream-json like the real one: for each user message on stdin it replays `claude_stream.jsonl`, a real
answer recorded from `claude` 2.1 (so a change in the real protocol shows up when the recording is redone).
What it does is set by `<this file>.json` next to it; what it saw goes to `<this file>.log` (one JSON per line).
"""

import json
import os
import sys
import time
from pathlib import Path

me = Path(sys.argv[0])
scenario = json.loads(Path(f"{me}.json").read_text())
recorded = [json.loads(line) for line in Path(scenario["replay"]).read_text().splitlines() if line.strip()]
log = Path(f"{me}.log").open("a")


def note(**what) -> None:
    log.write(json.dumps(what) + "\n")
    log.flush()


def say(message: dict) -> None:
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


args = sys.argv[1:]
prompt_file = args[args.index("--append-system-prompt-file") + 1] if "--append-system-prompt-file" in args else None
note(started=args, env=dict(os.environ), cwd=os.getcwd(), prompt=Path(prompt_file).read_text() if prompt_file else None)
session = args[args.index("--resume") + 1] if "--resume" in args else scenario.get("session", "s-1")
answer = scenario.get("answer", "Bees.")

for line in sys.stdin:
    message = json.loads(line)
    note(got=message)
    if message.get("type") != "user":
        continue
    time.sleep(scenario.get("seconds", 0))  # a slow answer
    if scenario.get("error"):
        say({"type": "result", "subtype": "success", "is_error": True, "result": scenario["error"], "session_id": session})
        continue
    for recorded_message in recorded:
        out = json.loads(json.dumps(recorded_message).replace("Bees.", answer))
        if "session_id" in out:
            out["session_id"] = session
        if scenario.get("hold") and out["type"] == "assistant":
            stop = json.loads(sys.stdin.readline())  # hangs mid-answer until the app sends the CLI's own interrupt
            note(got=stop)
            say({"type": "control_response", "response": {"subtype": "success", "request_id": stop["request_id"]}})
            say({"type": "result", "subtype": "error_during_execution", "is_error": True, "session_id": session})
            break
        say(out)
    say({"type": "something_new_from_a_later_claude", "session_id": session})  # unknown types are ignored
