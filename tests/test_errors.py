"""Errors (spec §12): app-wide problems show as a banner; every case reads the same way."""

import json

import httpx
import pytest
from conftest import video
from test_line import FakeStep, add, status, wait_for

GB = 1_000_000_000


@pytest.fixture
def ran() -> list:
    return []


@pytest.fixture
def steps(ran):
    return [FakeStep("audio", ran), FakeStep("transcript", ran)]


def problems(client) -> list[dict]:
    return client.get("/api/problems").json()["problems"]


def test_a_nearly_full_mac_pauses_the_line_until_there_is_room_again(opened, mac, ran):
    _, client = opened
    mac.free = 1 * GB
    add(client, "1bR0gtecoHU")

    wait_for(lambda: problems(client) != [])
    [full] = problems(client)
    assert full["id"] == "disk_full"
    assert full["message"] == "Your Mac is almost full."
    assert full["advice"] == "Free up 2 GB and Pod_Convo carries on by itself."
    assert full["button"] == "Check again"
    assert ran == []  # nothing started
    assert status(client, "1bR0gtecoHU")["status"] == "in_line"

    mac.free = 5 * GB
    client.post("/api/problems/disk_full/fix")  # Check again
    wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "ready")
    assert problems(client) == []


def test_the_line_looks_again_by_itself_and_carries_on(start_server, monkeypatch, mac):
    monkeypatch.setenv("POD_CONVO_DISK_CHECK_SECONDS", "0.1")  # each minute, sped up
    mac.free = 1 * GB
    app, base = start_server()
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?code={app.state.codes.new()}")
        add(client, "1bR0gtecoHU")
        wait_for(lambda: [p["id"] for p in problems(client)] == ["disk_full"])

        mac.free = 3 * GB
        wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "ready")
        assert problems(client) == []


def test_while_a_summary_waits_for_sign_in_a_banner_says_so_until_signed_in(start_server, claude):
    claude.set(signed_out=True)
    app, base = start_server(steps=None)  # the real steps
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?code={app.state.codes.new()}")
        add(client, "1bR0gtecoHU")
        wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "waiting_ai")

        [signed_out] = problems(client)
        assert {k: signed_out[k] for k in ("id", "message", "advice", "button", "ai")} == {
            "id": "ai_signed_out", "message": "Claude is signed out.",
            "advice": "Summaries wait until you sign in, then carry on by themselves.", "button": "Sign in",
            "ai": "claude"}

        claude.set(answer="Not a Summary.")
        assert client.get("/api/claude/sign-in").json()["signed_in"] is True
        wait_for(lambda: status(client, "1bR0gtecoHU")["status"] != "waiting_ai")
        wait_for(lambda: problems(client) == [])


def test_an_episode_stopped_between_its_last_two_saves_finishes_on_the_next_start(start_server, episode_folder):
    """A quit just after "steps done" was saved, before "ready": the Episode isn't stuck working, and its audio goes."""
    folder = episode_folder / "All-In Podcast" / "2026-11-17 Databricks [1bR0gtecoHU]"
    folder.mkdir(parents=True)
    (folder / "audio.webm").write_bytes(b"opus audio")
    (folder / "episode.json").write_text(json.dumps({
        "id": "1bR0gtecoHU", "title": "Databricks", "show": "All-In Podcast", "duration": 60, "status": "working",
        "step": "speakers", "steps_done": ["audio", "transcript", "speakers", "names", "summary"],
        "transcript_done": True, "audio": "audio.webm", "added": "2026-12-10T10:00:00+00:00"}))

    app, base = start_server(steps=None)  # the real steps
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?code={app.state.codes.new()}")
        wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "ready")
    assert not (folder / "audio.webm").exists()
