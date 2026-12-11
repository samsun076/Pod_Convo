"""What the Hub reads: the Episode's YouTube info and its Transcript (also while it is being made)."""

import pytest
from test_line import add, status, wait_for


@pytest.fixture
def steps():
    return None  # the real steps


def test_the_hub_gets_the_free_youtube_info(opened):
    _, client = opened
    add(client, "1bR0gtecoHU")

    youtube = client.get("/api/episodes/1bR0gtecoHU").json()["youtube"]

    assert youtube == {
        "url": "https://www.youtube.com/watch?v=1bR0gtecoHU",
        "upload_date": "2026-11-17",
        "description": "Ali Ghodsi joins the besties.",
        "chapters": [{"start": 0.0, "title": "Intro"}],
    }


def test_the_hub_reads_the_finished_transcript_as_paragraphs_with_speaker_and_start(opened):
    _, client = opened
    add(client, "1bR0gtecoHU")
    wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "ready")

    transcript = client.get("/api/episodes/1bR0gtecoHU/transcript").json()

    assert transcript == {
        "done": True,
        "speakers": [{"id": "S1", "name": None, "role": None, "confirmed": False},
                     {"id": "S2", "name": None, "role": None, "confirmed": False}],
        "lines": [
            {"speaker": "S1", "start": 0.0, "end": 0.9, "text": "Welcome back."},
            {"speaker": "S2", "start": 2.5, "end": 3.5, "text": "Today we talk."},
        ],
    }


def test_before_any_words_the_transcript_is_empty_and_not_done(opened, speech):
    _, client = opened
    assert client.get("/api/episodes/nosuchvideo/transcript").status_code == 404
    speech.main.downloading = True  # stuck downloading the model: no words yet
    add(client, "1bR0gtecoHU")
    wait_for(lambda: status(client, "1bR0gtecoHU")["note"] is not None)

    assert client.get("/api/episodes/1bR0gtecoHU/transcript").json() == {"done": False, "speakers": [], "lines": []}


def test_the_transcript_fills_in_while_it_is_being_made(opened, speech):
    _, client = opened
    speech.main.held = True  # it hears the first stretch, then hangs
    add(client, "1bR0gtecoHU")
    wait_for(lambda: client.get("/api/episodes/1bR0gtecoHU/transcript").json()["lines"])

    transcript = client.get("/api/episodes/1bR0gtecoHU/transcript").json()

    assert transcript["done"] is False
    assert [(line["speaker"], line["start"], line["text"]) for line in transcript["lines"]] == [
        ("S1", 0.0, "Welcome back."),
    ]
