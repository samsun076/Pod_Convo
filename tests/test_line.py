"""The line: Episodes are processed one at a time, in paste order, and survive a restart."""

import json
import time

import httpx
import pytest
from conftest import TOKEN, video

from pod_convo.line import Step
from pod_convo.server import COOKIE


def wait_for(check, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("waited too long")


class FakeStep(Step):
    """A step that only notes what it ran. `hold` makes it hang until stopped."""

    def __init__(self, id: str, ran: list, hold: set | None = None) -> None:
        self.id, self.ran, self.hold = id, ran, hold if hold is not None else set()

    def run(self, job) -> None:
        self.ran.append((job.episode["id"], self.id))
        job.progress(50)
        if job.episode["id"] in self.hold:
            job.cancelled.wait(10)
            job.stop_if_cancelled()
        if self.id == "transcript":
            job.episode["transcript_done"] = True  # from here on, Cancel is no longer offered


@pytest.fixture
def ran() -> list:
    return []


@pytest.fixture
def held() -> set:
    return set()


@pytest.fixture
def steps(ran, held):
    return [FakeStep("audio", ran), FakeStep("transcript", ran, held)]


def add(client, id):
    return client.post("/api/episodes", json={"link": f"https://youtu.be/{id}"})


def status(client, id):
    return client.get(f"/api/episodes/{id}").json()["episode"]


def settled(client, id):
    """The line is done with the Episode for now: ready, failed or waiting for an AI. (With the real steps and the
    fake `claude`'s default answer, the Summary fails: it isn't a Summary.)"""
    return status(client, id)["status"] in ("ready", "failed", "waiting_ai")


def episode_json(episode_folder, id):
    [path] = [p for p in episode_folder.glob("*/*/episode.json") if f"[{id}]" in p.parent.name]
    return json.loads(path.read_text())


def test_episodes_run_one_at_a_time_in_paste_order(opened, ytdlp, ran, held, episode_folder):
    _, client = opened
    ytdlp.answers["secondvideo"] = video("secondvideo")
    held.add("1bR0gtecoHU")  # the first one hangs in its second step…
    add(client, "1bR0gtecoHU")
    add(client, "secondvideo")

    wait_for(lambda: ("1bR0gtecoHU", "transcript") in ran)
    time.sleep(0.2)
    assert ran == [("1bR0gtecoHU", "audio"), ("1bR0gtecoHU", "transcript")]  # …so the second one waits
    assert status(client, "1bR0gtecoHU")["status"] == "working"
    assert status(client, "secondvideo")["status"] == "in_line"
    assert episode_json(episode_folder, "1bR0gtecoHU")["steps_done"] == ["audio"]


def test_after_a_restart_an_episode_resumes_from_its_last_finished_step(start_server, ran, held, episode_folder):
    held.add("1bR0gtecoHU")
    _, base = start_server()
    with httpx.Client(base_url=base) as client:
        client.cookies.set(COOKIE, TOKEN)
        add(client, "1bR0gtecoHU")
        wait_for(lambda: ("1bR0gtecoHU", "transcript") in ran)
    start_server.stop()  # mid-step
    assert episode_json(episode_folder, "1bR0gtecoHU")["status"] == "working"

    held.clear()
    ran.clear()
    start_server()

    wait_for(lambda: episode_json(episode_folder, "1bR0gtecoHU")["status"] == "ready")
    assert ran == [("1bR0gtecoHU", "transcript")]
    assert episode_json(episode_folder, "1bR0gtecoHU")["steps_done"] == ["audio", "transcript"]


def test_cancel_stops_the_work_and_moves_the_folder_to_the_trash(opened, ytdlp, ran, held, mac):
    _, client = opened
    ytdlp.answers["secondvideo"] = video("secondvideo")
    held.add("1bR0gtecoHU")
    add(client, "1bR0gtecoHU")
    add(client, "secondvideo")
    wait_for(lambda: ("1bR0gtecoHU", "transcript") in ran)

    assert client.post("/api/episodes/1bR0gtecoHU/cancel").status_code == 200  # the one working

    assert [p.name for p in mac.trash_dir.iterdir()] == ["2026-11-17 Databricks CEO - AGI Is Already Here [1bR0gtecoHU]"]
    assert client.get("/api/episodes/1bR0gtecoHU").status_code == 404
    wait_for(lambda: status(client, "secondvideo")["status"] == "ready")  # the line moved on

    assert status(client, "secondvideo")["can_cancel"] is False
    assert client.post("/api/episodes/secondvideo/cancel").status_code == 409  # its Transcript is done


def test_an_episode_waiting_in_line_can_be_cancelled_too(opened, ytdlp, held, mac):
    _, client = opened
    ytdlp.answers["secondvideo"] = video("secondvideo")
    held.add("1bR0gtecoHU")
    add(client, "1bR0gtecoHU")
    add(client, "secondvideo")

    assert client.post("/api/episodes/secondvideo/cancel").status_code == 200
    assert [p.name.endswith("[secondvideo]") for p in mac.trash_dir.iterdir()] == [True]
    assert status(client, "1bR0gtecoHU")["status"] == "working"


def test_a_link_can_be_pasted_again_after_a_slow_cancel_left_a_folder_with_no_episode_json(
        opened, ytdlp, held, mac, episode_folder):
    """A step still writing after its Episode went to the Trash (a Cancel that took too long) can leave the folder
    holding only a temp file. That folder isn't an Episode, so pasting the link again still works."""
    _, client = opened
    add(client, "1bR0gtecoHU")
    [folder] = [path.parent for path in episode_folder.glob("*/*/episode.json")]
    assert client.post("/api/episodes/1bR0gtecoHU/cancel").status_code == 200
    folder.mkdir()
    (folder / ".transcript.json.tmp").write_text("{")  # the late write

    again = add(client, "1bR0gtecoHU")

    assert again.status_code == 201, again.text
    assert status(client, "1bR0gtecoHU")["title"] == "Databricks CEO: AGI Is Already Here"


def test_the_mac_is_kept_awake_only_while_something_is_working(opened, ran, held, mac):
    _, client = opened
    held.add("1bR0gtecoHU")
    assert mac.awake is False
    add(client, "1bR0gtecoHU")
    wait_for(lambda: ("1bR0gtecoHU", "transcript") in ran)
    assert mac.awake is True

    client.post("/api/episodes/1bR0gtecoHU/cancel")
    assert mac.awake is False
