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
from test_line import add, settled, status, wait_for  # noqa: E402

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

    wait_for(lambda: settled(client, ID))

    assert transcript(client)["speakers"] == [
        {"id": "S1", "name": "Ali Ghodsi", "role": "guest", "confirmed": False},
        {"id": "S2", "name": None, "role": None, "confirmed": False},
    ]
    asked = [m["message"]["content"] for m in claude.got() if m["type"] == "user"][0]  # then the Summary
    assert "Title: Databricks CEO: AGI Is Already Here" in asked and "S2: Today we talk." in asked
    md = (the_folder(episode_folder) / "transcript.md").read_text()
    assert "**Ali Ghodsi** [00:00:00]" in md and "**Speaker 2** [00:00:02]" in md



def test_the_ai_never_merges_speakers_by_giving_two_the_same_name(opened, claude):
    _, client = opened
    claude.set(answer=json.dumps({"speakers": [{"id": "S1", "name": "Ali Ghodsi", "role": "guest"},
                                               {"id": "S2", "name": "ali ghodsi", "role": "guest"}]}))
    add(client, ID)

    wait_for(lambda: settled(client, ID))

    made = transcript(client)
    assert [(s["id"], s["name"]) for s in made["speakers"]] == [("S1", "Ali Ghodsi"), ("S2", None)]
    assert [line["speaker"] for line in made["lines"]] == ["S1", "S2"]

def name(client, names):
    return client.post(f"/api/episodes/{ID}/speakers", json={"names": names})


def test_with_no_ai_names_wait_as_speaker_1_and_2_and_edit_still_names_them(opened, claude, episode_folder):
    _, client = opened
    claude.set(signed_out=True)
    add(client, ID)
    wait_for(lambda: settled(client, ID))
    assert (status(client, ID)["status"], status(client, ID)["step"]) == ("waiting_ai", "names")
    assert [s["name"] for s in transcript(client)["speakers"]] == [None, None]

    response = name(client, {"S2": "Ali Ghodsi"})

    assert response.status_code == 200
    assert transcript(client)["speakers"][1] == {"id": "S2", "name": "Ali Ghodsi", "role": None, "confirmed": True}
    assert "**Ali Ghodsi** [00:00:02]" in (the_folder(episode_folder) / "transcript.md").read_text()


def test_saving_edit_confirms_only_the_names_the_user_saw(opened, claude):
    _, client = opened
    claude.set(answer=GUESS)  # S1's guess lands while the user has Edit open on "Speaker 1", "Speaker 2"
    add(client, ID)
    wait_for(lambda: settled(client, ID))

    client.post(f"/api/episodes/{ID}/speakers", json={"names": {"S2": "Jason"}, "seen": {"S1": None, "S2": None}})

    assert [(s["name"], s["confirmed"]) for s in transcript(client)["speakers"]] == [
        ("Ali Ghodsi", False), ("Jason", True)]


def test_two_speakers_given_the_same_name_merge_and_kept_answers_follow(opened, claude, episode_folder):
    from test_chat import answered, ask
    from test_time_links import ANSWER

    _, client = opened
    add(client, ID)
    wait_for(lambda: settled(client, ID))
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


def test_an_existing_chat_is_told_of_new_names_at_the_start_of_its_next_message(opened, claude):
    """`claude --resume` keeps a session's first system prompt, so the change goes in the next message itself."""
    from test_chat import answered, ask

    _, client = opened
    add(client, ID)
    wait_for(lambda: settled(client, ID))
    claude.forget()
    chat = ask(client, "Who talks?").json()["chat"]
    answered(client)

    name(client, {"S2": "Ali Ghodsi"})
    ask(client, "And then?", chat["id"])
    answered(client, count=2)
    ask(client, "Anything else?", chat["id"])
    answered(client, count=3)

    first, second, third = [m["message"]["content"] for m in claude.got() if m["type"] == "user"]
    assert first == "Who talks?"
    assert second.startswith('(Speaker names changed: "Speaker 2" is now "Ali Ghodsi". ')
    assert second.endswith("\n\nAnd then?")
    assert third == "Anything else?"  # told once
    assert len(claude.runs()) == 1  # the same helper carries on
    [saved] = client.get(f"/api/episodes/{ID}/chats").json()["chats"]
    assert saved["messages"][2]["text"] == "And then?"  # the note is for the AI only


def test_a_chat_whose_first_answer_broke_is_still_told_of_new_names(opened, claude):
    from test_chat import answered, ask

    _, client = opened
    add(client, ID)
    wait_for(lambda: settled(client, ID))
    claude.forget()
    claude.set(error="Something went wrong")  # the session started, but the answer broke
    chat = ask(client, "Who talks?").json()["chat"]
    answered(client)
    claude.set()

    name(client, {"S2": "Ali Ghodsi"})
    ask(client, "And then?", chat["id"])
    answered(client, count=2)

    second = [m["message"]["content"] for m in claude.got() if m["type"] == "user"][1]
    assert second.startswith('(Speaker names changed: "Speaker 2" is now "Ali Ghodsi". ')
