"""Building the Transcript from the speech-to-text engine's words (pure functions, no models)."""

import pytest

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


# ── Speakers and clean-up (spec §6.3, §6.4) ──────────────────────────────

def timed(*words: tuple[str, float, float]) -> dict:
    return cohere(*words)


def labels(*turns: tuple[str, float, float]) -> dict:
    """The speaker-label helper's output: exclusive turns, Speakers in the order they first speak."""
    speakers = list(dict.fromkeys(s for s, _, _ in turns))
    return {"model": "nemotron-3-offline", "speakers": speakers,
            "turns": [{"start": a, "end": b, "speaker": s} for s, a, b in turns]}


def who(transcript: dict) -> list[tuple[str, str]]:
    return [(line["speaker"], line["text"]) for line in transcript["lines"]]


def test_each_word_gets_the_speaker_who_talks_most_during_it_and_gaps_take_the_nearest():
    raw = timed(
        ("So", 0.0, 0.3), ("tell", 0.4, 0.6), ("me.", 0.7, 1.0),  # all inside A's turn
        ("Well,", 1.1, 1.5),  # 0.1 s in A's turn, 0.3 s in B's: B talks most
        ("it", 1.6, 1.8), ("started.", 1.9, 2.2),
        ("Wow.", 9.0, 9.3),  # in no turn: nearest is A's turn at 9.5
    )
    found = labels(("SPEAKER_A", 0.0, 1.2), ("SPEAKER_B", 1.2, 8.0), ("SPEAKER_A", 9.5, 40.0))

    transcript = build(raw, found)

    assert who(transcript) == [("S1", "So tell me."), ("S2", "Well, it started."), ("S1", "Wow.")]
    assert [s["id"] for s in transcript["speakers"]] == ["S1", "S2"]
    assert transcript["speakers"][1] == {"id": "S2", "name": None, "role": None, "confirmed": False}
    assert transcript["lines"][1]["words"][0] == {"text": "Well,", "start": 1.1, "end": 1.5}


def test_a_tiny_flip_inside_a_sentence_is_smoothed_but_a_short_reply_is_kept():
    raw = timed(
        ("It", 0.0, 0.2), ("was", 0.3, 0.5), ("really", 0.6, 0.8), ("big.", 0.9, 1.2),  # "really": B, mid-sentence
        ("Yeah.", 1.4, 1.7),  # B's own short reply: a whole sentence, so kept
        ("And", 1.9, 2.1), ("then", 2.2, 2.4), ("more.", 2.5, 2.8),
    )
    found = labels(("A", 0.0, 0.55), ("B", 0.55, 0.85), ("A", 0.85, 1.3), ("B", 1.3, 1.8), ("A", 1.8, 40.0),
                   ("B", 40.0, 80.0))

    assert who(build(raw, found)) == [("S1", "It was really big."), ("S2", "Yeah."), ("S1", "And then more.")]


def test_speakers_with_too_little_talk_are_merged_and_there_are_never_more_than_8():
    # 10 Speakers. "X" talks 0.5 s in a 2 min Episode: too little, so its word goes to the nearest Speaker.
    raw = timed(*[(f"Word{i}.", i * 10.0 + 1, i * 10.0 + 1.5) for i in range(10)], ("Hi.", 119.0, 119.4))
    turns = [(f"P{i}", i * 10.0, i * 10.0 + 10 - (i * 0.5)) for i in range(10)]  # P9 talks least, P0 most
    found = labels(*turns, ("X", 119.0, 119.5))

    transcript = build(raw, found)

    assert len(transcript["speakers"]) == 8
    assert [line["speaker"] for line in transcript["lines"]][:8] == [f"S{n}" for n in range(1, 9)]
    assert [line["speaker"] for line in transcript["lines"]][7:] == ["S8"] * 4  # P8, P9 and X merged into P7


def spoken(*windows: str) -> dict:
    """Cohere-shaped output: each string is one 35 s window; every word 0.3 s long, 0.1 s apart."""
    segments, at = [], 0.0
    for window in windows:
        said = []
        for word in window.split():
            said.append({"word": word, "text": word, "start": round(at, 3), "end": round(at + 0.3, 3)})
            at += 0.4
        segments.append({"start": said[0]["start"], "end": said[-1]["end"], "text": window, "words": said})
    return {"engine": "cohere", "segments": segments}


def cleaned(*windows: str) -> str:
    return " ".join(line["text"] for line in build(spoken(*windows))["lines"])


@pytest.mark.parametrize("said, kept", [
    ("So, um, I think it works.", "So I think it works."),
    ("a model, um, broke out.", "a model broke out."),
    ("Um, what's going on?", "What's going on?"),
    ("You know? Uh, quick pause.", "You know? Quick pause."),
    ("And then, uh.", "And then."),
    ("We mhm went erm home hmm uhm mm.", "We went home."),
    ("Like, you know, I mean, so, oh, right.", "Like, you know, I mean, so, oh, right."),  # real words stay
])
def test_fillers_are_dropped_and_the_commas_and_capitals_around_them_fixed(said, kept):
    assert cleaned(said) == kept


@pytest.mark.parametrize("said, kept", [
    ("I, I think so.", "I think so."),
    ("And, and then it, it worked.", "And then it worked."),
    ("The goal is is clear.", "The goal is clear."),
    ("I, I, I don't know.", "I, I, I don't know."),  # 3 times: kept
    ("No, no. That's very, very good, really, really.", "No, no. That's very, very good, really, really."),  # on purpose
    ("Yes, yes, I think that that is fine.", "Yes, yes, I think that that is fine."),
])
def test_a_word_said_exactly_twice_is_merged_unless_it_is_an_on_purpose_repeat(said, kept):
    assert cleaned(said) == kept


@pytest.mark.parametrize("windows, kept", [
    (("he is likely to wait.", "To see the outcome."), "he is likely to wait to see the outcome."),
    (("our most aligned.", "model and our smartest."), "our most aligned model and our smartest."),
    (("intervene and see.", "See how far they go."), "intervene and see how far they go."),
    (("there is a whole", "Crazy tree. So crazy."), "there is a whole crazy tree. So crazy."),
    (("we went to", "Russia today."), "we went to Russia today."),  # a name: never seen in lower case
    (("It was the military.", "Everyone talks to them."), "It was the military. Everyone talks to them."),  # real
])
def test_fake_full_stops_and_capitals_at_the_35_s_window_edges_are_mended(windows, kept):
    assert cleaned(*windows) == kept


@pytest.mark.parametrize("a, b, kept", [
    ("I was going to say", "wait, what?", [("S1", "I was going to say—"), ("S2", "Wait, what?")]),
    ("I think,", "no way.", [("S1", "I think—"), ("S2", "No way.")]),
    ("That's it.", "okay.", [("S1", "That's it."), ("S2", "Okay.")]),  # not cut off: only the capital
])
def test_a_speaker_cut_off_mid_sentence_ends_with_a_dash_and_the_next_speaker_starts_with_a_capital(a, b, kept):
    raw = spoken(f"{a} {b}")
    switch = raw["segments"][0]["words"][len(a.split())]["start"]
    found = labels(("A", 0.0, switch), ("B", switch, 10.0))

    assert who(build(raw, found)) == kept
