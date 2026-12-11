"""`pod-convo`: start the local server and print the opening URL."""

import os
import secrets
import socket
import sys
from pathlib import Path

import uvicorn

from pod_convo import settings
from pod_convo.server import create_app

HOST = "127.0.0.1"
PORT = 47474  # one fixed port; POD_CONVO_PORT overrides it for development only


def main() -> None:
    port = int(os.environ.get("POD_CONVO_PORT", PORT))
    # Development and testing only: use another settings folder instead of the real one.
    settings_dir = Path(os.environ.get("POD_CONVO_SETTINGS_DIR", settings.DEFAULT_DIR))
    with socket.socket() as probe:
        if probe.connect_ex((HOST, port)) == 0:
            sys.exit(f"Port {port} is already in use. Is Pod_Convo already running?")
    token = secrets.token_urlsafe(32)
    print(f"Pod_Convo is running. Open: http://{HOST}:{port}/open?token={token}", flush=True)
    uvicorn.run(
        create_app(token=token, port=port, settings_dir=settings_dir),
        host=HOST,
        port=port,
        access_log=False,  # the opening URL carries the token; keep it out of logs
        log_level="warning",
        timeout_graceful_shutdown=2,
    )
