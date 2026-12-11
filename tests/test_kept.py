"""Kept answers (spec §9 Kept tab, §7 kept.json / .md): any Chat answer can be kept, with its question, its links
back to the moment and which Chat it came from. It stays even if its Chat's file is gone."""

import json
import shutil

from test_chat import ID, answered, ask, done, steps  # noqa: F401 (fixtures)
from test_time_links import ANSWER


def kept(client):
    return client.get(f"/api/episodes/{ID}/kept").json()["kept"]


def test_keeping_an_answer_writes_kept_json_and_md_and_it_stays_when_its_chat_is_gone(done, claude, episode_folder):
    _, client = done
    claude.set(answer=ANSWER)
    ask(client, "What do they say?")
    chat = answered(client)

    response = client.post(f"/api/episodes/{ID}/kept", json={"chat": chat["id"], "message": 1})

    assert response.status_code == 201
    entry = response.json()["kept"]
    assert entry["question"] == "What do they say?"
    assert entry["answer"] == "They say hello [00:00:00] and then talk [00:00:02]. Bees."
    assert entry["chat"] == chat["id"] and entry["chat_name"] == "What do they say?"
    assert [link["time"] for link in entry["links"]] == [0.0, 2.5]
    [folder] = episode_folder.glob("*/*/")
    [saved] = json.loads((folder / "kept.json").read_text())["kept"]
    assert saved["id"] == entry["id"]
    assert saved["links"][1] == {"time": 2.5, "speaker_id": "S2", "quote": "Today we talk."}  # the id, so a rename shows
    md = (folder / "kept.md").read_text()
    assert "What do they say?" in md
    assert f"[00:00:02](https://www.youtube.com/watch?v={ID}&t=2s)" in md
    assert "from “What do they say?”" in md

    shutil.rmtree(folder / "chats")  # say the Chat was deleted
    assert kept(client) == [entry]


def test_an_answer_is_kept_once_and_can_be_let_go(done, claude, episode_folder):
    _, client = done
    ask(client, "What do they talk about?")
    chat = answered(client)
    first = client.post(f"/api/episodes/{ID}/kept", json={"chat": chat["id"], "message": 1}).json()["kept"]

    again = client.post(f"/api/episodes/{ID}/kept", json={"chat": chat["id"], "message": 1})
    assert again.status_code == 200 and again.json()["kept"] == first
    assert len(kept(client)) == 1

    assert client.delete(f"/api/episodes/{ID}/kept/{first['id']}").status_code == 200
    assert kept(client) == []
    [folder] = episode_folder.glob("*/*/")
    assert "What do they talk about?" not in (folder / "kept.md").read_text()


def test_only_an_answer_can_be_kept(done, claude):
    _, client = done
    ask(client, "What do they talk about?")
    chat = answered(client)

    assert client.post(f"/api/episodes/{ID}/kept", json={"chat": chat["id"], "message": 0}).status_code == 422
    assert client.post(f"/api/episodes/{ID}/kept", json={"chat": "nope", "message": 1}).status_code == 404


def test_a_renamed_speaker_shows_with_the_new_name_in_answers_and_kept_answers(done, claude, episode_folder):
    _, client = done
    claude.set(answer=ANSWER)
    ask(client, "What do they say?")
    chat = answered(client)
    client.post(f"/api/episodes/{ID}/kept", json={"chat": chat["id"], "message": 1})

    [transcript] = episode_folder.glob("*/*/transcript.json")
    renamed = json.loads(transcript.read_text())
    renamed["speakers"][1]["name"] = "Ali"  # a rename changes one spot: the Speaker list (spec §7)
    transcript.write_text(json.dumps(renamed))

    [entry] = kept(client)
    assert [link["speaker"] for link in entry["links"]] == ["Speaker 1", "Ali"]
    assert [m["speaker"] for m in entry["moments"]] == ["Ali", "Speaker 1"]
    answer = client.get(f"/api/episodes/{ID}/chats").json()["chats"][0]["messages"][1]
    assert [link["speaker"] for link in answer["links"]] == ["Speaker 1", "Ali"]
