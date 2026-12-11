"""Building the Transcript from the speech-to-text engine's words (pure functions, no models)."""

from pod_convo.transcript import build, markdown


def cohere(*words: tuple[str, float, float]) -> dict:
    """Raw output shaped like Cohere's via mlx-audio: 35 s windows, each with its words."""
    return {
        "engine": "cohere",
        "segments": [{"start": 0.0, "end": 35.0, "text": " ".join(w for w, _, _ in words),
                      "words": [{"word": w, "text": w, "start": s, "end": e} for w, s, e in words]}],
    }


def test_a_new_paragraph_starts_after_a_sentence_end_and_a_pause_of_a_second_or_more():
    raw = cohere(
        ("Hello", 0.0, 0.4), ("there.", 0.5, 0.9),
        ("Short", 1.2, 1.5), ("pause.", 1.6, 2.0),  # sentence end, but only 0.9 s pause next
        ("Then", 2.9, 3.1), ("a", 3.2, 3.3), ("long", 3.4, 3.6), ("pause", 5.0, 5.4),  # pause, no sentence end
        ("ends?", 5.5, 5.9),
        ("New", 6.9, 7.1), ("one.", 7.2, 7.5),
    )

    transcript = build(raw)

    assert [line["text"] for line in transcript["lines"]] == [
        "Hello there. Short pause. Then a long pause ends?",
        "New one.",
    ]
    first, second = transcript["lines"]
    assert (first["start"], first["end"], second["start"], second["end"]) == (0.0, 5.9, 6.9, 7.5)
    assert second["words"] == [{"text": "New", "start": 6.9, "end": 7.1}, {"text": "one.", "start": 7.2, "end": 7.5}]
    assert {line["speaker"] for line in transcript["lines"]} == {"S1"}
    assert transcript["speakers"] == [{"id": "S1", "name": None, "role": None, "confirmed": False}]


def test_once_a_paragraph_runs_30_s_a_shorter_pause_after_a_sentence_also_ends_it():
    # Fast talk rarely pauses a whole second, so long paragraphs settle for a 0.3 s pause.
    raw = cohere(
        ("Early.", 0.0, 0.5), ("Still", 0.8, 1.0),  # 0.3 s pause, but only 1 s in: same paragraph
        ("going", 29.0, 29.5), ("on.", 29.6, 30.0),
        ("Next", 30.3, 30.6), ("bit.", 30.7, 31.0),  # 0.3 s pause, 30 s in: new paragraph
    )

    assert [line["text"] for line in build(raw)["lines"]] == ["Early. Still going on.", "Next bit."]


def test_whisper_words_split_in_two_are_glued_back_together():
    raw = {"engine": "whisper", "segments": [{"start": 0.0, "end": 3.0, "text": " Conan O'Brien rides.", "words": [
        {"word": " Conan", "start": 0.0, "end": 0.4, "probability": 0.9},
        {"word": " O", "start": 0.5, "end": 0.6, "probability": 0.9},
        {"word": "'Brien", "start": 0.6, "end": 0.9, "probability": 0.9},
        {"word": " rides.", "start": 1.0, "end": 1.3, "probability": 0.9},
    ]}]}

    [line] = build(raw)["lines"]

    assert line["text"] == "Conan O'Brien rides."
    assert line["words"][1] == {"text": "O'Brien", "start": 0.5, "end": 0.9}


def test_the_markdown_links_each_paragraph_to_its_second_on_youtube():
    transcript = build(cohere(("Hi.", 0.0, 0.5), ("Later", 3725.4, 3725.9), ("on.", 3726.0, 3726.3)))

    text = markdown(transcript, "1bR0gtecoHU", "Databricks CEO: AGI Is Already Here")

    assert text.startswith("# Databricks CEO: AGI Is Already Here\n")
    assert "**Speaker 1** [00:00:00](https://www.youtube.com/watch?v=1bR0gtecoHU&t=0s)\n\nHi.\n" in text
    assert "[01:02:05](https://www.youtube.com/watch?v=1bR0gtecoHU&t=3725s)\n\nLater on.\n" in text
    assert text.count("**Speaker 1**") == 1  # one Speaker, one turn: the name shows once
