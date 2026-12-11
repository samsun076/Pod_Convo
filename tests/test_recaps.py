"""Recaps, the context ring and Start fresh Chat (spec §8 Context, §9 Recap, Start fresh Chat)."""

import json
import time

from conftest import video
from test_chat import ID, answered, ask, chats, done, quick_idle, steps  # noqa: F401 (fixtures)
from test_line import add, settled, wait_for


def test_each_answer_says_how_full_the_chat_is_and_how_much_the_transcript_took(done, claude):
    _, client = done
    claude.set(used=[150_000, 180_000])

    chat = ask(client, "What do they talk about?").json()["chat"]
    answered(client)
    ask(client, "And then?", chat["id"])

    # the recorded `claude` says its room is 1,000,000 tokens; `start`: after the session's first answer (mostly
    # the Transcript)
    assert answered(client, count=2)["context"] == {"used": 180_000, "size": 1_000_000, "start": 150_000,
                                                    "fresh_at": 0.8}


def test_a_compacted_chat_says_so_under_the_answer(done, claude):
    _, client = done
    claude.set(compact=True)

    ask(client, "What do they talk about?")

    assert answered(client)["messages"][1]["compacted"] is True


def leave(client, chat):
    return client.post(f"/api/episodes/{ID}/chats/{chat}/leave")


def recapped(client, name):
    wait_for(lambda: any(c["name"] == name and c["recap"] for c in chats(client)))
    return next(c for c in chats(client) if c["name"] == name)


def test_leaving_a_chat_that_changed_gets_it_a_recap_written_by_the_ai(done, claude, episode_folder):
    _, client = done
    claude.set(answers=["Bees.", "We covered bees [00:00:02]."])  # the Chat's answer, then the Recap
    chat = answered(client) if ask(client, "What do they talk about?") else None

    assert leave(client, chat["id"]).status_code == 202

    assert recapped(client, "What do they talk about?")["recap"] == "We covered bees [00:00:02]."
    recap_run = claude.runs()[1]
    assert "Recap" in recap_run["prompt"]
    assert "What do they talk about?" in claude.got()[-1]["message"]["content"]  # it is given the Chat
    [saved] = episode_folder.glob("*/*/chats/*.json")
    assert json.loads(saved.read_text())["recap"] == "We covered bees [00:00:02]."
    assert "**Recap:** We covered bees [00:00:02]" in saved.with_suffix(".md").read_text()

    leave(client, chat["id"])  # nothing changed since: no new Recap
    time.sleep(0.3)
    assert len(claude.runs()) == 2


def test_other_chats_about_the_same_episode_see_its_recap_and_other_episodes_never_do(done, claude, ytdlp):
    _, client = done
    ytdlp.answers["secondvideo"] = video("secondvideo")
    add(client, "secondvideo")
    wait_for(lambda: settled(client, "secondvideo"))
    claude.forget()
    claude.set(answers=["Bees.", "We covered bees."])
    first = answered(client) if ask(client, "What do they talk about?") else None
    leave(client, first["id"])
    recapped(client, "What do they talk about?")

    ask(client, "What did we cover in the other chat?")
    answered(client)
    client.post("/api/episodes/secondvideo/chats", json={"text": "And here?"})
    wait_for(lambda: len(claude.runs()) == 4)

    same, other = claude.runs()[2]["prompt"], claude.runs()[3]["prompt"]
    assert "We covered bees." in same and "What do they talk about?" in same
    assert "We covered bees." not in other


def test_a_chat_already_talking_is_told_of_a_new_recap_in_its_next_question(done, claude):
    _, client = done
    claude.set(answers=["Bees.", "Wasps.", "We covered bees."])
    first = answered(client) if ask(client, "What do they talk about?") else None
    ask(client, "And the second one?")
    second = answered(client)
    leave(client, first["id"])
    recapped(client, "What do they talk about?")

    ask(client, "What did we cover in the other chat?", second["id"])
    wait_for(lambda: len([m for m in claude.got() if m.get("type") == "user"]) == 4)

    told = [m for m in claude.got() if m.get("type") == "user"][-1]["message"]["content"]
    assert "We covered bees." in told and told.endswith("What did we cover in the other chat?")


def test_if_resuming_fails_the_new_session_starts_from_the_chats_recap(quick_idle, done, claude):
    _, client = done
    claude.set(answers=["Bees.", {"resume_fails": True, "session": "s-2"}, "We covered bees."])
    chat = ask(client, "What do they talk about?").json()["chat"]
    answered(client)
    wait_for(lambda: any(entry.get("ended") for entry in claude.log()))  # its helper stopped, idle

    ask(client, "And then?", chat["id"])
    answered(client, count=2)

    # the resume failed (run 2), the Recap was written (run 3), then a new session started from it (run 4)
    assert "We covered bees." in claude.runs()[3]["prompt"]
    assert "--resume" not in claude.runs()[3]["started"]


def test_start_fresh_chat_continues_from_the_old_chats_recap_and_the_old_one_stays(done, claude, episode_folder):
    _, client = done
    claude.set(answers=["Bees.", "We covered bees."])
    old = answered(client) if ask(client, "What do they talk about?") else None

    started = client.post(f"/api/episodes/{ID}/chats", json={"text": "Go on.", "continued_from": old["id"]})

    fresh = started.json()["chat"]
    assert fresh["continued_from"] == {"id": old["id"], "name": "What do they talk about?"}
    answered(client)
    assert "We covered bees." in claude.runs()[-1]["prompt"]  # its AI starts from the old Chat's Recap
    assert "What do they talk about?" in claude.runs()[-1]["prompt"]
    ask(client, "One more thing?", old["id"])  # the old Chat is still usable
    wait_for(lambda: len(next(c for c in chats(client) if c["id"] == old["id"])["messages"]) == 4)
    md = next(p for p in episode_folder.glob("*/*/chats/*.md") if "Go on" in p.name).read_text()
    assert "**Continued from:** What do they talk about?" in md
