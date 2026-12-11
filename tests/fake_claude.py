"""Stands in for the user's `claude` (an AI CLI, the outer edge). Run as a program by the app.

It speaks stream-json like the real one: for each user message on stdin it replays `claude_stream.jsonl`, a real
answer recorded from `claude` 2.1 (so a change in the real protocol shows up when the recording is redone).
The other replies (startup, signed out, usage limit, a failed resume) are copied from the real `claude` 2.1 too.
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


def answer_control(message: dict) -> None:
    """A control request: `initialize` gets the startup reply (who is signed in); anything else just "ok"."""
    reply = {}
    if message["request"].get("subtype") == "initialize":
        account = ({"tokenSource": "none", "apiProvider": "firstParty"} if scenario.get("signed_out")
                   else {"email": "you@example.com", "subscriptionType": "max", "apiProvider": "firstParty"})
        reply = {"commands": [], "models": [], "account": account, "pid": os.getpid()}
    say({"type": "control_response",
         "response": {"subtype": "success", "request_id": message["request_id"], "response": reply}})


args = sys.argv[1:]
prompt_file = args[args.index("--append-system-prompt-file") + 1] if "--append-system-prompt-file" in args else None
env = {k: v for k, v in os.environ.items() if k.endswith("_API_KEY") or k.startswith("CLAUDE_CODE_")}
note(started=args, env=env, cwd=os.getcwd(), prompt=Path(prompt_file).read_text() if prompt_file else None)
session = args[args.index("--resume") + 1] if "--resume" in args else scenario.get("session", "s-1")
answer = scenario.get("answer", "Bees.")
if scenario.get("answers"):  # one answer per run, in order (the last one again after that); a dict is a scenario
    runs = sum(1 for line in Path(f"{me}.log").read_text().splitlines() if '"started"' in line)
    answer = scenario["answers"][min(runs, len(scenario["answers"])) - 1]
    if isinstance(answer, dict):
        scenario, answer = scenario | answer, answer.get("answer", "Bees.")

if "--resume" in args and scenario.get("resume_fails"):  # the session is gone: the real one says so and exits
    sys.stderr.write(f"No conversation found with session ID: {session}\n")
    say({"type": "result", "subtype": "error_during_execution", "is_error": True, "num_turns": 0,
         "session_id": session, "errors": [f"No conversation found with session ID: {session}"]})
    sys.exit(1)

answered = 0  # questions answered in this run
for line in sys.stdin:
    message = json.loads(line)
    note(got=message)
    if message.get("type") == "control_request":
        answer_control(message)
        continue
    if message.get("type") != "user":
        continue
    time.sleep(scenario.get("seconds", 0))  # a slow answer
    if scenario.get("crash"):  # it dies mid-answer
        sys.stderr.write("Segmentation fault: 11\n")
        sys.exit(139)
    if scenario.get("error"):
        say({"type": "result", "subtype": "success", "is_error": True, "result": scenario["error"], "session_id": session})
        continue
    if scenario.get("signed_out"):
        said = "Not logged in · Please run /login"
        say({"type": "assistant", "message": {"model": "<synthetic>", "role": "assistant", "type": "message",
             "content": [{"type": "text", "text": said}]}, "session_id": session,
             "error": "authentication_failed", "is_api_error_message": True})
        say({"type": "result", "subtype": "success", "is_error": True, "result": said, "session_id": session,
             "terminal_reason": "api_error"})
        continue
    if scenario.get("usage_limit"):
        resets = scenario["usage_limit"]
        say({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": resets,
             "rateLimitType": "five_hour"}, "session_id": session})
        said = "You've hit your limit · resets 4pm"
        say({"type": "assistant", "message": {"model": "<synthetic>", "role": "assistant", "type": "message",
             "content": [{"type": "text", "text": said}]}, "session_id": session,
             "error": "rate_limit", "is_api_error_message": True})
        say({"type": "result", "subtype": "success", "is_error": True, "result": said, "session_id": session})
        continue
    if scenario.get("compact"):  # the CLI compacted the session before answering (as the real one says it)
        say({"type": "system", "subtype": "compact_boundary", "session_id": session,
             "compact_metadata": {"trigger": "auto", "pre_tokens": 190_000}})
    for recorded_message in recorded:
        out = json.loads(json.dumps(recorded_message).replace("Bees.", json.dumps(answer)[1:-1]))
        if "session_id" in out:
            out["session_id"] = session
        if out["type"] == "result" and scenario.get("used"):  # how full the session is after this answer (a list:
            used = scenario["used"]                              # one per answer in this run)
            used = used[min(answered, len(used) - 1)] if isinstance(used, list) else used
            out["usage"]["iterations"][-1] |= {"input_tokens": used - 6, "cache_read_input_tokens": 0,
                                               "cache_creation_input_tokens": 0, "output_tokens": 6}
        if (scenario.get("hold") or scenario.get("stuck")) and out["type"] == "assistant":
            # hangs mid-answer until the app sends the CLI's own interrupt; `stuck` ignores even that
            while True:
                line = sys.stdin.readline()
                if not line:  # input closed while stuck: stays stuck until killed
                    time.sleep(60)
                    continue
                stop = json.loads(line)
                note(got=stop)
                if not scenario.get("stuck") and stop.get("request", {}).get("subtype") == "interrupt":
                    break
            say({"type": "control_response", "response": {"subtype": "success", "request_id": stop["request_id"]}})
            say({"type": "result", "subtype": "error_during_execution", "is_error": True, "session_id": session})
            break
        say(out)
    say({"type": "something_new_from_a_later_claude", "session_id": session})  # unknown types are ignored
    answered += 1

note(ended=True)  # stdin closed: the app let it go
