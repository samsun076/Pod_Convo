"""Speaker names (spec §6.5): the AI guesses them after Find who is speaking; the user confirms, renames or merges."""

from pod_convo.names import question


def line(speaker, start, text):
    return {"speaker": speaker, "start": start, "end": start + 5, "text": text, "words": []}


def test_the_ai_is_given_the_youtube_title_description_and_channel_and_the_first_10_minutes():
    episode = {"title": "Paul Christiano on AI takeover", "show": "Dwarkesh Patel",
               "description": "Paul Christiano runs the US AI Safety Institute."}
    transcript = {"speakers": [{"id": "S1"}, {"id": "S2"}], "lines": [
        line("S1", 0.0, "Today I'm chatting with Paul."),
        line("S2", 65.0, "Thanks for having me."),
        line("S1", 599.0, "Last line inside ten minutes."),
        line("S2", 601.0, "Said after ten minutes."),
    ]}

    asked = question(episode, transcript)

    assert "Title: Paul Christiano on AI takeover" in asked
    assert "Channel: Dwarkesh Patel" in asked
    assert "Paul Christiano runs the US AI Safety Institute." in asked
    assert "[00:00:00] S1: Today I'm chatting with Paul.\n[00:01:05] S2: Thanks for having me." in asked
    assert "Last line inside ten minutes." in asked
    assert "Said after ten minutes." not in asked


# ── through the running app (fake YouTube, engines and `claude`) ──

import json  # noqa: E402

import pytest  # noqa: E402
from test_line import add, status, wait_for  # noqa: E402

ID = "1bR0gtecoHU"
GUESS = json.dumps({"speakers": [{"id": "S1", "name": "Ali Ghodsi", "role": "guest"},
                                 {"id": "S2", "name": None, "role": None}]})


@pytest.fixture
def steps():
    return None  # the real steps


def transcript(client):
    return client.get(f"/api/episodes/{ID}/transcript").json()


def the_folder(episode_folder):
    [folder] = episode_folder.glob("*/*/")
    return folder


def test_names_are_guessed_after_find_who_is_speaking_and_one_it_isnt_sure_of_stays_speaker_n(
        opened, claude, episode_folder):
    _, client = opened
    claude.set(answer=GUESS)
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "ready")

    assert transcript(client)["speakers"] == [
        {"id": "S1", "name": "Ali Ghodsi", "role": "guest", "confirmed": False},
        {"id": "S2", "name": None, "role": None, "confirmed": False},
    ]
    [asked] = [m["message"]["content"] for m in claude.got() if m["type"] == "user"]
    assert "Title: Databricks CEO: AGI Is Already Here" in asked and "S2: Today we talk." in asked
    md = (the_folder(episode_folder) / "transcript.md").read_text()
    assert "**Ali Ghodsi** [00:00:00]" in md and "**Speaker 2** [00:00:02]" in md


def name(client, names):
    return client.post(f"/api/episodes/{ID}/speakers", json={"names": names})


def test_with_no_ai_names_stay_speaker_1_and_2_and_edit_still_names_them(opened, claude, episode_folder):
    _, client = opened
    claude.set(signed_out=True)
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    assert [s["name"] for s in transcript(client)["speakers"]] == [None, None]

    response = name(client, {"S2": "Ali Ghodsi"})

    assert response.status_code == 200
    assert transcript(client)["speakers"][1] == {"id": "S2", "name": "Ali Ghodsi", "role": None, "confirmed": True}
    assert "**Ali Ghodsi** [00:00:02]" in (the_folder(episode_folder) / "transcript.md").read_text()


def test_two_speakers_given_the_same_name_merge_and_kept_answers_follow(opened, claude, episode_folder):
    from test_chat import answered, ask
    from test_time_links import ANSWER

    _, client = opened
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    claude.set(answer=ANSWER)  # cites both Speakers' lines
    ask(client, "What do they say?")
    chat = answered(client)
    client.post(f"/api/episodes/{ID}/kept", json={"chat": chat["id"], "message": 1})

    name(client, {"S1": "Ali Ghodsi", "S2": "ali ghodsi "})

    made = transcript(client)
    assert made["speakers"] == [{"id": "S1", "name": "Ali Ghodsi", "role": None, "confirmed": True}]
    assert [line["speaker"] for line in made["lines"]] == ["S1", "S1"]
    [kept] = client.get(f"/api/episodes/{ID}/kept").json()["kept"]
    assert [link["speaker"] for link in kept["links"]] == ["Ali Ghodsi", "Ali Ghodsi"]
    folder = the_folder(episode_folder)
    assert "**Ali Ghodsi** [00:00:00]" in (folder / "kept.md").read_text()
    assert "Speaker 2" not in (folder / "kept.md").read_text()
    assert (folder / "transcript.md").read_text().count("**Ali Ghodsi**") == 1  # one turn now


def test_an_open_chat_gets_a_new_name_from_its_next_message(opened, claude):
    from test_chat import answered, ask

    _, client = opened
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    claude.forget()
    chat = ask(client, "Who talks?").json()["chat"]
    answered(client)

    name(client, {"S2": "Ali Ghodsi"})
    ask(client, "And then?", chat["id"])
    answered(client, count=2)

    first, second = claude.runs()
    assert "Speaker 2: Today we talk." in first["prompt"]
    assert "Ali Ghodsi: Today we talk." in second["prompt"]
    assert second["started"][-2:] == ["--resume", "s-1"]  # the same Chat, carried on
