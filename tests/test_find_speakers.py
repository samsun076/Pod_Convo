"""Find who is speaking: step 3 of the line, through the speaker-labels slot (a fake helper)."""

import json

import httpx
import pytest
from conftest import TOKEN
from test_line import add, episode_json, settled, status, wait_for
from test_make_transcript import episode_dir

from pod_convo.server import COOKIE


@pytest.fixture
def steps():
    return None  # the real steps


def transcript(client, id):
    return client.get(f"/api/episodes/{id}/transcript").json()


def test_the_transcript_gets_its_speakers_and_is_done_and_the_audio_is_deleted(opened, speakers, episode_folder):
    _, client = opened
    add(client, "1bR0gtecoHU")

    wait_for(lambda: settled(client, "1bR0gtecoHU"))
    folder = episode_dir(episode_folder, "1bR0gtecoHU")
    assert speakers.main.heard == [folder / "audio.webm"]
    assert not (folder / "audio.webm").exists()
    made = transcript(client, "1bR0gtecoHU")
    assert made["done"] is True
    assert [(line["speaker"], line["text"]) for line in made["lines"]] == [("S1", "Welcome back."), ("S2", "Today we talk.")]
    assert [s["id"] for s in made["speakers"]] == ["S1", "S2"]
    saved = json.loads((folder / "transcript.json").read_text())
    assert saved["speakers"][1] == {"id": "S2", "name": None, "role": None, "confirmed": False}
    assert "**Speaker 2** [00:00:02]" in (folder / "transcript.md").read_text()
    assert json.loads((folder / "raw" / "speaker-labels.json").read_text()) == speakers.main.labels
    episode = episode_json(episode_folder, "1bR0gtecoHU")
    assert episode["steps_done"] == ["audio", "transcript", "speakers", "names"]  # names: test_speaker_names.py
    assert episode["models"]["speaker_labels"] == "nemotron-offline"
    assert status(client, "1bR0gtecoHU")["can_cancel"] is False


def test_the_transcript_is_not_done_and_can_be_cancelled_while_speakers_are_being_found(opened, speakers):
    _, client = opened
    speakers.main.held = True
    add(client, "1bR0gtecoHU")

    wait_for(lambda: status(client, "1bR0gtecoHU")["step"] == "speakers")
    assert transcript(client, "1bR0gtecoHU")["done"] is False
    assert status(client, "1bR0gtecoHU")["can_cancel"] is True


def test_the_backup_model_finds_the_speakers_silently_when_the_main_one_fails(opened, speakers, claude,
                                                                             episode_folder):
    from test_summary import EVERY_JOB

    _, client = opened
    claude.set(answer=EVERY_JOB)
    speakers.main.error = "Nemotron 3 crashed"
    add(client, "1bR0gtecoHU")

    wait_for(lambda: settled(client, "1bR0gtecoHU"))
    assert len(speakers.fallback.heard) == 1
    assert status(client, "1bR0gtecoHU")["error"] is None
    assert episode_json(episode_folder, "1bR0gtecoHU")["models"]["speaker_labels"] == "community-1-offline"


def test_when_both_fail_the_card_turns_red_and_the_audio_is_kept_for_retry(opened, speakers, episode_folder):
    _, client = opened
    speakers.main.error = "Nemotron 3 crashed"
    speakers.fallback.error = "out of memory"
    add(client, "1bR0gtecoHU")

    wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "failed")
    card = status(client, "1bR0gtecoHU")
    assert card["step"] == "speakers"
    assert card["error"]["message"] == "Pod_Convo couldn't find who is speaking."
    assert "Nemotron 3 crashed" in card["error"]["details"] and "out of memory" in card["error"]["details"]
    assert (episode_dir(episode_folder, "1bR0gtecoHU") / "audio.webm").exists()


def test_if_the_audio_is_gone_when_the_step_resumes_it_is_downloaded_again(start_server, speakers, ytdlp,
                                                                           episode_folder):
    speakers.main.held = True
    _, base = start_server()
    with httpx.Client(base_url=base) as client:
        client.cookies.set(COOKIE, TOKEN)
        add(client, "1bR0gtecoHU")
        wait_for(lambda: status(client, "1bR0gtecoHU")["step"] == "speakers")
    start_server.stop()  # the app quit mid-step…
    (episode_dir(episode_folder, "1bR0gtecoHU") / "audio.webm").unlink()  # …after the audio was already gone

    speakers.main.held = False
    start_server()

    wait_for(lambda: episode_json(episode_folder, "1bR0gtecoHU")["status"] in ("ready", "failed"))
    assert ytdlp.downloaded == ["1bR0gtecoHU", "1bR0gtecoHU"]
    assert episode_json(episode_folder, "1bR0gtecoHU")["transcript_done"] is True
    assert not (episode_dir(episode_folder, "1bR0gtecoHU") / "audio.webm").exists()
