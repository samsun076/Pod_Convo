"""What Home needs from an Episode's card: when it was added and last opened, its Show's link, and New."""

import time

import pytest
from conftest import video

from pod_convo.line import Step


def wait_for(check, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("waited too long")


class Quick(Step):
    """One step that finishes at once, so a pasted Episode is soon ready."""

    id = "audio"

    def run(self, job) -> None:
        pass


@pytest.fixture
def steps():
    return [Quick()]


def card(client, id="1bR0gtecoHU"):
    return client.get(f"/api/episodes/{id}").json()["episode"]


def test_a_card_says_when_it_was_added_and_last_opened(opened):
    _, client = opened
    client.post("/api/episodes", json={"link": "https://youtu.be/1bR0gtecoHU"})
    wait_for(lambda: card(client)["status"] == "ready")
    first = card(client)
    assert first["added"]
    assert first["opened"] is None
    assert first["show_url"] == "https://www.youtube.com/channel/UCESLZhusAkFfsNsApnjF_Cg"

    response = client.post("/api/episodes/1bR0gtecoHU/opened")
    assert response.status_code == 200
    assert response.json()["episode"]["opened"]
    assert card(client)["opened"] == response.json()["episode"]["opened"]
    assert client.post("/api/episodes/nosuchvideo/opened").status_code == 404


def test_new_means_it_finished_while_no_window_was_open_and_is_not_opened_yet(opened, ytdlp):
    _, client = opened
    client.post("/api/episodes", json={"link": "https://youtu.be/1bR0gtecoHU"})  # no window open
    wait_for(lambda: card(client)["status"] == "ready")
    assert card(client)["new"] is True
    client.post("/api/episodes/1bR0gtecoHU/opened")
    assert card(client)["new"] is False

    ytdlp.answers["secondvideo"] = video("secondvideo")
    with client.stream("GET", "/api/events") as window:
        lines = window.iter_lines()  # keep it: a dropped iterator closes the stream
        next(lines)  # the window is open
        client.post("/api/episodes", json={"link": "https://youtu.be/secondvideo"})
        wait_for(lambda: card(client, "secondvideo")["status"] == "ready")
    assert card(client, "secondvideo")["new"] is False


class Held(Step):
    """One step that waits until the test lets it finish."""

    id = "audio"

    def __init__(self) -> None:
        import threading
        self.go = threading.Event()

    def run(self, job) -> None:
        self.go.wait(5)


def test_opening_it_while_it_works_does_not_count_once_it_is_ready(start_server):
    held = Held()
    app, base = start_server(steps=[held])
    import httpx
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?code={app.state.codes.new()}")
        client.post("/api/episodes", json={"link": "https://youtu.be/1bR0gtecoHU"})
        wait_for(lambda: card(client)["status"] == "working")
        client.post("/api/episodes/1bR0gtecoHU/opened")  # "Open it now" on the first-Episode Home
        held.go.set()  # …then it finishes with no window open
        wait_for(lambda: card(client)["status"] == "ready")
        ready = card(client)
        assert ready["opened"] and ready["ready_at"] > ready["opened"]
        assert ready["new"] is True

        client.post("/api/episodes/1bR0gtecoHU/opened")  # opened since it was ready
        assert card(client)["new"] is False


class Summary(Step):
    """A Summary step: finishes at once the first time; a Rewrite waits until the test lets it go."""

    id = "summary"

    def __init__(self) -> None:
        import threading
        self.runs, self.go = 0, threading.Event()

    def run(self, job) -> None:
        self.runs += 1
        if self.runs > 1:
            self.go.wait(5)


def test_a_rewrite_of_an_episode_from_before_ready_at_still_says_it_was_ready(start_server, episode_folder):
    import json
    import httpx
    step = Summary()
    app, base = start_server(steps=[step])
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?code={app.state.codes.new()}")
        client.post("/api/episodes", json={"link": "https://youtu.be/1bR0gtecoHU"})
        wait_for(lambda: card(client)["status"] == "ready")
        [path] = episode_folder.glob("*/*/episode.json")
        older = json.loads(path.read_text())
        del older["ready_at"]  # made before Pod_Convo saved when it became ready
        path.write_text(json.dumps(older))

        assert client.post("/api/episodes/1bR0gtecoHU/summary/rewrite").status_code == 200
        rewriting = card(client)
        assert rewriting["status"] != "ready" and rewriting["ready_at"]  # so Home knows it isn't a first Episode
        step.go.set()
