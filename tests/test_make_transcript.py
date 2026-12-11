"""Make the Transcript: step 2 of the line, through the speech-to-text slot (fake engines)."""

import json

import pytest
from test_line import add, episode_json, status, wait_for

from pod_convo import speech as speech_slot


@pytest.fixture
def steps():
    return None  # the real steps


def episode_dir(episode_folder, id):
    [folder] = [p for p in episode_folder.glob("*/*") if p.name.endswith(f"[{id}]")]
    return folder


def until_speakers(client, speakers) -> None:
    """Add the Episode and let it run until Find who is speaking (held there), so Make the Transcript is done."""
    speakers.main.held = True
    add(client, "1bR0gtecoHU")
    wait_for(lambda: status(client, "1bR0gtecoHU")["step"] == "speakers")


def test_the_transcript_is_made_from_the_audio_and_saved_with_the_raw_engine_output(opened, speech, speakers,
                                                                                     episode_folder):
    _, client = opened
    until_speakers(client, speakers)

    folder = episode_dir(episode_folder, "1bR0gtecoHU")
    assert speech.main.heard == [folder / "audio.webm"]
    assert json.loads((folder / "raw" / "speech-to-text.json").read_text()) == speech.main.raw
    transcript = json.loads((folder / "transcript.json").read_text())
    assert [(line["speaker"], line["start"], line["text"]) for line in transcript["lines"]] == [
        ("S1", 0.0, "Welcome back."), ("S1", 2.5, "Today we talk."),
    ]
    assert "[00:00:02](https://www.youtube.com/watch?v=1bR0gtecoHU&t=2s)" in (folder / "transcript.md").read_text()
    episode = episode_json(episode_folder, "1bR0gtecoHU")
    assert episode["steps_done"] == ["audio", "transcript"]
    assert episode["models"] == {"speech_to_text": "CohereLabs/cohere-transcribe-2.0-nano"}


def test_the_card_says_when_the_speech_model_is_downloading_and_how_far(opened, speech):
    _, client = opened
    speech.main.downloading = True
    add(client, "1bR0gtecoHU")

    wait_for(lambda: status(client, "1bR0gtecoHU")["note"] is not None)
    card = status(client, "1bR0gtecoHU")
    assert (card["step"], card["progress"], card["note"]) == ("transcript", 40, "Downloading the speech model")


def test_the_fallback_makes_the_transcript_silently_when_the_main_engine_fails(opened, speech, speakers,
                                                                              episode_folder):
    _, client = opened
    speech.main.error = "Metal: command buffer failed"
    until_speakers(client, speakers)

    assert len(speech.fallback.heard) == 1
    assert status(client, "1bR0gtecoHU")["error"] is None
    episode = episode_json(episode_folder, "1bR0gtecoHU")
    assert episode["models"] == {"speech_to_text": "mlx-community/whisper-large-v3-turbo"}
    raw = json.loads((episode_dir(episode_folder, "1bR0gtecoHU") / "raw" / "speech-to-text.json").read_text())
    assert raw["engine"] == "whisper"


def test_the_fallback_is_not_touched_when_the_main_engine_works(opened, speech):
    _, client = opened
    add(client, "1bR0gtecoHU")

    wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "ready")
    assert speech.fallback.heard == []


def test_when_both_engines_fail_the_card_turns_red_with_what_broke(opened, speech):
    _, client = opened
    speech.main.error = "Metal: command buffer failed"
    speech.fallback.error = "out of memory"
    add(client, "1bR0gtecoHU")

    wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "failed")
    card = status(client, "1bR0gtecoHU")
    assert card["step"] == "transcript"
    assert card["error"]["message"] == "Pod_Convo couldn't make the Transcript."
    assert "Metal: command buffer failed" in card["error"]["details"]
    assert "out of memory" in card["error"]["details"]


def test_fast_is_the_default_and_best_picks_the_2b_model(settings_dir):
    main, fallback = speech_slot.engines(settings_dir)
    assert main.model == "CohereLabs/cohere-transcribe-2.0-nano"
    assert fallback.model == "mlx-community/whisper-large-v3-turbo"

    settings = json.loads((settings_dir / "settings.json").read_text())
    (settings_dir / "settings.json").write_text(json.dumps(settings | {"transcript_quality": "best"}))
    main, _ = speech_slot.engines(settings_dir)
    assert main.model == "CohereLabs/cohere-transcribe-2.0"


def test_a_debug_switch_forces_the_main_engine_to_fail(settings_dir, tmp_path, monkeypatch):
    monkeypatch.setenv("POD_CONVO_FAIL_SPEECH", "1")
    main, _ = speech_slot.engines(settings_dir)
    with pytest.raises(speech_slot.EngineFailed, match="POD_CONVO_FAIL_SPEECH"):
        main.transcribe(tmp_path / "audio.webm", lambda *_, **__: None, None)
