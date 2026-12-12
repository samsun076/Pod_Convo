"""Chat: ask the user's own `claude` about an Episode, grounded in its Transcript (spec §8, §9 Chat, §7 chats/)."""

import json
import time
from datetime import datetime

import httpx
import pytest
from conftest import TOKEN
from test_line import add, settled, status, wait_for

from pod_convo.server import COOKIE

ID = "1bR0gtecoHU"


@pytest.fixture
def steps():
    return None  # the real steps (with fake engines), so the Transcript gets done


@pytest.fixture
def done(opened, claude):
    """An Episode whose Transcript is done: "Welcome back." (Speaker 1 at 0 s), "Today we talk." (Speaker 2 at 2.5 s).
    `claude` then forgets its runs so far (the Speaker-names guess, which found no names)."""
    app, client = opened
    add(client, ID)
    wait_for(lambda: settled(client, ID))
    claude.forget()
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


def test_the_model_picked_in_settings_goes_to_claude_and_recommended_passes_none(done, claude):
    _, client = done
    ask(client, "What do they talk about?")
    answered(client)
    assert "--model" not in claude.runs()[0]["started"]

    client.patch("/api/settings", json={"models": {"claude": "sonnet"}})
    ask(client, "And then?")
    answered(client)
    args = claude.runs()[-1]["started"]
    assert args[args.index("--model") + 1] == "sonnet"


def test_the_whole_transcript_with_speaker_names_and_times_goes_in_the_system_prompt(done, claude):
    _, client = done

    ask(client, "What do they talk about?")
    answered(client)

    prompt = claude.runs()[0]["prompt"]
    assert "Databricks CEO: AGI Is Already Here" in prompt
    assert "[00:00:00] Speaker 1: Welcome back.\n[00:00:02] Speaker 2: Today we talk." in prompt
    assert "Moments:" in prompt  # the AI is asked for its 2–4 best moments, each with a quote to check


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
    claude.set(error="API Error: 529 Overloaded")

    ask(client, "What do they talk about?")

    error = answered(client)["messages"][1]["error"]
    assert error["message"] == "Claude couldn't answer."
    assert error["details"] == "API Error: 529 Overloaded"


# ── signed out, Stop, idle, usage limit (ticket 09) ──

def test_the_sign_in_check_reads_claude_s_startup_reply(opened, claude):
    _, client = opened
    assert client.get("/api/claude/sign-in").json()["signed_in"] is True

    claude.set(signed_out=True)  # the startup reply says `tokenSource: "none"`

    assert client.get("/api/claude/sign-in").json()["signed_in"] is False
    assert not [m for m in claude.got() if m["type"] == "user"]  # checking asks no question


def test_the_sign_in_check_says_when_claude_isnt_installed_with_its_official_install_line(opened, claude):
    _, client = opened
    claude.path.unlink()

    assert client.get("/api/claude/sign-in").json() == {
        "signed_in": None, "installed": False, "install_command": "curl -fsSL https://claude.ai/install.sh | bash"}


def test_sign_in_opens_terminal_running_the_real_claude_login_for_the_same_config(opened, claude, mac, monkeypatch,
                                                                                tmp_path):
    _, client = opened
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "my claude"))

    assert client.post("/api/claude/sign-in").status_code == 200

    assert mac.terminal == [f"CLAUDE_CONFIG_DIR='{tmp_path}/my claude' {claude.path} auth login"]


def test_signed_out_mid_chat_says_so_plainly(done, claude):
    _, client = done
    claude.set(signed_out=True)  # the answer comes back `is_error` with `authentication_failed`

    ask(client, "What do they talk about?")

    error = answered(client)["messages"][1]["error"]
    assert error["kind"] == "signed_out"
    assert error["message"] == "Claude isn't signed in."


def test_an_expired_login_mid_chat_is_signed_out_too(done, claude):
    _, client = done
    claude.set(error='API Error: 401 {"type":"error","error":{"type":"authentication_error","message":"OAuth token '
                     'has expired. Please obtain a new token or refresh your existing token."}} · Please run /login')

    ask(client, "What do they talk about?")

    error = answered(client)["messages"][1]["error"]
    assert error["kind"] == "signed_out"
    assert error["message"] == "Claude isn't signed in."


def test_a_transcript_too_big_for_the_ai_says_so_plainly(done, claude):
    _, client = done
    claude.set(error="Prompt is too long")

    ask(client, "What do they talk about?")

    error = answered(client)["messages"][1]["error"]
    assert error["kind"] == "too_big"
    assert error["message"] == "This Transcript is too big for Claude."
    assert error["advice"] == "Pick a model with more room in Settings › AI, or start a Chat with another AI."


def test_a_usage_limit_says_when_it_resets_and_does_not_carry_on_by_itself(done, claude):
    _, client = done
    resets = datetime.now().astimezone().replace(hour=16, minute=0, second=0, microsecond=0)
    claude.set(usage_limit=int(resets.timestamp()))

    ask(client, "What do they talk about?")

    error = answered(client)["messages"][1]["error"]
    assert error["kind"] == "usage_limit"
    assert error["message"] == "Claude hit its usage limit. It resets at 4 pm."
    time.sleep(0.3)
    assert len([m for m in claude.got() if m["type"] == "user"]) == 1  # no auto-continue


def stop(client, chat, **body):
    return client.post(f"/api/episodes/{ID}/chats/{chat}/stop", json=body or None)


def test_stop_kills_claude_when_it_ignores_the_interrupt_and_the_next_question_still_resumes(done, claude,
                                                                                           monkeypatch):
    _, client = done
    monkeypatch.setattr("pod_convo.claude.STOP_SECONDS", 0.3)  # "wait a few seconds", shortened
    claude.set(stuck=True)  # writes "Bees." and then ignores even the interrupt
    chat = ask(client, "What do they talk about?").json()["chat"]
    wait_for(lambda: (chats(client)[0]["draft"] or {}).get("text") == "Bees.")

    assert stop(client, chat["id"]).status_code == 200

    answer = answered(client)["messages"][1]
    assert answer["text"] == "Bees." and answer["stopped"] is True
    claude.set()
    ask(client, "And then?", chat["id"])
    assert answered(client, count=2)["messages"][3]["text"] == "Bees."
    assert claude.runs()[-1]["started"][-2:] == ["--resume", "s-1"]


def test_force_stop_kills_claude_at_once(done, claude):
    _, client = done
    claude.set(stuck=True)
    chat = ask(client, "What do they talk about?").json()["chat"]
    wait_for(lambda: (chats(client)[0]["draft"] or {}).get("text") == "Bees.")
    stop(client, chat["id"])

    assert stop(client, chat["id"], force=True).status_code == 200

    wait_for(lambda: not chats(client)[0]["answering"], seconds=2)  # well before the few seconds Stop waits
    assert chats(client)[0]["messages"][1]["stopped"] is True


def test_stop_in_a_chat_that_does_not_exist_is_404(done):
    _, client = done
    assert stop(client, "nope").status_code == 404


@pytest.fixture
def quick_idle(monkeypatch):
    """Helpers are stopped after 0.3 s with nothing to do (instead of 10 min). Ask for it before the server."""
    monkeypatch.setenv("POD_CONVO_CHAT_IDLE_SECONDS", "0.3")


def test_an_idle_helper_is_stopped_and_the_next_question_resumes_its_session(quick_idle, done, claude):
    _, client = done
    chat = ask(client, "What do they talk about?").json()["chat"]
    answered(client)

    wait_for(lambda: any(entry.get("ended") for entry in claude.log()))  # the helper was let go

    ask(client, "And then?", chat["id"])
    assert answered(client, count=2)["messages"][3]["text"] == "Bees."
    assert len(claude.runs()) == 2 and claude.runs()[-1]["started"][-2:] == ["--resume", "s-1"]


def test_if_resuming_fails_a_new_session_starts(quick_idle, done, claude):
    _, client = done
    chat = ask(client, "What do they talk about?").json()["chat"]
    answered(client)
    wait_for(lambda: any(entry.get("ended") for entry in claude.log()))
    claude.set(resume_fails=True, session="s-2")  # the CLI lost session s-1

    ask(client, "And then?", chat["id"])

    assert answered(client, count=2)["messages"][3]["text"] == "Bees."
    assert "--resume" not in claude.runs()[-1]["started"]
    ask(client, "And after that?", chat["id"])  # from now on, the new session is the Chat's
    answered(client, count=3)
    assert claude.got()[-1]["message"]["content"] == "And after that?"


def test_a_chat_never_stays_stuck_answering_when_something_breaks(done, episode_folder):
    _, client = done
    [transcript] = episode_folder.glob("*/*/transcript.json")
    transcript.write_text("{ not json")  # say the file got damaged

    ask(client, "What do they talk about?")

    answer = answered(client)["messages"][1]
    assert answer["error"]["message"] == "Claude couldn't answer."


# ── many Chats per Episode, Ask about this (ticket 15) ──

def test_every_chat_is_listed_newest_first(done):
    _, client = done
    for question in ["First?", "Second?", "Third?"]:
        ask(client, question)
        wait_for(lambda: not chats(client)[0]["answering"])

    assert [c["name"] for c in chats(client)] == ["Third?", "Second?", "First?"]


def test_renaming_a_chat_renames_its_files(done, episode_folder):
    _, client = done
    chat = ask(client, "What do they talk about?").json()["chat"]
    answered(client)
    client.post(f"/api/episodes/{ID}/kept", json={"chat": chat["id"], "message": 1})

    renamed = client.patch(f"/api/episodes/{ID}/chats/{chat['id']}", json={"name": "  Bees, mostly  "})

    assert renamed.status_code == 200 and renamed.json()["chat"]["name"] == "Bees, mostly"
    [json_file] = episode_folder.glob("*/*/chats/*.json")
    assert json_file.name.endswith(" Bees, mostly.json")
    assert json_file.with_suffix(".md").read_text().startswith("# Bees, mostly\n")
    assert len(list(json_file.parent.iterdir())) == 2  # the old pair is gone
    assert chats(client)[0]["name"] == "Bees, mostly"
    assert client.get(f"/api/episodes/{ID}/kept").json()["kept"][0]["chat_name"] == "Bees, mostly"
    ask(client, "And then?", chat["id"])  # it carries on under its new name
    assert answered(client, count=2)["messages"][3]["text"] == "Bees."


def test_deleting_a_chat_moves_its_files_to_the_trash_and_its_kept_answers_stay(done, mac, episode_folder):
    _, client = done
    chat = ask(client, "What do they talk about?").json()["chat"]
    answered(client)
    client.post(f"/api/episodes/{ID}/kept", json={"chat": chat["id"], "message": 1})

    assert client.delete(f"/api/episodes/{ID}/chats/{chat['id']}").status_code == 200

    assert chats(client) == []
    assert not list(episode_folder.glob("*/*/chats/*"))
    trashed = sorted(p.name for p in mac.trash_dir.iterdir())
    assert len(trashed) == 2 and trashed[0].endswith(" What do they talk about-.json") and trashed[1].endswith(".md")
    assert client.get(f"/api/episodes/{ID}/kept").json()["kept"][0]["answer"] == "Bees."
    assert client.delete(f"/api/episodes/{ID}/chats/{chat['id']}").status_code == 404


def test_a_new_chat_starts_with_an_ai_that_is_set_up_the_default_ai_unless_another_is_picked(done, settings_dir):
    _, client = done

    assert client.get("/api/ais").json() == {"ais": [{"id": "claude", "name": "Claude (my login)"},
                                                     {"id": "codex", "name": "Codex (my login)"}], "default": "claude"}
    assert client.post(f"/api/episodes/{ID}/chats", json={"text": "Hi?", "ai": "openai_api"}).status_code == 422
    assert chats(client) == []
    chat = client.post(f"/api/episodes/{ID}/chats", json={"text": "Hi?", "ai": "codex"}).json()["chat"]
    assert chat["ai"] == "codex"
    assert ask(client, "No AI picked?").json()["chat"]["ai"] == "claude"  # the Default AI
    client.patch("/api/settings", json={"default_ai": "codex"})
    assert ask(client, "And now?").json()["chat"]["ai"] == "codex"


def test_a_chat_about_a_topic_is_named_after_it_and_the_ai_gets_its_time_range(done, claude):
    _, client = done
    topic = {"title": "What “takeover” actually means", "start": 221, "end": 965}

    chat = client.post(f"/api/episodes/{ID}/chats", json={"text": "Explain it simply?", "topic": topic}).json()["chat"]

    assert chat["name"] == "What “takeover” actually means"
    assert [m["text"] for m in chat["messages"]] == ["Explain it simply?"]
    answered(client)
    assert ('This Chat is about the Topic "What “takeover” actually means", from [00:03:41] to [00:16:05].'
            in claude.runs()[0]["prompt"])


def test_an_answer_written_while_the_episode_folder_moves_to_another_disk_is_kept(done, claude, monkeypatch,
                                                                                tmp_path):
    import errno
    import shutil
    _, client = done
    claude.set(seconds=0.3)
    ask(client, "What do they talk about?")

    def rename(src, dst):  # another disk: folders are copied
        raise OSError(errno.EXDEV, "Cross-device link", str(src))

    def slow_copy(src, dst, *more, copy=shutil.copytree):  # the answer comes in after the copy, before the old one
        copy(src, dst, *more)                                  # goes
        if not more:  # the Episode folder itself, not a folder inside it
            time.sleep(1)

    monkeypatch.setattr("pod_convo.library.os.rename", rename)
    monkeypatch.setattr("pod_convo.library.shutil.copytree", slow_copy)
    moved = client.post("/api/settings/episode-folder", json={"folder": str(tmp_path / "Elsewhere")})
    assert moved.status_code == 200, moved.text

    assert answered(client)["messages"][1]["text"] == "Bees."


def test_a_rename_that_only_changes_case_keeps_one_file_with_no_number(done, episode_folder):
    _, client = done
    chat = ask(client, "what now?").json()["chat"]
    answered(client)

    client.patch(f"/api/episodes/{ID}/chats/{chat['id']}", json={"name": "What now?"})

    files = sorted(path.name for path in next(episode_folder.glob("*/*")).glob("chats/*"))
    assert len(files) == 2 and files[0].endswith(" What now-.json") and files[1].endswith(" What now-.md")
