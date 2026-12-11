"""Time links in Chat answers (spec §6.6 Time links, §9 ▶ chips and moment cards): the AI cites Transcript lines,
the app turns each into a time and checks it. A citation that points at nothing is dropped."""

from test_chat import ID, answered, ask, done, steps  # noqa: F401 (fixtures)

# The Transcript in these tests: "Welcome back." (Speaker 1 at 0 s), "Today we talk." (Speaker 2 at 2.5 s).
ANSWER = ('They say hello [00:00:00] and then talk [0:02]. Bees [01:10:00].\n\n'
          'Moments:\n[00:00:02] "Today we talk."\n[00:00:00] "Goodbye forever."')


def test_citations_become_checked_times_and_ones_pointing_at_nothing_are_dropped(done, claude, episode_folder):
    app, client = done
    claude.set(answer=ANSWER)
    drafts = []
    app.state.events.publish = lambda kind, data, publish=app.state.events.publish: (
        kind == "chat_draft" and drafts.append(data["text"]), publish(kind, data))

    ask(client, "What do they say?")
    answer = answered(client)["messages"][1]

    assert answer["text"] == "They say hello [00:00:00] and then talk [00:00:02]. Bees."
    assert answer["links"] == [{"time": 0.0, "speaker_id": "S1", "speaker": "Speaker 1", "quote": "Welcome back."},
                               {"time": 2.5, "speaker_id": "S2", "speaker": "Speaker 2", "quote": "Today we talk."}]
    # the AI's own moments that check out, topped up from the answer's links ("Goodbye forever." was never said)
    assert answer["moments"] == [{"time": 2.5, "speaker_id": "S2", "speaker": "Speaker 2", "quote": "Today we talk."},
                                 {"time": 0.0, "speaker_id": "S1", "speaker": "Speaker 1", "quote": "Welcome back."}]
    assert not any("Moments" in text for text in drafts)  # the list of moments never shows as words
    [md] = episode_folder.glob("*/*/chats/*.md")
    assert f"[00:00:02](https://www.youtube.com/watch?v={ID}&t=2s)" in md.read_text()


def test_a_time_with_the_wrong_hour_is_put_right_by_its_quote(done, claude):
    _, client = done
    claude.set(answer='They talk [01:00:02].\n\nMoments:\n[01:00:02] "Today we talk."')  # the AI dropped a digit

    ask(client, "What do they say?")
    answer = answered(client)["messages"][1]

    assert answer["text"] == "They talk [00:00:02]."
    assert [(m["time"], m["quote"]) for m in answer["moments"]] == [(2.5, "Today we talk.")]
