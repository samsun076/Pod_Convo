"""Chat: ask the user's own `claude` about an Episode, grounded in its Transcript (spec §8, §9 Chat, §7 chats/)."""

import json

import httpx
import pytest
from conftest import TOKEN
from test_line import add, status, wait_for

from pod_convo.server import COOKIE

ID = "1bR0gtecoHU"


@pytest.fixture
def steps():
    return None  # the real steps (with fake engines), so the Transcript gets done


@pytest.fixture
def done(opened):
    """An Episode whose Transcript is done: "Welcome back." (Speaker 1 at 0 s), "Today we talk." (Speaker 2 at 2.5 s)."""
    app, client = opened
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    return app, client


def ask(client, text, chat=None):
    if chat is None:
        return client.post(f"/api/episodes/{ID}/chats", json={"text": text})
    return client.post(f"/api/episodes/{ID}/chats/{chat}/messages", json={"text": text})


def chats(client):
    return client.get(f"/api/episodes/{ID}/chats").json()["chats"]


def answered(client, count=1):
    """Wait until the newest Chat has `count` answers, then return it."""
    wait_for(lambda: chats(client) and not chats(client)[0]["answering"]
             and sum(m["role"] == "ai" for m in chats(client)[0]["messages"]) >= count)
    return chats(client)[0]


def test_a_question_gets_a_streamed_answer_from_claude_and_the_chat_is_named_after_it(done):
    app, client = done
    seen = []
    app.state.events.publish = lambda kind, data, publish=app.state.events.publish: (seen.append((kind, data)),
                                                                                     publish(kind, data))

    started = ask(client, "What do they talk about?")

    assert started.status_code == 201
    chat = started.json()["chat"]
    assert chat["name"] == "What do they talk about?"
    assert chat["ai"] == "claude"
    assert chat["messages"][0]["role"] == "user" and chat["messages"][0]["text"] == "What do they talk about?"
    chat = answered(client)
    assert [(m["role"], m["text"]) for m in chat["messages"]] == [("user", "What do they talk about?"), ("ai", "Bees.")]
    drafts = [data for kind, data in seen if kind == "chat_draft"]
    assert {"episode": ID, "chat": chat["id"], "status": "Writing…", "text": "Bees."} in drafts


def test_claude_runs_in_a_clean_room_with_no_tools_and_no_api_keys(done, claude, monkeypatch):
    app, client = done
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-pass")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-pass")
    monkeypatch.setenv("CODEX_API_KEY", "should-not-pass")

    ask(client, "What do they talk about?")
    answered(client)

    [run] = claude.runs()
    args = run["started"]
    for flag, value in [("--input-format", "stream-json"), ("--output-format", "stream-json"), ("--tools", ""),
                        ("--setting-sources", "")]:
        assert args[args.index(flag) + 1] == value
    assert "--strict-mcp-config" in args
    assert not {"ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CODEX_API_KEY"} & run["env"].keys()
    assert run["env"]["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] == "1"


def test_the_whole_transcript_with_speaker_names_and_times_goes_in_the_system_prompt(done, claude):
    _, client = done

    ask(client, "What do they talk about?")
    answered(client)

    prompt = claude.runs()[0]["prompt"]
    assert "Databricks CEO: AGI Is Already Here" in prompt
    assert "[00:00:00] Speaker 1: Welcome back.\n[00:00:02] Speaker 2: Today we talk." in prompt


def test_chat_is_locked_until_the_transcript_is_done(opened, speech):
    _, client = opened
    speech.main.held = True  # still making the Transcript
    add(client, ID)
    wait_for(lambda: status(client, ID)["step"] == "transcript")

    assert ask(client, "What do they talk about?").status_code == 409
    assert chats(client) == []


def test_a_chat_is_saved_in_the_episode_folder_and_is_still_there_after_a_restart(done, start_server, claude,
                                                                                  episode_folder):
    app, client = done
    ask(client, "What do they talk about?")
    chat = answered(client)

    [json_file] = episode_folder.glob("*/*/chats/*.json")
    assert json_file.name.endswith(" What do they talk about-.json")
    assert json.loads(json_file.read_text())["messages"][1]["text"] == "Bees."
    assert "**You:** What do they talk about?" in json_file.with_suffix(".md").read_text()

    start_server.stop()
    _, base = start_server()
    with httpx.Client(base_url=base, cookies={COOKIE: TOKEN}) as again:
        assert [c["id"] for c in chats(again)] == [chat["id"]]
        assert chats(again)[0]["messages"] == chat["messages"]
        ask(again, "And then?", chat["id"])
        answered(again, count=2)

    assert claude.runs()[-1]["started"][-2:] == ["--resume", "s-1"]  # the Chat's own Claude session, resumed


def test_follow_up_questions_go_to_the_same_helper(done, claude):
    _, client = done
    chat = ask(client, "What do they talk about?").json()["chat"]
    answered(client)

    assert ask(client, "And then?", chat["id"]).status_code == 202
    answered(client, count=2)

    assert len(claude.runs()) == 1
    assert [m["message"]["content"] for m in claude.got() if m["type"] == "user"] == ["What do they talk about?",
                                                                                       "And then?"]


def test_a_follow_up_asked_while_claude_is_answering_waits_its_turn(done, claude):
    _, client = done
    claude.set(seconds=0.5)  # a slow answer
    chat = ask(client, "What do they talk about?").json()["chat"]

    queued = ask(client, "And then?", chat["id"]).json()["chat"]

    assert queued["queued"] == ["And then?"]
    assert [m["text"] for m in queued["messages"]] == ["What do they talk about?"]
    chat = answered(client, count=2)
    assert [(m["role"], m["text"]) for m in chat["messages"]] == [
        ("user", "What do they talk about?"), ("ai", "Bees."), ("user", "And then?"), ("ai", "Bees.")]
    assert chat["queued"] == []


def test_stop_cuts_the_answer_short_with_the_cli_s_own_interrupt(done, claude):
    _, client = done
    claude.set(hold=True)  # it writes "Bees." and then hangs until interrupted
    chat = ask(client, "What do they talk about?").json()["chat"]
    wait_for(lambda: (chats(client)[0]["draft"] or {}).get("text") == "Bees.")

    assert client.post(f"/api/episodes/{ID}/chats/{chat['id']}/stop").status_code == 200

    answer = answered(client)["messages"][1]
    assert answer["text"] == "Bees." and answer["stopped"] is True
    assert claude.got()[-1]["request"] == {"subtype": "interrupt"}


def test_when_claude_cannot_answer_the_chat_says_so(done, claude):
    _, client = done
    claude.set(error="Not logged in · Please run /login")

    ask(client, "What do they talk about?")

    error = answered(client)["messages"][1]["error"]
    assert error["message"] == "Claude couldn't answer."
    assert error["details"] == "Not logged in · Please run /login"
