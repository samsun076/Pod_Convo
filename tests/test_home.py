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
