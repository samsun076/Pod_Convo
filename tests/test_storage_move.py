"""Writes made while the Episode folder moves to another disk (Settings › Storage) wait for the move, then land in
the new copy: none goes into the old copy, which is deleted."""

import time

import httpx
import pytest
from test_chat import done, steps  # noqa: F401 (fixtures)
from test_line import wait_for
from test_settings import to_another_disk


@pytest.fixture
def slow_move(monkeypatch):
    """A move to another disk that waits after copying each Episode folder, before the old copies are removed, until
    `go` is set. `copied` is set when it gets there."""
    import shutil
    import threading
    copied, go = threading.Event(), threading.Event()

    def slow_copy(src, dst, *more, copy=shutil.copytree):
        copy(src, dst, *more)
        if not more:  # the Episode folder itself, not a folder inside it
            copied.set()
            go.wait(5)

    to_another_disk(monkeypatch)
    monkeypatch.setattr("pod_convo.library.shutil.copytree", slow_copy)
    yield copied, go
    go.set()


def in_background(call):
    import threading
    got = []
    thread = threading.Thread(target=lambda: got.append(call()), daemon=True)
    thread.start()
    return thread, got


def test_a_speaker_rename_made_while_the_episodes_move_to_another_disk_is_kept(done, slow_move, tmp_path):
    from test_chat import ID
    app, client = done
    copied, go = slow_move
    other = httpx.Client(base_url=str(client.base_url), cookies=client.cookies)  # a second window
    moving, moved = in_background(lambda: client.post("/api/settings/episode-folder",
                                                      json={"folder": str(tmp_path / "Elsewhere")}))
    copied.wait(5)

    renaming, renamed = in_background(lambda: other.post(f"/api/episodes/{ID}/speakers",
                                                         json={"names": {"S1": "Ali Ghodsi"}}))
    time.sleep(0.3)
    go.set()
    moving.join(5)
    renaming.join(5)

    assert moved[0].status_code == 200 and renamed[0].status_code == 200
    speakers = client.get(f"/api/episodes/{ID}/transcript").json()["speakers"]
    assert next(s["name"] for s in speakers if s["id"] == "S1") == "Ali Ghodsi"


def test_a_recap_written_while_the_episodes_move_to_another_disk_is_kept(done, claude, slow_move, tmp_path):
    from test_chat import ID, answered, ask, chats
    _, client = done
    copied, go = slow_move
    chat = answered(client) if ask(client, "What do they talk about?") else None
    claude.set(answer="We covered bees.", seconds=0.5)  # the Recap comes in while the old copy is still there

    client.post(f"/api/episodes/{ID}/chats/{chat['id']}/leave")
    moving, moved = in_background(lambda: client.post("/api/settings/episode-folder",
                                                      json={"folder": str(tmp_path / "Elsewhere")}))
    copied.wait(5)
    time.sleep(1)
    go.set()
    moving.join(5)

    assert moved[0].status_code == 200
    wait_for(lambda: chats(client)[0]["recap"] == "We covered bees.")
