"""Search (⌘K, spec §14.2): words match Episode titles, Shows and Transcript lines; results are grouped by Episode.

Kept simple: every word typed must be in the title and Show together, or in one Transcript line (any case, any
order). Each Transcript is read once and kept in memory until its file changes, so a search over 50 long Episodes
is quick.
"""

import json
from pathlib import Path
from typing import NamedTuple

from pod_convo import links
from pod_convo.library import Library
from pod_convo.steps import SO_FAR

MOST_LINES = 20  # lines given per Episode; the rest are counted in `more`


class Said(NamedTuple):
    """One Transcript line, as much of it as Search needs (not its word times)."""

    start: float
    speaker: str  # the Speaker's name as it was when the Transcript was read
    text: str
    lower: str  # the text in lower case, to match


class Read(NamedTuple):
    """One Episode's Transcript as last read, and which file version it came from."""

    path: Path
    mtime: int
    size: int
    lines: list[Said]


class Search:
    def __init__(self) -> None:
        self._read: dict[Path, Read] = {}  # Episode folder → its Transcript as last read

    def __call__(self, library: Library, typed: str) -> list[dict]:
        words = typed.lower().split()
        if not words:
            return []
        found = []
        episodes = library.episodes()
        for gone in set(self._read) - {folder for folder, _ in episodes}:  # deleted or moved: forget it
            del self._read[gone]
        for folder, episode in episodes:
            named = all(word in f"{episode['title']} {episode['show']}".lower() for word in words)
            said = [line for line in self._lines(folder) if all(word in line.lower for word in words)]
            if not named and not said:
                continue
            found.append((named, len(said), {
                "id": episode["id"],
                "title": episode["title"],
                "show": episode["show"],
                "duration": episode["duration"],
                "lines": [{"start": line.start, "speaker": line.speaker, "text": line.text}
                          for line in said[:MOST_LINES]],
                "more": max(0, len(said) - MOST_LINES),
            }))
        # Title or Show matches first, then the Episodes that say it most; else as the library lists them.
        found.sort(key=lambda item: (not item[0], -item[1]))
        return [episode for _, _, episode in found]

    def _lines(self, folder: Path) -> list[Said]:
        """The Transcript's lines (the finished one, else what's heard so far), read again only when it changes.
        A rename of a Speaker rewrites the file, so names stay current."""
        for path in (folder / "transcript.json", folder / SO_FAR):
            try:
                stat = path.stat()
            except OSError:
                continue
            kept = self._read.get(folder)
            if kept and (kept.path, kept.mtime, kept.size) == (path, stat.st_mtime_ns, stat.st_size):
                return kept.lines
            try:
                transcript = json.loads(path.read_text())
                names = links.speaker_names(transcript)
                lines = [Said(line["start"], names.get(line["speaker"]) or links.unnamed(line["speaker"], 0),
                              line["text"], line["text"].lower())
                         for line in transcript["lines"]]
            except (OSError, ValueError, KeyError, TypeError):
                continue
            self._read[folder] = Read(path, stat.st_mtime_ns, stat.st_size, lines)
            return lines
        return []
