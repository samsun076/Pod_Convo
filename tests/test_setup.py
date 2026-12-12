"""First open: the Setup page (spec §4). Tools · Models · AI, and the models download at once (fake downloads)."""

import json

import pytest
from test_line import add, settled, status, wait_for


@pytest.fixture
def settings_dir(settings_dir):
    """A fresh install: nothing downloaded yet, the Setup page never seen."""
    saved = json.loads((settings_dir / "settings.json").read_text())
    del saved["models_ready"]
    (settings_dir / "settings.json").write_text(json.dumps(saved))
    return settings_dir


@pytest.fixture(autouse=True)
def quick_retries(monkeypatch):
    monkeypatch.setenv("POD_CONVO_MODEL_RETRY_SECONDS", "0")


def setup(client) -> dict:
    return client.get("/api/setup").json()


def test_the_setup_page_shows_on_the_first_open_only(opened, start_server):
    _, client = opened
    assert setup(client)["show"] is True
    assert client.post("/api/setup/seen").status_code == 200
    assert setup(client)["show"] is False

    start_server.stop()
    app, base = start_server()
    import httpx
    with httpx.Client(base_url=base) as again:
        again.get(f"/open?code={app.state.codes.new()}")
        assert setup(again)["show"] is False


def test_the_models_start_downloading_at_once_with_progress(opened, models, settings_dir):
    _, client = opened
    wait_for(lambda: setup(client)["models"]["state"] == "downloading" and setup(client)["models"]["percent"] > 0)
    now = setup(client)["models"]
    assert now["percent"] == 32  # 40 % of the 916 MB speech model, of 1.1 GB in all
    assert now["bytes_total"] == 1_125_636_154
    assert models.asked == ["fast"]

    models.finish()
    wait_for(lambda: setup(client)["models"]["state"] == "ready")
    assert models.asked == ["fast", "helper", "speakers"]
    assert client.get("/api/settings").json()["models_download"]["state"] == "ready"  # the same status, in Settings › AI
    assert json.loads((settings_dir / "settings.json").read_text())["models_ready"] is True


def test_a_failing_download_is_tried_3_more_times_then_shows_red_with_a_banner_and_retry(opened, models):
    _, client = opened
    models.error = "No internet"
    models.finish()
    wait_for(lambda: setup(client)["models"]["state"] == "failed")
    assert models.asked == ["fast"] * 4
    assert "No internet" in setup(client)["models"]["error"]
    [problem] = client.get("/api/problems").json()["problems"]
    assert problem["id"] == "models" and "No internet" in problem["details"]
    assert problem["button"] == "Retry"

    models.error = None
    assert client.post("/api/problems/models/fix").status_code == 200
    wait_for(lambda: setup(client)["models"]["state"] == "ready")
    assert client.get("/api/problems").json()["problems"] == []


def test_a_download_stopped_by_a_restart_carries_on_at_the_next_start(opened, models, start_server, settings_dir):
    _, client = opened
    wait_for(lambda: models.asked == ["fast"])
    saved = json.loads((settings_dir / "settings.json").read_text())
    (settings_dir / "settings.json").write_text(json.dumps(saved | {"transcript_quality": "best"}))
    start_server.stop()

    models.finish()
    start_server()
    wait_for(lambda: json.loads((settings_dir / "settings.json").read_text()).get("models_ready") is True)
    wait_for(lambda: json.loads((settings_dir / "settings.json").read_text()).get("best_model_ready") is True)
    assert models.asked.count("fast") == 2 and "best" in models.asked


@pytest.mark.parametrize("steps", [None])  # the real steps
def test_an_episode_pasted_meanwhile_waits_for_the_models_then_carries_on(opened, models, speech):
    _, client = opened
    assert add(client, "1bR0gtecoHU").status_code == 201
    wait_for(lambda: status(client, "1bR0gtecoHU")["note"] == "Waiting for models…")
    assert status(client, "1bR0gtecoHU")["status"] == "waiting"
    assert speech.main.heard == []

    models.finish()
    wait_for(lambda: settled(client, "1bR0gtecoHU"))
    assert "transcript" in status(client, "1bR0gtecoHU")["steps_done"]


def test_with_no_ai_cli_setup_shows_the_official_install_command_and_check_again_finds_it(opened, claude, codex):
    _, client = opened
    real = claude.path.read_text()
    claude.path.unlink()
    codex.path.unlink()
    now = setup(client)
    assert [ai["installed"] for ai in now["ais"]] == [False, False]
    assert now["install_command"] == "curl -fsSL https://claude.ai/install.sh | bash"

    claude.path.write_text(real)  # the user ran it
    claude.path.chmod(0o755)
    assert [(ai["id"], ai["installed"]) for ai in setup(client)["ais"]] == [("claude", True), ("codex", False)]


@pytest.mark.parametrize("steps", [None])  # the real steps
def test_with_no_ai_the_transcript_is_made_and_the_summary_waits_then_carries_on_once_one_is_found(
        opened, models, claude, codex):
    _, client = opened
    models.finish()
    wait_for(lambda: setup(client)["models"]["state"] == "ready")
    real = claude.path.read_text()
    claude.path.unlink()
    codex.path.unlink()
    add(client, "1bR0gtecoHU")
    wait_for(lambda: settled(client, "1bR0gtecoHU"))
    episode = status(client, "1bR0gtecoHU")
    assert episode["status"] == "waiting_ai" and episode["waiting_for_ai"]["reason"] == "no_ai"
    assert "speakers" in episode["steps_done"]  # the Transcript is done

    claude.path.write_text(real)  # installed; Setup's Check again
    claude.path.chmod(0o755)
    setup(client)
    wait_for(lambda: status(client, "1bR0gtecoHU")["status"] != "waiting_ai")


def test_downloading_models_counts_as_work_so_the_idle_quit_waits(opened, models):
    app, client = opened
    wait_for(lambda: setup(client)["models"]["state"] == "downloading")
    assert app.state.busy() is True
    models.finish()
    wait_for(lambda: setup(client)["models"]["state"] == "ready")
    assert app.state.busy() is False


@pytest.mark.parametrize("steps", [None])  # the real steps
def test_every_episode_pasted_meanwhile_waits_for_the_models_then_all_carry_on(opened, models, ytdlp):
    from conftest import video

    _, client = opened
    ytdlp.answers["aaaaaaaaaaa"] = video("aaaaaaaaaaa", title="Second Episode")
    add(client, "1bR0gtecoHU")
    add(client, "aaaaaaaaaaa")
    for id in ("1bR0gtecoHU", "aaaaaaaaaaa"):
        wait_for(lambda: status(client, id)["note"] == "Waiting for models…")
        assert status(client, id)["status"] == "waiting"

    models.finish()
    for id in ("1bR0gtecoHU", "aaaaaaaaaaa"):
        wait_for(lambda: settled(client, id))
        assert "transcript" in status(client, id)["steps_done"]


@pytest.mark.parametrize("steps", [None])  # the real steps
def test_an_episode_waiting_for_models_that_failed_for_good_is_not_work(opened, models):
    app, client = opened
    add(client, "1bR0gtecoHU")
    wait_for(lambda: status(client, "1bR0gtecoHU")["note"] == "Waiting for models…")
    assert app.state.busy() is True  # still downloading

    models.error = "No internet"
    models.finish()
    wait_for(lambda: setup(client)["models"]["state"] == "failed")
    assert status(client, "1bR0gtecoHU")["note"] == "Waiting for models…"
    assert app.state.busy() is False  # fixing it needs the window (Retry)


def test_a_download_that_breaks_outside_its_retries_turns_red_instead_of_sticking(opened, models, settings_dir):
    _, client = opened
    wait_for(lambda: setup(client)["models"]["state"] == "downloading")
    settings_dir.chmod(0o500)  # "all here" can't be saved
    try:
        models.finish()
        wait_for(lambda: setup(client)["models"]["state"] == "failed")
        assert [p["id"] for p in client.get("/api/problems").json()["problems"]] == ["models"]
    finally:
        settings_dir.chmod(0o700)
