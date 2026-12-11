"""SponsorBlock (spec §6.6 Ad breaks): people-submitted times of paid ads (`sponsor`) and a channel plugging itself
(`selfpromo`) in YouTube videos. Fetched just before each Summary job, never polled. Only hints: the AI has the
final say, and no segments never means no ads. Data: CC BY-NC-SA 4.0, https://sponsor.ajay.app/.

It asks by the first characters of the video id's SHA-256 (the privacy endpoint), so SponsorBlock can't tell which
video it was."""

import hashlib
import json
import urllib.parse
import urllib.request
from collections.abc import Callable

API = "https://sponsor.ajay.app/api/skipSegments"
CATEGORIES = ("sponsor", "selfpromo")
PREFIX = 5  # characters of the hash sent; every video sharing them comes back
Fetch = Callable[[str], bytes]


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Pod_Convo"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read()


def segments(video_id: str, fetch: Fetch = _fetch) -> list[dict]:
    """This video's segments, `[{start, end, category}]` in seconds, in order. [] when there are none, or when
    SponsorBlock doesn't answer (a 404 is its way of saying "none")."""
    prefix = hashlib.sha256(video_id.encode()).hexdigest()[:PREFIX]
    query = urllib.parse.urlencode({"categories": json.dumps(list(CATEGORIES))})
    try:
        videos = json.loads(fetch(f"{API}/{prefix}?{query}"))
    except (OSError, ValueError):
        return []
    found = []
    for video in videos if isinstance(videos, list) else []:
        if not isinstance(video, dict) or video.get("videoID") != video_id:
            continue
        for item in video.get("segments") or []:
            try:
                start, end = (float(t) for t in item["segment"])
            except (KeyError, TypeError, ValueError):
                continue
            if item.get("category") in CATEGORIES and end > start:
                found.append({"start": start, "end": end, "category": item["category"]})
    return sorted(found, key=lambda s: s["start"])
