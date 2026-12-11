"""SponsorBlock (spec §6.6 Ad breaks): its `sponsor` and `selfpromo` segments are only hints for the AI."""

import hashlib
import json
import urllib.error

from pod_convo.sponsorblock import segments

ID = "2MVPbYbZ7ao"
PREFIX = hashlib.sha256(ID.encode()).hexdigest()[:5]


def answer(body):
    asked = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        if isinstance(body, Exception):
            raise body
        return json.dumps(body).encode()

    return fetch, asked


def test_sponsor_and_selfpromo_segments_of_this_video_come_back_as_hints():
    fetch, asked = answer([
        {"videoID": "someOtherId", "segments": [{"segment": [1.0, 2.0], "category": "sponsor"}]},
        {"videoID": ID, "segments": [
            {"segment": [740.2, 850.9], "category": "sponsor", "votes": 0},
            {"segment": [3600.0, 3630.5], "category": "selfpromo", "votes": 1},
        ]},
    ])

    assert segments(ID, fetch) == [{"start": 740.2, "end": 850.9, "category": "sponsor"},
                                   {"start": 3600.0, "end": 3630.5, "category": "selfpromo"}]
    [url] = asked
    assert url.startswith(f"https://sponsor.ajay.app/api/skipSegments/{PREFIX}?")  # it never says which video
    assert "sponsor" in url and "selfpromo" in url and ID not in url


def test_no_segments_or_no_answer_means_no_hints():
    not_found = urllib.error.HTTPError("https://sponsor.ajay.app", 404, "Not Found", {}, None)

    assert segments(ID, answer(not_found)[0]) == []
    assert segments(ID, answer(OSError("offline"))[0]) == []
    assert segments(ID, answer({"not": "a list"})[0]) == []
