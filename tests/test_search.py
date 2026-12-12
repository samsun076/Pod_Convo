"""Search (⌘K, spec §14.2): words match Episode titles, Shows and Transcript lines, grouped by Episode."""

import json
import time
import tracemalloc

from pod_convo.library import Library
from pod_convo.search import Search


def put(episode_folder, id, title, show, lines, names=None, words=()):
    """A finished Episode on disk, as the app leaves it: episode.json and transcript.json."""
    folder = episode_folder / show / f"2026-11-17 {title} [{id}]"
    folder.mkdir(parents=True)
    Library.save(folder, {"id": id, "title": title, "show": show, "duration": 3600, "status": "ready",
                              "added": "2026-12-01T10:00:00+00:00"})
    speakers = [{"id": s, "name": (names or {}).get(s), "role": None, "confirmed": True}
                for s in dict.fromkeys(speaker for speaker, _, _ in lines)]
    transcript = {"speakers": speakers, "lines": [
        {"speaker": speaker, "start": start, "end": start + 5, "text": text, "words": list(words)}
        for speaker, start, text in lines]}
    (folder / "transcript.json").write_text(json.dumps(transcript))


def search(client, words):
    response = client.get("/api/search", params={"q": words})
    assert response.status_code == 200
    return response.json()["episodes"]


def test_search_matches_titles_shows_and_transcript_lines_grouped_by_episode(opened, episode_folder):
    _, client = opened
    put(episode_folder, "aaaaaaaaaaa", "The Scaling Hypothesis", "Dwarkesh Podcast", [
        ("S1", 12.0, "Compute is what matters most."),
        ("S2", 75.5, "I think scaling will keep working for years."),
    ], names={"S1": "Dwarkesh", "S2": "Paul"})
    put(episode_folder, "bbbbbbbbbbb", "Databricks CEO", "All-In Podcast", [
        ("S1", 30.0, "Nobody believed SCALING laws then."),
        ("S1", 90.0, "We talked about data."),
    ])

    found = search(client, "scaling")

    assert found == [
        {"id": "aaaaaaaaaaa", "title": "The Scaling Hypothesis", "show": "Dwarkesh Podcast", "duration": 3600,
         "lines": [{"start": 75.5, "speaker": "Paul", "text": "I think scaling will keep working for years."}],
         "more": 0},
        {"id": "bbbbbbbbbbb", "title": "Databricks CEO", "show": "All-In Podcast", "duration": 3600,
         "lines": [{"start": 30.0, "speaker": "Speaker 1", "text": "Nobody believed SCALING laws then."}],
         "more": 0},
    ]
    assert [e["id"] for e in search(client, "all-in")] == ["bbbbbbbbbbb"]  # a Show
    assert [e["lines"] for e in search(client, "dwarkesh hypothesis")] == [[]]  # every word, in title and Show
    assert search(client, "talked data")[0]["lines"][0]["start"] == 90.0  # every word, anywhere in the line
    assert search(client, "quantum") == []
    assert search(client, "  ") == []


def test_search_is_quick_with_50_long_episodes(opened, episode_folder):
    _, client = opened
    talk = "so the thing about training runs is that nobody really knows what happens at scale until they try it"
    for n in range(50):
        lines = [("S1" if i % 2 else "S2", i * 30.0, f"{talk} part {i}.") for i in range(200)]
        # word times are most of a real transcript.json
        put(episode_folder, f"episode{n:04d}", f"Episode {n}", "Some Show", lines,
            words=[{"text": "word", "start": 0.0, "end": 0.1}] * 60)

    for _ in range(2):  # the first search reads every Transcript; later ones don't need to
        began = time.monotonic()
        found = search(client, "nobody knows part 199")
        assert time.monotonic() - began < 1
        assert len(found) == 50 and found[0]["lines"][0]["start"] == 199 * 30.0


def test_search_keeps_only_what_it_needs_in_memory(tmp_path):
    """Word times are most of a transcript.json; Search keeps only each line's start, Speaker and text."""
    for n in range(5):
        lines = [("S1", i * 30.0, f"Line {i} of the talk.") for i in range(200)]
        put(tmp_path, f"episode{n:04d}", f"Episode {n}", "Some Show", lines,
            words=[{"text": "word", "start": 0.0, "end": 0.1}] * 60)
    find = Search()

    tracemalloc.start()
    try:
        assert len(find(Library(tmp_path), "talk")) == 5
        kept, _ = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert kept < 2_000_000  # 1,000 lines; their 60,000 word times would take ~15 MB


def test_a_line_whose_speaker_is_not_in_the_list_still_shows_a_speaker(tmp_path):
    put(tmp_path, "episode0001", "Episode 1", "Some Show", [("S1", 0.0, "Hello there."), ("S7", 5.0, "Hello back.")])
    (tmp_path / "Some Show" / "2026-11-17 Episode 1 [episode0001]" / "transcript.json").write_text(json.dumps({
        "speakers": [{"id": "S1", "name": "Ann", "role": None, "confirmed": True}],
        "lines": [{"speaker": "S1", "start": 0.0, "end": 5, "text": "Hello there."},
                  {"speaker": "S7", "start": 5.0, "end": 9, "text": "Hello back."}]}))

    [found] = Search()(Library(tmp_path), "hello")

    assert [line["speaker"] for line in found["lines"]] == ["Ann", "Speaker 7"]


def test_a_deleted_episode_is_dropped_from_memory_too(tmp_path):
    import gc
    import shutil
    put(tmp_path, "episode0001", "Episode 1", "Some Show", [("S1", i * 5.0, f"Hello there, line {i}.") for i in range(5000)])
    find = Search()
    tracemalloc.start()
    try:
        assert find(Library(tmp_path), "hello")
        gc.collect()
        holding, _ = tracemalloc.get_traced_memory()
        shutil.rmtree(tmp_path / "Some Show")
        assert find(Library(tmp_path), "hello") == []
        gc.collect()
        after, _ = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert holding > 500_000 and after < holding / 5
