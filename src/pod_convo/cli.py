"""`pod-convo`: start the local server and print the opening URL.

`pod-convo open` is what the Pod_Convo launcher app runs; `pod-convo make-launcher` builds that app.
"""

import os
import signal
import socket
import sys
import threading
from pathlib import Path

import uvicorn

from pod_convo import launcher, settings
from pod_convo.instance import Instance
from pod_convo.server import create_app

HOST = "127.0.0.1"
PORT = 47474  # one fixed port; POD_CONVO_PORT overrides it for development only
IDLE_CHECK_SECONDS = 30


def main() -> None:
    port = int(os.environ.get("POD_CONVO_PORT", PORT))
    # Development and testing only: use another settings folder instead of the real one.
    settings_dir = Path(os.environ.get("POD_CONVO_SETTINGS_DIR", settings.DEFAULT_DIR))
    command = sys.argv[1:]
    if command == ["open"]:
        launcher.open_app(settings_dir, port)
    elif command == ["make-launcher"]:
        print(f"Made {launcher.make_launcher(Path(sys.argv[0]).absolute())}")
    elif not command:
        serve(settings_dir, port)
    else:
        sys.exit("Usage: pod-convo")


def serve(settings_dir: Path, port: int) -> None:
    instance = Instance(settings_dir)
    if not instance.claim():
        sys.exit("Pod_Convo is already running.")
    try:
        with socket.socket() as probe:
            if probe.connect_ex((HOST, port)) == 0:
                sys.exit(f"Port {port} is already in use by another program.")
        token = instance.token()
        print(f"Pod_Convo is running. Open: http://{HOST}:{port}/open?token={token}", flush=True)
        app = create_app(token=token, port=port, settings_dir=settings_dir)
        server = uvicorn.Server(uvicorn.Config(
            app,
            host=HOST,
            port=port,
            access_log=False,  # the opening URL carries the token; keep it out of logs
            log_level="warning",
            timeout_graceful_shutdown=2,
        ))

        def quit_when_idle() -> None:
            stop = threading.Event()
            while not stop.wait(IDLE_CHECK_SECONDS):
                if app.state.idle.should_quit():
                    server.should_exit = True
                    return

        threading.Thread(target=quit_when_idle, name="idle", daemon=True).start()
        instance.announce(port)
        # uvicorn re-sends a stop signal to itself once it has shut down; exit through `finally` instead.
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        server.run()
    finally:
        instance.release()
