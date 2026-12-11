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


def test_two_chats_with_the_same_name_both_reach_the_ai(done, claude):
    _, client = done
    claude.set(answers=["Bees.", "We covered bees.", "Wasps.", "We covered wasps."])
    first = answered(client) if ask(client, "Same?") else None
    leave(client, first["id"])
    recapped(client, "Same?")
    second = answered(client) if ask(client, "Same?") else None
    leave(client, second["id"])
    wait_for(lambda: all(c["recap"] for c in chats(client)))

    ask(client, "What did we cover?")
    wait_for(lambda: len(claude.runs()) == 5)

    prompt = claude.runs()[4]["prompt"]
    assert "We covered bees." in prompt and "We covered wasps." in prompt


def test_leaving_again_while_the_recap_is_being_written_gets_a_new_one_with_the_latest_messages(done, claude):
    _, client = done
    claude.set(answers=["Bees.", {"answer": "We covered bees.", "seconds": 1}, "We covered bees, twice."])
    chat = answered(client) if ask(client, "What do they talk about?") else None
    leave(client, chat["id"])  # its Recap is being written (slowly)
    ask(client, "And then?", chat["id"])
    answered(client, count=2)
    leave(client, chat["id"])

    wait_for(lambda: chats(client)[0]["recap"] == "We covered bees, twice.")
    assert "And then?" in claude.got()[-1]["message"]["content"]


def test_continued_from_follows_a_rename_of_the_old_chat_and_says_when_it_was_deleted(done, claude, episode_folder):
    _, client = done
    claude.set(answers=["Bees.", "We covered bees."])
    old = answered(client) if ask(client, "What do they talk about?") else None
    fresh = client.post(f"/api/episodes/{ID}/chats", json={"text": "Go on.", "continued_from": old["id"]}).json()["chat"]
    answered(client)

    client.patch(f"/api/episodes/{ID}/chats/{old['id']}", json={"name": "Bees"})
    now = next(c for c in chats(client) if c["id"] == fresh["id"])
    assert now["continued_from"] == {"id": old["id"], "name": "Bees"}
    md = next(p for p in episode_folder.glob("*/*/chats/*.md") if "Go on" in p.name).read_text()
    assert "**Continued from:** Bees" in md

    client.delete(f"/api/episodes/{ID}/chats/{old['id']}")
    now = next(c for c in chats(client) if c["id"] == fresh["id"])
    assert now["continued_from"] == {"id": old["id"], "name": "Bees", "gone": True}


def test_start_fresh_chat_with_no_recap_gives_its_ai_the_old_chat_itself(done, claude):
    _, client = done
    claude.set(answers=["Bees, mostly.", {"error": "Overloaded"}, "Go on then."])  # the Recap fails
    old = answered(client) if ask(client, "What do they talk about?") else None

    client.post(f"/api/episodes/{ID}/chats", json={"text": "Go on.", "continued_from": old["id"]})
    answered(client)

    prompt = claude.runs()[-1]["prompt"]
    assert "What do they talk about?" in prompt and "Bees, mostly." in prompt


def test_a_question_does_not_wait_for_another_chat_that_is_still_answering_before_its_recap(done, claude):
    _, client = done
    claude.set(answers=[{"hold": True}, "Wasps."])  # Chat A answers on and on
    a = ask(client, "What do they talk about?").json()["chat"]
    wait_for(lambda: (chats(client)[0]["draft"] or {}).get("text") == "Bees.")
    leave(client, a["id"])  # its Recap waits for that answer

    b = client.post(f"/api/episodes/{ID}/chats", json={"text": "Who is the guest?"}).json()["chat"]

    wait_for(lambda: any(c["id"] == b["id"] and not c["answering"] for c in chats(client)), seconds=3)
    client.post(f"/api/episodes/{ID}/chats/{a['id']}/stop", json={"force": True})


def test_times_in_a_recap_are_checked_like_an_answer_s(done, claude, episode_folder):
    _, client = done
    claude.set(answers=["Bees.", "We covered bees [0:02] and wasps [00:09:00]."])  # 9:00 points at nothing
    chat = answered(client) if ask(client, "What do they talk about?") else None
    leave(client, chat["id"])

    assert recapped(client, "What do they talk about?")["recap"] == "We covered bees [00:00:02] and wasps."
    md = next(episode_folder.glob("*/*/chats/*.md")).read_text()
    assert f"bees [00:00:02](https://www.youtube.com/watch?v={ID}&t=2s) and wasps." in md
