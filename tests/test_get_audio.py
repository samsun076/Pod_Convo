"""Get the audio: the first step of the line, with the app's own (fake) yt-dlp."""

import httpx
import pytest
from conftest import TOKEN, video
from test_line import add, episode_json, settled, status, wait_for

from pod_convo.server import COOKIE

BOT = "ERROR: [youtube] 1bR0gtecoHU: Sign in to confirm you're not a bot. Use --cookies-from-browser"


@pytest.fixture
def steps():
    return None  # the real steps


def test_the_audio_is_downloaded_as_opus_without_re_encoding_and_kept(opened, ytdlp, speakers, episode_folder):
    _, client = opened
    speakers.main.held = True  # stop at Find who is speaking: once the Transcript is done, the audio goes
    add(client, "1bR0gtecoHU")

    wait_for(lambda: status(client, "1bR0gtecoHU")["step"] == "speakers")
    [args] = ytdlp.download_args
    assert args[args.index("-f") + 1] == "bestaudio[acodec=opus]/bestaudio"
    assert not {"-x", "--extract-audio", "--recode-video"} & set(args)
    episode = episode_json(episode_folder, "1bR0gtecoHU")
    assert (episode["steps_done"][0], episode["audio"]) == ("audio", "audio.webm")
    [audio] = episode_folder.glob("*/*/audio.webm")
    assert audio.read_bytes() == b"opus audio"


def test_the_card_shows_the_step_and_percent_live(opened, ytdlp):
    _, client = opened
    ytdlp.held.add("1bR0gtecoHU")
    with client.stream("GET", "/api/events") as stream:
        add(client, "1bR0gtecoHU")
        seen = []
        for line in stream.iter_lines():
            if line.startswith("data: {") and '"step": "audio"' in line:
                seen.append(line)
            if '"progress": 50' in line:
                break
    assert '"status": "working"' in seen[-1]
    card = status(client, "1bR0gtecoHU")
    assert (card["status"], card["step"], card["progress"]) == ("working", "audio", 50)


def test_a_failed_download_updates_yt_dlp_and_retries_once_silently(opened, ytdlp):
    _, client = opened
    ytdlp.downloads["1bR0gtecoHU"] = [BOT, None]
    add(client, "1bR0gtecoHU")

    wait_for(lambda: settled(client, "1bR0gtecoHU"))
    assert ytdlp.downloaded == ["1bR0gtecoHU", "1bR0gtecoHU"]
    assert ytdlp.updates == 2  # once at start, once after the failure
    assert client.get("/api/problems").json() == {"problems": []}


def test_failing_twice_turns_the_card_red_the_line_moves_on_and_retry_goes_to_the_end(opened, ytdlp, claude):
    from test_summary import EVERY_JOB

    _, client = opened
    claude.set(answer=EVERY_JOB)
    for id in ("secondvideo", "thirdvideo1"):
        ytdlp.answers[id] = video(id)
    ytdlp.downloads["1bR0gtecoHU"] = [BOT, BOT, None]
    ytdlp.held.add("thirdvideo1")
    add(client, "1bR0gtecoHU")
    add(client, "secondvideo")
    add(client, "thirdvideo1")

    wait_for(lambda: settled(client, "secondvideo"))
    failed = status(client, "1bR0gtecoHU")
    assert (failed["status"], failed["step"]) == ("failed", "audio")
    assert failed["error"]["message"] == "YouTube blocked the download."
    assert failed["error"]["advice"] == "Wait a bit, then Retry."
    assert "not a bot" in failed["error"]["details"]

    retried = client.post("/api/episodes/1bR0gtecoHU/retry")
    assert retried.json()["episode"]["status"] == "in_line", retried.text
    wait_for(lambda: status(client, "thirdvideo1")["status"] == "working")
    assert status(client, "1bR0gtecoHU")["status"] == "in_line"  # behind the third one now

    client.post("/api/episodes/thirdvideo1/cancel")
    wait_for(lambda: settled(client, "1bR0gtecoHU"))
    assert client.post("/api/episodes/1bR0gtecoHU/retry").status_code == 409  # nothing to retry


def test_no_internet_waits_then_carries_on_by_itself(opened, mac):
    _, client = opened
    mac.internet = False
    add(client, "1bR0gtecoHU")
    wait_for(lambda: status(client, "1bR0gtecoHU")["status"] == "waiting")

    mac.internet = True
    wait_for(lambda: settled(client, "1bR0gtecoHU"))


def test_yt_dlp_updates_at_start_at_most_once_a_day(start_server, ytdlp):
    start_server()
    wait_for(lambda: ytdlp.updates == 1)
    start_server.stop()
    start_server()
    start_server.stop()
    assert ytdlp.updates == 1


def test_only_a_failed_update_is_shown(opened, ytdlp):
    _, client = opened
    wait_for(lambda: ytdlp.updates == 1)
    assert client.get("/api/problems").json() == {"problems": []}

    ytdlp.update_error = "error: Failed to fetch: `https://pypi.org/simple/yt-dlp/`"
    ytdlp.downloads["1bR0gtecoHU"] = [BOT, None]
    add(client, "1bR0gtecoHU")
    wait_for(lambda: client.get("/api/problems").json()["problems"] != [])
    [problem] = client.get("/api/problems").json()["problems"]
    assert problem["message"] == "Pod_Convo couldn't update its YouTube downloader."
    assert "Failed to fetch" in problem["details"]
    assert problem["button"] == "Try again"

    ytdlp.update_error = None
    client.post("/api/problems/ytdlp_update/fix")  # Try again
    wait_for(lambda: client.get("/api/problems").json()["problems"] == [])


def test_a_failed_update_stays_shown_after_a_restart_until_a_good_update(start_server, ytdlp):
    def problems(base):
        with httpx.Client(base_url=base) as client:
            client.cookies.set(COOKIE, TOKEN)
            return client.get("/api/problems").json()["problems"]

    _, base = start_server()
    wait_for(lambda: ytdlp.updates == 1)  # a good update at start
    ytdlp.update_error = "error: Failed to fetch"
    ytdlp.downloads["1bR0gtecoHU"] = [BOT, None]
    with httpx.Client(base_url=base) as client:
        client.cookies.set(COOKIE, TOKEN)
        add(client, "1bR0gtecoHU")
    wait_for(lambda: problems(base) != [])
    start_server.stop()

    _, base = start_server()
    assert [p["id"] for p in problems(base)] == ["ytdlp_update"]
    start_server.stop()

    ytdlp.update_error = None
    _, base = start_server()
    wait_for(lambda: problems(base) == [])  # tried again at start, even within the day
