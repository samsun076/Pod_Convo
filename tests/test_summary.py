"""The Summary (spec §6.6): the Default AI writes 6 parts; the app checks every time link, quote and URL."""

import json

import httpx
import pytest

from pod_convo.summary import BadOutput, checked


def line(speaker, start, text):
    return {"speaker": speaker, "start": start, "end": start + 30, "text": text, "words": []}


TRANSCRIPT = {
    "speakers": [{"id": "S1", "name": "Dwarkesh Patel", "role": "host", "confirmed": False},
                 {"id": "S2", "name": "Paul Christiano", "role": "guest", "confirmed": False}],
    "lines": [
        line("S1", 0.0, "So walk me through it."),
        line("S2", 372.0, "Honestly, I think it looks pretty boring. Nobody has to break a rule."),
        line("S1", 1120.0, "And then what?"),
        line("S2", 1142.0, "We hand them the keys, one reasonable decision at a time."),
    ],
}
# What the engine heard before clean-up: "um" is still in it.
RAW = {"segments": [{"words": [{"word": w, "start": 0, "end": 0} for w in (
    "So walk me through it. Honestly, I, I think it looks pretty boring. Nobody has to break a rule. "
    "And then what? We hand them the, um, keys, one reasonable decision at a time.").split()]}]}
DESCRIPTION = "Paul's lab: https://alignment.org/ and his essay https://example.com/failure."


def good(**changes) -> dict:
    reply = {
        "theme": "AI goes wrong by a slow handover, not one dramatic moment.",
        "key_points": [{"text": "A takeover would look boring at first.", "at": "00:06:12"},
                       {"text": "We hand AIs the keys step by step.", "at": "00:19:02"},
                       {"text": "No rule has to be broken.", "at": "00:06:12"},
                       {"text": "Each step looks reasonable.", "at": "00:19:02"}],
        "topics": [{"at": "00:00:00", "title": "Intro", "gist": "How it starts."},
                   {"at": "00:18:40", "title": "The handover", "gist": "One reasonable step at a time."}],
        "guests": [{"speaker": "S2", "name": "Paul Christiano", "bio": "AI safety researcher."}],
        "mentioned": [{"name": "Alignment Research Center", "kind": "His work", "note": "The lab he founded",
                       "url": "https://alignment.org/", "at": "00:06:12", "own_work": True}],
        "quotes": [{"text": "Nobody has to break a rule.", "at": "00:06:12"},
                   {"text": "And then what?", "at": "00:18:40"},
                   {"text": "So walk me through it.", "at": "00:00:00"}],
        "starters": ["Why would a takeover look boring?", "What are the keys?", "What should labs do?"],
    }
    return reply | changes


def check(reply, description=DESCRIPTION):
    text = reply if isinstance(reply, str) else json.dumps(reply)
    return checked(text, TRANSCRIPT, RAW, description)


def test_a_good_reply_becomes_the_6_parts_with_each_time_link_on_a_real_line():
    summary = check(good())

    assert summary["theme"] == "AI goes wrong by a slow handover, not one dramatic moment."
    assert [(k["text"], k["time"], k["speaker_id"]) for k in summary["key_points"]][:2] == [
        ("A takeover would look boring at first.", 372.0, "S2"), ("We hand AIs the keys step by step.", 1142.0, "S2")]
    assert [(t["start"], t["end"], t["title"], t["gist"]) for t in summary["topics"]] == [
        (0.0, 1120.0, "Intro", "How it starts."), (1120.0, 1172.0, "The handover", "One reasonable step at a time.")]
    assert summary["guests"] == [{"speaker_id": "S2", "name": "Paul Christiano", "bio": "AI safety researcher."}]
    assert summary["quotes"][0] == {"text": "Nobody has to break a rule.", "time": 372.0, "speaker_id": "S2"}
    assert summary["starters"] == ["Why would a takeover look boring?", "What are the keys?", "What should labs do?"]


@pytest.mark.parametrize("reply", [
    "Sorry, I can't do that.",
    good(theme=""),
    good(key_points=[]),
    good(key_points=good()["key_points"][:3]),  # fewer than 4 Key points
    good(quotes=good()["quotes"][:2]),  # fewer than 3 Best quotes
    good(starters=["What is it about?", "Who is the guest?"]),  # fewer than 3 Starter questions
    good(starters=["What is it about?", "", "Who is the guest?"]),
    {k: v for k, v in good().items() if k != "starters"},
    good(topics="Intro, then the handover"),
    {k: v for k, v in good().items() if k != "mentioned"},
    good(key_points=[{"text": "Said at a time nobody spoke.", "at": "03:00:00"}]),
])
def test_a_broken_reply_or_a_time_link_that_points_at_nothing_is_bad_output(reply):
    with pytest.raises(BadOutput):
        check(reply)


def test_a_best_quote_is_kept_only_if_it_was_said_word_for_word_and_is_saved_as_said_before_clean_up():
    summary = check(good(quotes=[
        {"text": "Nobody has to break a rule.", "at": "00:06:12"},
        {"text": "Nobody needs to break any rule.", "at": "00:06:12"},  # reworded
        {"text": "We hand them the keys, one reasonable decision at a time.", "at": "00:19:02"},  # "um" cleaned out
        {"text": "And then what?", "at": "01:00:00"},  # said, at another time: the time is put right
    ]))

    assert [(q["text"], q["time"]) for q in summary["quotes"]] == [
        ("Nobody has to break a rule.", 372.0),
        ("We hand them the, um, keys, one reasonable decision at a time.", 1142.0),  # the raw words, "um" and all
        ("And then what?", 1120.0)]


def test_a_best_quote_is_saved_as_said_and_runs_at_most_3_sentences():
    summary = check(good(quotes=[
        {"text": "nobody has to break a rule", "at": "00:06:12"},  # the AI's own case and punctuation
        {"text": "Honestly, I think it looks pretty boring. Nobody has to break a rule.", "at": "00:06:12"},
        {"text": "So walk me through it. Honestly, I think it looks pretty boring. Nobody has to break a rule. "
                 "And then what?", "at": "00:00:00"},  # 4 sentences: too long
        {"text": "And then what?", "at": "00:18:40"},
    ]))

    assert [q["text"] for q in summary["quotes"]] == [
        "Nobody has to break a rule.", "Honestly, I, I think it looks pretty boring. Nobody has to break a rule.",
        "And then what?"]


def test_a_mentioned_url_is_kept_only_if_it_is_in_the_youtube_description():
    summary = check(good(mentioned=[
        {"name": "What failure looks like", "kind": "Essay", "url": "https://example.com/failure", "at": None},
        {"name": "Alignment Research Center", "kind": "His work", "url": "https://alignment.org", "own_work": True},
        {"name": "RLHF paper", "kind": "Paper", "url": "https://arxiv.org/abs/1706.03741", "at": "00:19:02"},
    ]))

    assert [(m["name"], m["url"], m["time"]) for m in summary["mentioned"]] == [
        ("Alignment Research Center", "https://alignment.org/", None),  # the guest's own work first
        ("What failure looks like", "https://example.com/failure", None),
        ("RLHF paper", None, 1142.0),  # only said: plain text with ▶
    ]


def test_a_mentioned_url_is_saved_as_the_description_writes_it():
    summary = check(good(mentioned=[{"name": "ARC", "kind": "His work", "url": "http://ALIGNMENT.org", "own_work": True}]),
                    description="See https://alignment.org/ for more.")

    assert summary["mentioned"][0]["url"] == "https://alignment.org/"


def test_guest_bio_is_empty_when_there_is_no_guest_and_never_holds_the_host():
    summary = check(good(guests=[{"speaker": "S1", "name": "Dwarkesh Patel", "bio": "Hosts the show."}]))

    assert summary["guests"] == []


def test_the_ai_finds_ad_breaks_and_nothing_linked_inside_one_ends_up_in_the_summary():
    summary = check(good(
        ad_breaks=[{"from": "00:18:40", "to": "00:18:40"}],  # "And then what?" is an ad read, say
        key_points=good()["key_points"] + [{"text": "Something from the ad.", "at": "00:18:40"}],
        topics=[{"at": "00:00:00", "title": "Intro", "gist": None}, {"at": "00:18:40", "title": "Handover", "gist": None}],
        mentioned=[{"name": "AG1", "kind": "Product", "at": "00:18:40"}, {"name": "ARC", "kind": "His work", "at": None}],
        quotes=good()["quotes"] + [{"text": "Honestly, I think it looks pretty boring.", "at": "00:06:12"}],
    ))

    assert summary["ad_breaks"] == [{"start": 1120.0, "end": 1142.0}]
    assert "Something from the ad." not in [k["text"] for k in summary["key_points"]]
    assert [m["name"] for m in summary["mentioned"]] == ["ARC"]
    assert 1120.0 not in [q["time"] for q in summary["quotes"]]
    assert [(t["title"], t["start"]) for t in summary["topics"]] == [("Intro", 0.0), ("Handover", 1142.0)]


def test_an_ad_break_the_user_said_is_not_an_ad_stays_normal_talk():
    summary = checked(json.dumps(good(ad_breaks=[{"from": "00:18:40", "to": "00:18:40"}])), TRANSCRIPT, RAW,
                      DESCRIPTION, not_ads=[{"start": 1120.0, "end": 1150.0}])

    assert summary["ad_breaks"] == []
    assert "And then what?" in [q["text"] for q in summary["quotes"]]


def test_fewer_than_3_best_quotes_left_after_the_checks_is_bad_output():
    with pytest.raises(BadOutput):
        check(good(ad_breaks=[{"from": "00:18:40", "to": "00:18:40"}],
                   quotes=[{"text": "And then what?", "at": "00:18:40"},  # in the Ad break
                           {"text": "Nobody has to break a rule.", "at": "00:06:12"},
                           {"text": "So walk me through it.", "at": "00:00:00"},
                           {"text": "Nobody needs to break any rule.", "at": "00:06:12"}]))  # never said


# ── through the running app (fake YouTube, engines and `claude`) ──

from test_line import add, status, wait_for  # noqa: E402

ID = "1bR0gtecoHU"
NAMES = json.dumps({"speakers": [{"id": "S1", "name": "Jason Calacanis", "role": "host"},
                                 {"id": "S2", "name": "Ali Ghodsi", "role": "guest"}]})
# The fake Episode's Transcript is two lines: S1 "Welcome back." at 0:00, S2 "Today we talk." at 0:02.
SUMMARY = json.dumps({
    "theme": "Databricks' CEO on where AI is going.",
    "key_points": [{"text": "The show opens.", "at": "00:00:00"}, {"text": "They are back.", "at": "00:00:00"},
                   {"text": "There is a topic.", "at": "00:00:02"}, {"text": "They will talk.", "at": "00:00:02"}],
    "topics": [{"at": "00:00:00", "title": "Hello", "gist": "They say hello."}],
    "guests": [{"speaker": "S2", "name": "Ali Ghodsi", "bio": "Runs Databricks."}],
    "mentioned": [{"name": "Databricks", "kind": "His work", "note": "His company", "url": "https://databricks.com",
                   "at": "00:00:02", "own_work": True}],
    "quotes": [{"text": "Today we talk.", "at": "00:00:02"}, {"text": "Today we talk.", "at": "00:00:02"},
               {"text": "We never said this.", "at": "00:00:00"}, {"text": "Welcome back.", "at": "00:00:00"},
               {"text": "we talk", "at": "00:00:02"}],
    "starters": ["Who is Ali Ghodsi?", "Is AGI already here?", "What does Databricks do?"],
})
EVERY_JOB = json.dumps(json.loads(NAMES) | json.loads(SUMMARY))  # one answer that does for the names and the Summary


@pytest.fixture
def steps():
    return None  # the real steps


def the_folder(episode_folder):
    [folder] = episode_folder.glob("*/*/")
    return folder


def summary(client):
    return client.get(f"/api/episodes/{ID}/summary").json()["summary"]


def test_after_the_names_the_ai_writes_the_summary_and_it_is_saved_as_json_and_markdown(
        opened, claude, episode_folder):
    _, client = opened
    claude.set(answers=[NAMES, SUMMARY])
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "ready")

    assert status(client, ID)["steps_done"][-2:] == ["names", "summary"]
    shown = summary(client)
    assert shown["theme"] == "Databricks' CEO on where AI is going."
    assert shown["quotes"][0] == {"text": "Today we talk.", "time": 2.5, "speaker_id": "S2", "speaker": "Ali Ghodsi"}
    assert len(shown["quotes"]) == 3  # the same quote twice counts once; one never said is dropped
    assert shown["guests"] == [{"speaker_id": "S2", "name": "Ali Ghodsi", "bio": "Runs Databricks."}]
    [_, asked] = [m["message"]["content"] for m in claude.got() if m["type"] == "user"]
    assert "[00:00:02] S2: Today we talk." in asked and "S2 = Ali Ghodsi (guest)" in asked
    folder = the_folder(episode_folder)
    assert json.loads((folder / "summary.json").read_text())["theme"] == shown["theme"]
    md = (folder / "summary.md").read_text()
    assert "Databricks' CEO on where AI is going." in md
    assert f"“Today we talk.” — Ali Ghodsi [00:00:02](https://www.youtube.com/watch?v={ID}&t=2s)" in md


def test_a_rename_shows_in_the_summary(opened, claude, episode_folder):
    _, client = opened
    claude.set(answers=[NAMES, SUMMARY])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")

    client.post(f"/api/episodes/{ID}/speakers", json={"names": {"S2": "Ali G."}})

    assert summary(client)["quotes"][0]["speaker"] == "Ali G."
    assert summary(client)["guests"][0]["name"] == "Ali G."
    assert "— Ali G. [00:00:02]" in (the_folder(episode_folder) / "summary.md").read_text()


def test_bad_output_is_retried_once_without_a_word(opened, claude):
    _, client = opened
    claude.set(answers=[NAMES, "Here is your summary!", SUMMARY])
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "ready")

    assert summary(client)["theme"] == "Databricks' CEO on where AI is going."


def test_bad_output_twice_says_the_summary_didnt_come_out_right_with_retry(opened, claude):
    _, client = opened
    claude.set(answers=[NAMES, "Here is your summary!", "{}"])
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "failed")

    episode = status(client, ID)
    assert (episode["step"], episode["error"]["message"]) == ("summary", "The Summary didn't come out right.")
    assert "Here is your summary!" in episode["error"]["details"]
    assert summary(client) is None

    claude.set(answer=SUMMARY)
    client.post(f"/api/episodes/{ID}/retry")
    wait_for(lambda: status(client, ID)["status"] == "ready")
    assert summary(client)["theme"] == "Databricks' CEO on where AI is going."


def test_an_ai_that_crashes_twice_says_so_not_that_the_summary_came_out_wrong(opened, claude):
    _, client = opened
    claude.set(answers=[NAMES, {"crash": True}])
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "failed")

    error = status(client, ID)["error"]
    assert (error["message"], error["advice"]) == ("Claude stopped before the Summary was done.",
                                                   "Press Retry to write it again.")
    assert "Segmentation fault" in error["details"]


def test_an_ai_that_takes_too_long_twice_says_so(start_server, claude, monkeypatch):
    monkeypatch.setenv("POD_CONVO_SUMMARY_SECONDS", "0.5")  # 10 min, sped up
    claude.set(answers=[NAMES, {"seconds": 3}])
    app, base = start_server()
    with httpx.Client(base_url=base) as client:
        client.get(f"/open?code={app.state.codes.new()}")
        add(client, ID)

        wait_for(lambda: status(client, ID)["status"] == "failed", seconds=15)

        error = status(client, ID)["error"]
        assert error["message"] == "Claude took too long to write the Summary."


def test_the_prompt_in_application_support_is_used_instead_of_the_default(opened, claude, settings_dir):
    _, client = opened
    (settings_dir / "summary-prompt.md").write_text("Write like a pirate.")
    claude.set(answers=[NAMES, SUMMARY])
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "ready")

    prompt = claude.runs()[-1]["prompt"]
    assert prompt.startswith("Write like a pirate.")
    assert '"key_points"' in prompt  # the parts never change


def test_signed_out_the_names_and_summary_wait_and_carry_on_by_themselves_once_signed_in(opened, claude):
    _, client = opened
    claude.set(signed_out=True)
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "waiting_ai")
    episode = status(client, ID)
    assert (episode["step"], episode["waiting_for_ai"]["reason"]) == ("names", "signed_out")
    assert client.get(f"/api/episodes/{ID}/transcript").json()["done"]  # the Transcript is made anyway

    claude.set(answers=[NAMES, SUMMARY])
    claude.forget()
    assert client.get("/api/claude/sign-in").json()["signed_in"] is True  # as when the window gets focus

    wait_for(lambda: status(client, ID)["status"] == "ready")
    assert summary(client)["guests"][0]["name"] == "Ali Ghodsi"


def test_at_its_usage_limit_the_summary_waits_until_the_limit_lifts(opened, claude):
    _, client = opened
    claude.set(answers=[NAMES, {"usage_limit": 4102444800}])  # it lifts in 2100
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "waiting_ai")

    episode = status(client, ID)
    assert episode["step"] == "summary"
    assert episode["waiting_for_ai"]["reason"] == "usage_limit"
    assert episode["waiting_for_ai"]["resets_at"] == 4102444800


def rewrite(client, theme, claude):
    claude.set(answer=json.dumps(json.loads(SUMMARY) | {"theme": theme}))
    assert client.post(f"/api/episodes/{ID}/summary/rewrite").status_code == 200
    wait_for(lambda: status(client, ID)["status"] == "ready" and summary(client)["theme"] == theme)


def test_rewrite_keeps_3_versions_and_a_4th_deletes_the_oldest(opened, claude, episode_folder):
    _, client = opened
    claude.set(answers=[NAMES, json.dumps(json.loads(SUMMARY) | {"theme": "First."})])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")

    for theme in ("Second.", "Third.", "Fourth."):
        rewrite(client, theme, claude)

    older = client.get(f"/api/episodes/{ID}/summary").json()["older"]
    assert [o["theme"] for o in older] == ["Third.", "Second."]
    assert len(list((the_folder(episode_folder) / "old-summaries").glob("*.json"))) == 2


def test_picking_an_older_version_makes_it_the_current_one(opened, claude, episode_folder):
    _, client = opened
    claude.set(answers=[NAMES, json.dumps(json.loads(SUMMARY) | {"theme": "First.", "starters": ["A?", "B?", "C?"]})])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    rewrite(client, "Second.", claude)
    [first] = client.get(f"/api/episodes/{ID}/summary").json()["older"]

    switched = client.post(f"/api/episodes/{ID}/summary/switch", json={"version": first["version"]})

    assert switched.status_code == 200
    now = client.get(f"/api/episodes/{ID}/summary").json()
    assert (now["summary"]["theme"], now["summary"]["starters"]) == ("First.", ["A?", "B?", "C?"])
    assert [o["theme"] for o in now["older"]] == ["Second."]
    assert "First." in (the_folder(episode_folder) / "summary.md").read_text()


# ── Ad breaks (spec §6.6, §8, §9) ──

# The same Summary, with "Welcome back." (0:00) found to be an ad read: everything in it points at 0:02.
AD_SUMMARY = json.dumps(json.loads(SUMMARY) | {
    "key_points": [{"text": f"Point {n}.", "at": "00:00:02"} for n in range(4)],
    "quotes": [{"text": "Today we talk.", "at": "00:00:02"}, {"text": "we talk", "at": "00:00:02"},
               {"text": "Today we", "at": "00:00:02"}],
    "ad_breaks": [{"from": "00:00:00", "to": "00:00:00"}],
})


def test_sponsorblock_hints_go_to_the_ai_and_the_ad_breaks_it_finds_are_saved(opened, claude, sponsorblock):
    _, client = opened
    sponsorblock.segments[ID] = [{"start": 0.0, "end": 2.2, "category": "sponsor"}]
    claude.set(answers=[NAMES, AD_SUMMARY])
    add(client, ID)

    wait_for(lambda: status(client, ID)["status"] == "ready")

    [_, asked] = [m["message"]["content"] for m in claude.got() if m["type"] == "user"]
    assert "SponsorBlock" in asked and "[00:00:00]–[00:00:02] sponsor" in asked
    [ad] = summary(client)["ad_breaks"]
    assert ad["start"] == 0.0 and 0 < ad["end"] <= 2.5


def test_not_an_ad_turns_it_back_into_normal_talk_and_sticks_across_a_rewrite(opened, claude, sponsorblock):
    _, client = opened
    claude.set(answers=[NAMES, AD_SUMMARY])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")

    undone = client.post(f"/api/episodes/{ID}/ad-breaks/not-an-ad", json={"start": 0.0})

    assert undone.status_code == 200 and undone.json()["summary"]["ad_breaks"] == []
    assert summary(client)["ad_breaks"] == []
    claude.set(answer=json.dumps(json.loads(AD_SUMMARY) | {"theme": "Second."}))  # the AI marks it again
    client.post(f"/api/episodes/{ID}/summary/rewrite")
    wait_for(lambda: status(client, ID)["status"] == "ready" and summary(client)["theme"] == "Second.")
    assert summary(client)["ad_breaks"] == []
    asked = [m["message"]["content"] for m in claude.got() if m["type"] == "user"][-1]
    assert "not Ad breaks" in asked and "[00:00:00]" in asked
    assert sponsorblock.asked == [ID, ID]  # fetched again for the Rewrite
    assert client.post(f"/api/episodes/{ID}/ad-breaks/not-an-ad", json={"start": 99.0}).status_code == 404


def test_the_chat_s_system_prompt_marks_the_ad_breaks_so_the_ai_skips_them_unless_asked(opened, claude):
    _, client = opened
    claude.set(answers=[NAMES, AD_SUMMARY])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    claude.set()
    claude.forget()

    client.post(f"/api/episodes/{ID}/chats", json={"text": "Who were the sponsors?"})

    wait_for(lambda: claude.runs())
    prompt = claude.runs()[0]["prompt"]
    assert "[Ad break starts]\n[00:00:00] Jason Calacanis: Welcome back.\n[Ad break ends]\n[00:00:02]" in prompt
    assert "Skip Ad breaks" in prompt


def test_the_chat_s_system_prompt_has_the_summary(opened, claude):
    _, client = opened
    claude.set(answers=[NAMES, SUMMARY])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    claude.set()
    claude.forget()

    client.post(f"/api/episodes/{ID}/chats", json={"text": "Who is the guest?"})

    wait_for(lambda: claude.runs())
    prompt = claude.runs()[0]["prompt"]
    assert "Theme: Databricks' CEO on where AI is going." in prompt
    assert "- [00:00:00] Hello: They say hello." in prompt  # the Topic timeline
    assert "- Ali Ghodsi: Runs Databricks." in prompt
    assert prompt.index("Summary") < prompt.index("Transcript:")


# ── Rewrite and Older versions ──

def test_summary_md_has_the_starter_questions(opened, claude, episode_folder):
    _, client = opened
    claude.set(answers=[NAMES, SUMMARY])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")

    md = (the_folder(episode_folder) / "summary.md").read_text()

    assert "## Starter questions" in md and "- Is AGI already here?" in md


def test_older_versions_still_work_while_a_rewrite_waits_for_an_ai(opened, claude):
    _, client = opened
    claude.set(answers=[NAMES, json.dumps(json.loads(SUMMARY) | {"theme": "First."})])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    rewrite(client, "Second.", claude)
    claude.set(signed_out=True)
    client.post(f"/api/episodes/{ID}/summary/rewrite")
    wait_for(lambda: status(client, ID)["status"] == "waiting_ai")
    [first] = client.get(f"/api/episodes/{ID}/summary").json()["older"]

    switched = client.post(f"/api/episodes/{ID}/summary/switch", json={"version": first["version"]})

    assert switched.status_code == 200 and switched.json()["summary"]["theme"] == "First."


def test_old_versions_are_trimmed_by_when_they_were_last_current_so_one_just_picked_is_kept(opened, claude):
    _, client = opened
    claude.set(answers=[NAMES, json.dumps(json.loads(SUMMARY) | {"theme": "First."})])
    add(client, ID)
    wait_for(lambda: status(client, ID)["status"] == "ready")
    rewrite(client, "Second.", claude)
    rewrite(client, "Third.", claude)
    oldest = next(o for o in client.get(f"/api/episodes/{ID}/summary").json()["older"] if o["theme"] == "First.")
    client.post(f"/api/episodes/{ID}/summary/switch", json={"version": oldest["version"]})

    rewrite(client, "Fourth.", claude)

    older = client.get(f"/api/episodes/{ID}/summary").json()["older"]
    assert [o["theme"] for o in older] == ["First.", "Third."]  # last current first; "Second." went


def test_a_damaged_older_version_file_is_skipped(tmp_path):
    from pod_convo.summary import older
    (tmp_path / "old-summaries").mkdir()
    (tmp_path / "old-summaries" / "broken.json").write_text(json.dumps({"retired": "2026-12-04T10:00:00", "theme": "x"}))
    (tmp_path / "old-summaries" / "good.json").write_text(json.dumps(
        {"written": "2026-12-03T10:00:00", "ai": "claude", "theme": "An older take."}))

    assert [o["theme"] for o in older(tmp_path)] == ["An older take."]
