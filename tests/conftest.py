import socket
import threading
import time

import httpx
import pytest
import uvicorn

from pod_convo.server import create_app

TOKEN = "test-token"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server():
    """A real Pod_Convo server on 127.0.0.1. Yields its base URL."""
    port = _free_port()
    app = create_app(token=TOKEN, port=port)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    while not srv.started:
        time.sleep(0.01)
    yield app, f"http://127.0.0.1:{port}"
    srv.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def opened(server):
    """A client that went through the opening URL, so it holds the token cookie."""
    app, base = server
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?token={TOKEN}")
        yield app, client
