import json

from conftest import video


def add(client, link, **extra):
    return client.post("/api/episodes", json={"link": link, **extra})


def test_pasting_a_video_link_makes_the_episode_folder(opened, episode_folder):
    _, client = opened
    response = add(client, "https://www.youtube.com/watch?v=1bR0gtecoHU")

    assert response.status_code == 201
    folder = episode_folder / "All-In Podcast" / "2026-11-17 Databricks CEO - AGI Is Already Here [1bR0gtecoHU]"
    assert json.loads((folder / "episode.json").read_text())["title"] == "Databricks CEO: AGI Is Already Here"
    assert "# Databricks CEO: AGI Is Already Here" in (folder / "episode.md").read_text()
    assert (folder / "thumbnail.jpg").read_bytes() == b"\xff\xd8 jpeg from https://i.ytimg.com/vi/1bR0gtecoHU/maxresdefault.jpg"
    card = response.json()["episode"]
    assert card.pop("added")  # when it was pasted
    assert card == {
        "id": "1bR0gtecoHU",
        "title": "Databricks CEO: AGI Is Already Here",
        "show": "All-In Podcast",
        "duration": 3726,
        "status": "in_line",
        "step": None,
        "progress": None,
        "note": None,
        "steps_done": [],
        "error": None,
        "can_cancel": True,
        "warning": None,
        "waiting_for_ai": None,
        "opened": None,
        "ready_at": None,
        "show_url": "https://www.youtube.com/channel/UCESLZhusAkFfsNsApnjF_Cg",
        "new": False,
    }


def folders(root):
    return sorted(p.relative_to(root).as_posix() for p in root.glob("*/*")) if root.exists() else []


def test_short_links_and_other_video_link_shapes_are_accepted(opened, ytdlp):
    _, client = opened
    shapes = {
        "https://youtu.be/1bR0gtecoHU?si=xyz": "1bR0gtecoHU",
        "youtube.com/shorts/abcdefghij1": "abcdefghij1",
        "https://m.youtube.com/watch?v=abcdefghij2&t=30s": "abcdefghij2",
        "https://www.youtube.com/watch?v=abcdefghij3&list=PL123": "abcdefghij3",
        "https://www.youtube.com/live/abcdefghij4": "abcdefghij4",
    }
    for link, id in shapes.items():
        ytdlp.answers[id] = video(id)
        response = add(client, link)
        assert (response.status_code, response.json()["episode"]["id"]) == (201, id), link


def test_playlist_channel_and_foreign_links_are_refused_without_asking_youtube(opened, ytdlp, episode_folder):
    _, client = opened
    cases = {
        "https://www.youtube.com/playlist?list=PL123": "That's a playlist link. Paste a link to one Episode instead.",
        "https://www.youtube.com/@allin": "That's a channel link. Paste a link to one Episode instead.",
        "https://www.youtube.com/channel/UCESLZhusAkFfsNsApnjF_Cg": "That's a channel link. Paste a link to one Episode instead.",
        "https://example.com": "That isn't a YouTube link. Paste a link to one YouTube video.",
        "hello there": "That isn't a YouTube link. Paste a link to one YouTube video.",
    }
    for link, said in cases.items():
        response = add(client, link)
        assert (response.status_code, response.json()) == (422, {"refused": said}), link
    assert ytdlp.calls == []
    assert folders(episode_folder) == []


def test_youtube_errors_become_one_plain_line_and_no_folder(opened, ytdlp, episode_folder):
    _, client = opened
    errors = {
        "privatevid1": ("ERROR: [youtube] privatevid1: Private video. Sign in if you've been granted access to this video",
                        "This video is private, so Pod_Convo can't get it."),
        "membersonly": ("ERROR: [youtube] membersonly: Join this channel to get access to members-only content like this video, and other exclusive perks.",
                        "This video is for channel members only, so Pod_Convo can't get it."),
        "agegated123": ("ERROR: [youtube] agegated123: Sign in to confirm your age. This video may be inappropriate for some users.",
                        "This video is age-restricted and needs a YouTube sign-in, so Pod_Convo can't get it."),
        "removedvid1": ("ERROR: [youtube] removedvid1: Video unavailable. This video has been removed by the uploader",
                        "This video was removed, so Pod_Convo can't get it."),
        "premiere123": ("ERROR: [youtube] premiere123: Premieres in 2 hours",
                        "This video isn't out yet. Try again once it's finished."),
    }
    for id, (stderr, said) in errors.items():
        ytdlp.answers[id] = stderr
        assert add(client, f"https://www.youtube.com/watch?v={id}").json() == {"refused": said}, id
    assert folders(episode_folder) == []


def test_live_and_upcoming_videos_are_refused(opened, ytdlp, episode_folder):
    _, client = opened
    ytdlp.answers["livenow1234"] = video("livenow1234", live_status="is_live")
    ytdlp.answers["upcoming123"] = video("upcoming123", live_status="is_upcoming")
    assert add(client, "https://youtu.be/livenow1234").json() == {
        "refused": "This video is still live. Try again once it's finished."
    }
    assert add(client, "https://youtu.be/upcoming123").json() == {
        "refused": "This video isn't out yet. Try again once it's finished."
    }
    assert folders(episode_folder) == []


def test_metadata_only_is_fetched(opened, ytdlp):
    _, client = opened
    add(client, "https://www.youtube.com/watch?v=1bR0gtecoHU")
    assert "--skip-download" in ytdlp.calls[0]


def test_same_video_again_makes_no_copy_and_says_already_in_library(opened, ytdlp, episode_folder):
    _, client = opened
    add(client, "https://www.youtube.com/watch?v=1bR0gtecoHU")
    again = add(client, "https://youtu.be/1bR0gtecoHU")
    assert again.status_code == 200
    assert again.json()["already"] is True
    assert again.json()["episode"]["id"] == "1bR0gtecoHU"
    assert len(folders(episode_folder)) == 1
    assert len(ytdlp.calls) == 1  # found by video id, without asking YouTube


def test_a_copied_in_episode_folder_shows_up_and_counts_as_a_duplicate(opened, episode_folder):
    _, client = opened
    copied = episode_folder / "Some Show" / "renamed by hand"
    copied.mkdir(parents=True)
    episode = {"id": "1bR0gtecoHU", "title": "Copied in", "show": "Some Show", "duration": 60, "status": "in_line"}
    (copied / "episode.json").write_text(json.dumps(episode))

    assert [e["title"] for e in client.get("/api/episodes").json()["episodes"]] == ["Copied in"]
    assert add(client, "https://youtu.be/1bR0gtecoHU").json()["already"] is True
    assert folders(episode_folder) == ["Some Show/renamed by hand"]


def test_over_six_hours_asks_first_then_adds_when_told_to(opened, ytdlp, episode_folder):
    _, client = opened
    ytdlp.answers["longlonglon"] = video("longlonglon", duration=10 * 3600 + 120)
    asked = add(client, "https://youtu.be/longlonglon")
    assert (asked.status_code, asked.json()) == (409, {"confirm": "This is 10 h long and will take a while. Add anyway?"})
    assert folders(episode_folder) == []

    assert add(client, "https://youtu.be/longlonglon", long_ok=True).status_code == 201


def test_not_english_is_added_with_a_warning(opened, ytdlp):
    _, client = opened
    ytdlp.answers["deutsch1234"] = video("deutsch1234", language="de")
    response = add(client, "https://youtu.be/deutsch1234")
    assert response.status_code == 201
    assert response.json()["episode"]["warning"] == "Made for English. This Transcript may be rough."


def test_folder_names_are_safe_for_the_mac(opened, ytdlp, episode_folder):
    _, client = opened
    ytdlp.answers["unsafe12345"] = video(
        "unsafe12345", channel="AC/DC: Live", title='.Why? <AI> "rules" a/b\\c | x*y\n' + "z" * 300
    )
    add(client, "https://youtu.be/unsafe12345")
    [path] = folders(episode_folder)
    show, name = path.split("/")
    assert show == "AC-DC - Live"
    assert name.startswith('2026-11-17 Why- -AI- -rules- a-b-c - x-y z')
    assert name.endswith(" [unsafe12345]")
    assert len(name) < 160


def test_an_episode_and_its_thumbnail_can_be_fetched(opened):
    _, client = opened
    add(client, "https://youtu.be/1bR0gtecoHU")
    assert client.get("/api/episodes/1bR0gtecoHU").json()["episode"]["title"] == "Databricks CEO: AGI Is Already Here"
    thumb = client.get("/api/episodes/1bR0gtecoHU/thumbnail.jpg")
    assert (thumb.status_code, thumb.headers["content-type"]) == (200, "image/jpeg")
    assert client.get("/api/episodes/nopenopenop").status_code == 404


def test_a_video_with_no_hd_thumbnail_falls_back_to_hqdefault(opened, ytdlp, missing_thumbnails, episode_folder):
    _, client = opened
    hd = [f"https://i.ytimg.com/vi/jNQXAC9IVRw/{name}.jpg" for name in ("maxresdefault", "hq720", "sddefault", "mqdefault")]
    missing_thumbnails.update(hd)
    ytdlp.answers["jNQXAC9IVRw"] = video(
        "jNQXAC9IVRw", thumbnails=[{"url": url, "preference": -i} for i, url in enumerate(hd)]
    )
    assert add(client, "https://youtu.be/jNQXAC9IVRw").status_code == 201
    [thumbnail] = episode_folder.glob("*/*/thumbnail.jpg")
    assert thumbnail.read_bytes() == b"\xff\xd8 jpeg from https://i.ytimg.com/vi/jNQXAC9IVRw/hqdefault.jpg"


def test_a_broken_episode_json_is_skipped_and_home_still_lists_the_rest(opened, episode_folder):
    _, client = opened
    add(client, "https://youtu.be/1bR0gtecoHU")
    broken = episode_folder / "Some Show" / "half made"
    broken.mkdir(parents=True)
    (broken / "episode.json").write_text(json.dumps({"id": "abcdefghijk"}))  # valid JSON, keys missing
    listed = client.get("/api/episodes")
    assert listed.status_code == 200
    assert [e["id"] for e in listed.json()["episodes"]] == ["1bR0gtecoHU"]
