"""Settings (spec §11): one page that saves by itself, kept in settings.json in the settings folder."""

import errno
import json

from test_line import wait_for


def test_settings_start_from_the_defaults(opened, settings_dir, episode_folder):
    _, client = opened
    got = client.get("/api/settings").json()
    assert got["transcript_quality"] == "fast"
    assert got["look"] == "system"
    assert got["episode_folder"] == str(episode_folder)
    assert got["episodes"] == 0
    assert got["version"] == "0.1.0"
    claude = next(ai for ai in got["ais"] if ai["id"] == "claude")
    assert claude["set_up"] and claude["model"] == "recommended"
    assert claude["models"][0] == {"id": "recommended", "name": "Recommended"}
    assert got["default_ai"] == "claude"


def test_a_change_is_saved_in_settings_json_and_kept(opened, settings_dir):
    _, client = opened
    changed = client.patch("/api/settings", json={"look": "dark", "transcript_quality": "fast"}).json()
    assert changed["look"] == "dark"
    assert client.get("/api/settings").json()["look"] == "dark"
    saved = json.loads((settings_dir / "settings.json").read_text())
    assert saved["look"] == "dark"
    assert "episode_folder" in saved  # the rest is kept


def test_a_wrong_value_is_refused(opened):
    _, client = opened
    assert client.patch("/api/settings", json={"look": "purple"}).status_code == 422
    assert client.patch("/api/settings", json={"default_ai": "openai_api"}).status_code == 422  # not set up yet


def test_editing_the_summary_prompt_writes_its_file_and_reset_deletes_it(opened, settings_dir):
    _, client = opened
    default = client.get("/api/settings/summary-prompt").json()
    assert default["edited"] is False and "Summary" in default["prompt"]

    edited = client.put("/api/settings/summary-prompt", json={"prompt": "Keep it short."}).json()
    assert edited == {"prompt": "Keep it short.", "edited": True}
    assert (settings_dir / "summary-prompt.md").read_text() == "Keep it short."

    reset = client.delete("/api/settings/summary-prompt").json()
    assert reset == default
    assert not (settings_dir / "summary-prompt.md").exists()


def ready_episode(root, show, id):
    """An Episode folder as the app leaves it once it is ready."""
    folder = root / show / f"2026-11-17 Episode {id} [{id}]"
    folder.mkdir(parents=True)
    (folder / "episode.json").write_text(json.dumps(
        {"id": id, "title": f"Episode {id}", "show": show, "duration": 60, "status": "ready"}))
    (folder / "transcript.md").write_text("words")
    return folder


def test_moving_the_episode_folder_moves_every_episode_and_they_still_open(opened, settings_dir, episode_folder,
                                                                           tmp_path):
    _, client = opened
    ready_episode(episode_folder, "Show A", "aaaaaaaaaaa")
    ready_episode(episode_folder, "Show B", "bbbbbbbbbbb")
    assert client.get("/api/settings").json()["episodes"] == 2

    new = tmp_path / "Elsewhere" / "Pods"
    moved = client.post("/api/settings/episode-folder", json={"folder": str(new)})
    assert moved.status_code == 200
    assert moved.json()["episode_folder"] == str(new)
    assert (new / "Show A" / "2026-11-17 Episode aaaaaaaaaaa [aaaaaaaaaaa]" / "transcript.md").read_text() == "words"
    assert not list(episode_folder.glob("*/*/episode.json"))
    assert json.loads((settings_dir / "settings.json").read_text())["episode_folder"] == str(new)
    assert client.get("/api/episodes/bbbbbbbbbbb").status_code == 200


def test_a_failed_move_deletes_nothing_and_keeps_the_old_folder(opened, settings_dir, episode_folder, tmp_path):
    _, client = opened
    ready_episode(episode_folder, "Show A", "aaaaaaaaaaa")
    ready_episode(episode_folder, "Show B", "bbbbbbbbbbb")
    new = tmp_path / "Elsewhere"
    locked = new / "Show B"
    locked.mkdir(parents=True)
    locked.chmod(0o500)  # the second Episode can't go in: the move breaks half-way
    try:
        failed = client.post("/api/settings/episode-folder", json={"folder": str(new)})
    finally:
        locked.chmod(0o700)
    assert failed.status_code == 500
    assert "Nothing was deleted" in failed.json()["detail"]
    assert len(list(episode_folder.glob("*/*/episode.json"))) == 2
    assert not list(new.glob("*/*/episode.json"))
    assert client.get("/api/settings").json()["episode_folder"] == str(episode_folder)


def to_another_disk(monkeypatch):
    """Moving to another disk: a folder can't just be renamed there (EXDEV), so it is copied."""
    def rename(src, dst):
        raise OSError(errno.EXDEV, "Cross-device link", str(src))
    monkeypatch.setattr("pod_convo.library.os.rename", rename)


def test_a_move_to_another_disk_uses_the_new_folder_and_says_what_old_files_are_left(
        opened, settings_dir, episode_folder, tmp_path, monkeypatch):
    _, client = opened
    ready_episode(episode_folder, "Show A", "aaaaaaaaaaa")
    left = ready_episode(episode_folder, "Show B", "bbbbbbbbbbb")
    to_another_disk(monkeypatch)
    (episode_folder / "Show B").chmod(0o500)  # its old copy can't be removed
    try:
        moved = client.post("/api/settings/episode-folder", json={"folder": str(tmp_path / "Elsewhere")})
    finally:
        (episode_folder / "Show B").chmod(0o700)

    assert moved.status_code == 200
    assert moved.json()["episode_folder"] == str(tmp_path / "Elsewhere")
    assert moved.json()["left_behind"] == [str(left)]
    assert json.loads((settings_dir / "settings.json").read_text())["episode_folder"] == str(tmp_path / "Elsewhere")
    assert len(list((tmp_path / "Elsewhere").glob("*/*/episode.json"))) == 2
    assert not (episode_folder / "Show A").exists()  # the rest is cleaned up


def test_the_episode_folder_cant_move_while_an_episode_is_processing(opened, episode_folder, tmp_path):
    _, client = opened
    assert client.post("/api/episodes", json={"link": "https://youtu.be/1bR0gtecoHU"}).status_code == 201  # In line
    refused = client.post("/api/settings/episode-folder", json={"folder": str(tmp_path / "Elsewhere")})
    assert refused.status_code == 409
    assert client.get("/api/episodes/1bR0gtecoHU").status_code == 200


def test_picking_best_downloads_its_model_with_progress(opened, models):
    _, client = opened
    picked = client.patch("/api/settings", json={"transcript_quality": "best"}).json()
    assert picked["transcript_quality"] == "best"
    wait_for(lambda: client.get("/api/settings").json()["best_model"] == {"state": "downloading", "percent": 40,
                                                                          "error": None})
    models.finish()
    wait_for(lambda: client.get("/api/settings").json()["best_model"]["state"] == "ready")
    assert models.asked == ["best"]


def test_a_failed_model_download_says_why_and_can_be_tried_again(opened, models):
    _, client = opened
    models.error = "No internet"
    client.patch("/api/settings", json={"transcript_quality": "best"})
    models.finish()
    wait_for(lambda: client.get("/api/settings").json()["best_model"]["state"] == "failed")
    assert "No internet" in client.get("/api/settings").json()["best_model"]["error"]

    models.error = None
    client.patch("/api/settings", json={"transcript_quality": "best"})  # Retry
    wait_for(lambda: client.get("/api/settings").json()["best_model"]["state"] == "ready")
    assert models.asked == ["best", "best"]


def test_open_log_folder_shows_the_server_log_in_finder(opened, settings_dir, mac):
    _, client = opened
    assert client.post("/api/log-folder").status_code == 200
    assert mac.shown == [settings_dir / "server.log"]


def test_an_episode_waiting_for_models_doesnt_stop_a_move(opened, episode_folder, tmp_path):
    """After a model download failed for good, an Episode waits for Retry: it isn't being processed."""
    _, client = opened
    folder = ready_episode(episode_folder, "Show A", "aaaaaaaaaaa")
    waiting = json.loads((folder / "episode.json").read_text()) | {
        "status": "waiting", "step": "transcript", "waiting_for": "models", "note": "Waiting for models…"}
    (folder / "episode.json").write_text(json.dumps(waiting))

    moved = client.post("/api/settings/episode-folder", json={"folder": str(tmp_path / "Elsewhere")})

    assert moved.status_code == 200, moved.text
    assert client.get("/api/episodes/aaaaaaaaaaa").json()["episode"]["status"] == "waiting"
