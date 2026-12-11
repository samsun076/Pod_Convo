"""Search (⌘K, spec §14.2): words match Episode titles, Shows and Transcript lines; results are grouped by Episode.

Kept simple: every word typed must be in the title and Show together, or in one Transcript line (any case, any
order). Each Transcript is read once and kept in memory until its file changes, so a search over 50 long Episodes
is quick.
"""

import json
from pathlib import Path

from pod_convo import links
from pod_convo.library import Library
from pod_convo.steps import SO_FAR

MOST_LINES = 20  # lines given per Episode; the rest are counted in `more`


class Search:
    def __init__(self) -> None:
        # Episode folder → (the file read, its mtime and size, [(line, its text in lower case)], Speaker names)
        self._read: dict[Path, tuple[Path, int, int, list[tuple[dict, str]], dict[str, str]]] = {}

    def __call__(self, library: Library, typed: str) -> list[dict]:
        words = typed.lower().split()
        if not words:
            return []
        found = []
        for folder, episode in library.episodes():
            named = all(word in f"{episode['title']} {episode['show']}".lower() for word in words)
            lines, speakers = self._lines(folder)
            said = [line for line, text in lines if all(word in text for word in words)]
            if not named and not said:
                continue
            found.append((named, len(said), {
                "id": episode["id"],
                "title": episode["title"],
                "show": episode["show"],
                "duration": episode["duration"],
                "lines": [{"start": line["start"], "speaker": speakers.get(line["speaker"], ""), "text": line["text"]}
                          for line in said[:MOST_LINES]],
                "more": max(0, len(said) - MOST_LINES),
            }))
        # Title or Show matches first, then the Episodes that say it most; else as the library lists them.
        found.sort(key=lambda item: (not item[0], -item[1]))
        return [item[2] for item in found]

    def _lines(self, folder: Path) -> tuple[list[tuple[dict, str]], dict[str, str]]:
        """The Transcript's lines (the finished one, else what's heard so far), read again only when it changes."""
        for path in (folder / "transcript.json", folder / SO_FAR):
            try:
                stat = path.stat()
            except OSError:
                continue
            kept = self._read.get(folder)
            if kept and kept[:3] == (path, stat.st_mtime_ns, stat.st_size):
                return kept[3], kept[4]
            try:
                transcript = json.loads(path.read_text())
                lines = [(line, line["text"].lower()) for line in transcript["lines"]]
                speakers = links.speaker_names(transcript)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            self._read[folder] = (path, stat.st_mtime_ns, stat.st_size, lines, speakers)
            return lines, speakers
        return [], {}
