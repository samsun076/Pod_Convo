"""Codex with the user's own login: one shared `codex app-server` for every Codex Chat, the Summary and Speaker names
(spec §8)."""

import json
import os
from pathlib import Path

import pytest
from test_chat import ID, answered, chats, done  # noqa: F401  (`done` is a fixture)
from test_line import wait_for


@pytest.fixture
def steps():
    return None  # the real steps (with fake engines), so the Transcript gets done


def ask(client, text, chat=None, ai="codex"):
    if chat is None:
        return client.post(f"/api/episodes/{ID}/chats", json={"text": text, "ai": ai})
    return client.post(f"/api/episodes/{ID}/chats/{chat}/messages", json={"text": text})


def test_codex_is_an_ai_once_it_is_installed(opened):
    _, client = opened
    assert {"id": "codex", "name": "Codex (my login)"} in client.get("/api/ais").json()["ais"]


def test_a_codex_chat_answers_in_a_clean_room_with_the_transcript_in_its_developer_instructions(
        done, codex, episode_folder, monkeypatch, tmp_path):
    _, client = done
    home = tmp_path / "codex-home"  # the user's own Codex config: only read
    home.mkdir(exist_ok=True)
    (home / "config.toml").write_text('[mcp_servers.blender]\ncommand = "uvx"\n\n[mcp_servers.node_repl]\ncommand = "x"\n')
    monkeypatch.setenv("CODEX_HOME", str(home))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-pass")
    monkeypatch.setenv("CODEX_API_KEY", "should-not-pass")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-pass")

    started = ask(client, "What do they talk about?")

    assert started.status_code == 201 and started.json()["chat"]["ai"] == "codex"
    chat = answered(client)
    assert [(m["role"], m["text"]) for m in chat["messages"]] == [("user", "What do they talk about?"), ("ai", "Bees.")]
    [run] = codex.runs()
    args = run["started"]
    assert args[0] == "app-server"
    for off in ("notify=[]", "project_doc_max_bytes=0"):
        assert args[args.index(off) - 1] == "-c"
    assert not (Path(run["env"]["CODEX_HOME"]) / "config.toml").exists()  # its own home: none of the user's MCP servers
    assert {"hooks", "plugins", "memories"} <= {args[i + 1] for i, a in enumerate(args) if a == "--disable"}
    assert not {"OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY"} & run["env"].keys()
    methods = [m.get("method") for m in codex.got()]
    assert methods.index("account/read") < methods.index("thread/start")  # always account/read first
    [thread] = codex.got("thread/start")
    params = thread["params"]
    assert params["sandbox"] == "read-only" and params["approvalPolicy"] == "never"
    folder = next(episode_folder.glob("*/*"))
    assert params["cwd"] == str(folder)
    assert "[00:00:00] Speaker 1: Welcome back.\n[00:00:02] Speaker 2: Today we talk." in params["developerInstructions"]
    assert chat["context"]["used"] == 11257 and chat["context"]["size"] == 475000


def test_a_codex_chat_loads_none_of_the_users_own_codex_instructions_but_uses_their_login(
        done, codex, monkeypatch, tmp_path):
    _, client = done
    home = tmp_path / "my-codex"  # the user's own Codex folder: their login, and instructions for their own work
    home.mkdir()
    (home / "AGENTS.md").write_text("Always answer in French.\n")
    (home / "auth.json").write_text('{"tokens": "mine"}')
    monkeypatch.setenv("CODEX_HOME", str(home))
    before = {p: p.stat().st_mtime_ns for p in home.rglob("*")}

    ask(client, "What do they talk about?")
    answered(client)

    assert [e["instructionSources"] for e in codex.log() if "instructionSources" in e] == [[]]
    [run] = codex.runs()
    own = Path(run["env"]["CODEX_HOME"])
    assert own != home and (own / "auth.json").read_text() == '{"tokens": "mine"}'  # the same login, not a copy
    assert (own / "auth.json").resolve() == (home / "auth.json").resolve()
    assert {p: p.stat().st_mtime_ns for p in home.rglob("*")} == before  # the user's own folder is left as it was


def test_with_the_login_in_the_keychain_codex_runs_in_the_users_own_home_with_their_extras_switched_off(
        done, codex, monkeypatch, tmp_path):
    _, client = done
    home = tmp_path / "my-codex"  # Codex keeps a Keychain login per CODEX_HOME, so only theirs can use it
    home.mkdir()
    (home / "config.toml").write_text('cli_auth_credentials_store = "keyring"\n\n[mcp_servers.blender]\ncommand = "uvx"\n'
                                      '\n[mcp_servers.node_repl]\ncommand = "x"\n')
    monkeypatch.setenv("CODEX_HOME", str(home))

    ask(client, "What do they talk about?")
    answered(client)

    [run] = codex.runs()
    assert run["env"]["CODEX_HOME"] == str(home)
    args = run["started"]
    for off in ("mcp_servers.blender.enabled=false", "mcp_servers.node_repl.enabled=false"):
        assert args[args.index(off) - 1] == "-c"


def test_the_app_server_offers_none_of_the_users_own_skills(codex, monkeypatch, tmp_path):
    from pod_convo.codex import Server
    me = tmp_path / "me"  # the user's home folder: skills for their own work, in both places Codex looks
    for skill, name in ((me / ".agents/skills/herdr", "herdr"), (me / ".codex/skills/tools/deploy", "ship-it")):
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(f"---\nname: {name}\ndescription: mine\n---\nDo it my way.\n")
    monkeypatch.setenv("HOME", str(me))
    monkeypatch.setenv("CODEX_HOME", str(me / ".codex"))
    server = Server(lambda: str(codex.path), tmp_path / "room", linger=0)
    server.use()
    try:
        [listed] = server.request("skills/list", {"cwds": [str(tmp_path)]})["data"]
    finally:
        server.let_go()
        server.close()
    assert [s["name"] for s in listed["skills"] if s["enabled"]] == []


@pytest.fixture
def quick(monkeypatch):
    """Chats let go of Codex after 0.3 s with nothing to do, and the app-server stops 0.5 s after its last user
    (instead of 10 min and ~60 s). Ask for it before the server."""
    monkeypatch.setenv("POD_CONVO_CHAT_IDLE_SECONDS", "0.3")
    monkeypatch.setenv("POD_CONVO_CODEX_LINGER_SECONDS", "0.5")


def test_every_codex_chat_shares_one_app_server_which_stops_after_the_last_one_closes(quick, done, codex):
    _, client = done
    first = ask(client, "What do they talk about?").json()["chat"]
    second = ask(client, "Who is the guest?").json()["chat"]
    wait_for(lambda: all(not c["answering"] and len(c["messages"]) == 2 for c in chats(client)))
    assert len(codex.runs()) == 1
    assert len(codex.got("thread/start")) == 2

    wait_for(lambda: not codex.running())  # both Chats went idle, then the app-server stopped by itself

    ask(client, "And then?", first["id"])  # it starts again, and the Chat goes on in its own thread
    wait_for(lambda: len(chats(client)[1]["messages"]) == 4)
    assert len(codex.runs()) == 2
    [resumed] = codex.got("thread/resume")
    assert codex.got("turn/start")[-1]["params"]["threadId"] == resumed["params"]["threadId"]
    assert resumed["params"]["sandbox"] == "read-only"


def test_signed_out_codex_is_found_by_account_read_and_sign_in_opens_terminal_running_codex_login(opened, codex, mac):
    _, client = opened
    assert client.get("/api/codex/sign-in").json()["signed_in"] is True
    codex.set(signed_out=True)  # account/read → account: null
    assert client.get("/api/codex/sign-in").json()["signed_in"] is False

    assert client.post("/api/codex/sign-in").status_code == 200
    assert mac.terminal == [f"CODEX_HOME={os.environ['CODEX_HOME']} {codex.path} login"]  # the same Codex config


def test_a_question_to_a_signed_out_codex_says_so_plainly_and_starts_no_thread(done, codex):
    _, client = done
    codex.set(signed_out=True)
    ask(client, "What do they talk about?")
    answer = answered(client)["messages"][-1]
    assert answer["error"]["message"] == "Codex isn't signed in." and answer["error"]["kind"] == "signed_out"
    assert codex.got("thread/start") == []

    codex.set()  # signed in again: the next question gets its answer
    ask(client, "What do they talk about?", answer and chats(client)[0]["id"])
    assert answered(client, 2)["messages"][-1]["text"] == "Bees."


def test_a_401_mid_chat_says_codex_is_signed_out(done, codex):
    _, client = done
    codex.set(unauthorized=True)
    ask(client, "What do they talk about?")
    assert answered(client)["messages"][-1]["error"]["kind"] == "signed_out"


def test_with_codex_as_the_default_ai_it_names_the_speakers_and_writes_the_summary(opened, codex, claude,
                                                                                    episode_folder):
    from test_line import add, status
    from test_summary import NAMES, SUMMARY
    _, client = opened
    client.patch("/api/settings", json={"default_ai": "codex"})
    codex.set(answers=[NAMES, SUMMARY])

    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")

    shown = client.get(f"/api/episodes/{ID}/summary").json()["summary"]
    assert shown["theme"] == "Databricks' CEO on where AI is going." and shown["ai"] == "codex"
    assert shown["guests"][0]["name"] == "Ali Ghodsi"  # the names came from Codex too
    jobs = codex.got("thread/start")
    assert len(jobs) == 2 and all(job["params"]["ephemeral"] for job in jobs)  # one-shot: not kept
    assert all(job["params"]["cwd"] == str(next(episode_folder.glob("*/*"))) for job in jobs)
    assert claude.runs() == []


def test_stop_interrupts_the_codex_turn_and_force_stop_leaves_the_shared_app_server_running(done, codex):
    _, client = done
    codex.set(hold=True)
    chat = ask(client, "What do they talk about?").json()["chat"]
    wait_for(lambda: chats(client)[0]["draft"] and chats(client)[0]["draft"]["text"] == "Partly")

    client.post(f"/api/episodes/{ID}/chats/{chat['id']}/stop")
    assert answered(client)["messages"][-1]["stopped"] is True
    assert len(codex.got("turn/interrupt")) == 1

    codex.set(hold=True, ignore_interrupt=True)
    ask(client, "And then?", chat["id"])
    wait_for(lambda: chats(client)[0]["draft"] and chats(client)[0]["draft"]["text"] == "Partly")
    client.post(f"/api/episodes/{ID}/chats/{chat['id']}/stop", json={"force": True})
    assert answered(client, 2)["messages"][-1]["stopped"] is True
    assert len(codex.running()) == 1  # other Chats may still be using it


def test_the_app_server_still_stops_after_a_failed_resume(quick, done, codex):
    _, client = done
    chat = ask(client, "What do they talk about?").json()["chat"]
    answered(client)
    wait_for(lambda: not codex.running())  # the Chat went idle, then the app-server stopped
    codex.set(resume_fails=True)  # Codex no longer has the Chat's thread

    ask(client, "And then?", chat["id"])
    answered(client, 2)

    assert codex.got("thread/resume")
    wait_for(lambda: not codex.running())  # nothing still holds it


def test_a_request_on_a_new_run_is_not_failed_by_the_old_run_ending(codex, tmp_path):
    """The app-server is stopping (its linger ran out) just as it is needed again: the old run ending must not fail
    what the new run is answering."""
    import time

    from pod_convo.codex import Server
    codex.set(exit_seconds=0.4, account_seconds=0.8)  # the old one takes a while to stop; answers are slow
    server = Server(lambda: str(codex.path), tmp_path / "room", linger=0)
    server.use()
    server.let_go()  # it starts stopping at once…
    time.sleep(0.1)
    server.use()  # …while it is wanted again: a new run starts

    assert server.request("account/read", {})["account"]  # still waiting when the old run ends
    server.let_go()
    server.close()


def test_closing_a_codex_thread_mid_answer_ends_the_answer(codex, tmp_path):
    """A Codex Chat deleted while it answers: its worker must not wait for that answer forever."""
    import threading

    from pod_convo.codex import Server, Thread
    codex.set(hold=True, ignore_interrupt=True)
    server = Server(lambda: str(codex.path), tmp_path / "room", linger=0)
    thread = Thread(server, tmp_path, "Be brief.")
    replies = []
    asking = threading.Thread(target=lambda: replies.append(thread.ask("Hi?", lambda said: None)), daemon=True)
    asking.start()
    wait_for(lambda: codex.got("turn/start"))

    thread.close()

    asking.join(timeout=3)
    assert replies and replies[0].stopped
    server.close()
