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


# A long Episode: the same minute and second turn up in more than one hour.
LONG = {"lines": [{"start": s, "end": s + 20, "speaker": "S1", "text": f"Line at {s}."}
                  for s in (408.0, 3700.0, 4008.0, 7200.0, 7225.0)],
        "speakers": [{"id": "S1"}]}


def test_a_short_time_in_a_long_episode_takes_the_hour_of_the_answers_other_times():
    from pod_convo import links

    text, _, _ = links.check("Function [01:01:40], then the drink [06:52].", LONG)  # meant 1:06:52

    assert text == "Function [01:01:40], then the drink [01:06:48]."


def test_a_time_with_four_parts_becomes_a_real_time():
    from pod_convo import links

    text, _, _ = links.check("Nicotine [02:00:00], then sleep [00:02:00:25].", LONG)  # meant 2:00:25

    assert text == "Nicotine [02:00:00], then sleep [02:00:25]."


def test_a_full_time_in_no_line_takes_the_hour_of_a_line_that_starts_at_that_minute_and_second():
    from pod_convo import links
    transcript = {"speakers": [{"id": "S1"}], "lines": [
        {"speaker": "S1", "start": 0.0, "end": 1500.0, "text": "Hello."},
        {"speaker": "S1", "start": 5111.4, "end": 5200.0, "text": "The bit they meant."}]}

    text, _, _ = links.check("He says it [00:25:11].", transcript)  # in no line; meant 1:25:11, a line's start

    assert text == "He says it [01:25:11]."


def test_a_full_time_inside_a_line_stays_there_even_if_another_hour_has_a_line_starting_at_it():
    from pod_convo import links
    transcript = {"speakers": [{"id": "S1"}], "lines": [
        {"speaker": "S1", "start": 1795.0, "end": 1830.0, "text": "Now, sleep."},
        {"speaker": "S1", "start": 5400.0, "end": 5420.0, "text": "Something else."}]}

    text, _, _ = links.check("They turn to sleep [00:30:00].", transcript)  # inside the line from 00:29:55

    assert text == "They turn to sleep [00:29:55]."
