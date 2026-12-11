"""The library: Episode folders on disk. No index file; Episodes are found by scanning."""

import errno
import json
import os
import re
import shutil
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
MAX_NAME = 120  # characters of title in a folder name; keeps whole paths well under macOS limits
NOT_ENGLISH = "Made for English. This Transcript may be rough."
CARD_KEYS = {"id", "title", "show", "duration", "status"}  # what an episode.json needs to show a card
_writing = threading.RLock()


@contextmanager
def writing():
    """The Episode write lock. Every write into an Episode folder made outside the line (Speaker names, Not an ad,
    Older versions, Chats, Recaps, Kept answers) and every line step's write takes it, and finds the Episode's folder
    only once inside. A Storage move holds it the whole time, so no write lands in an old copy that is then deleted.
    While holding it, take no other lock of the app's (only names' and summary's own)."""
    with _writing:
        yield


def safe_name(text: str, limit: int = MAX_NAME) -> str:
    """Text made safe as one folder name on macOS (and readable)."""
    text = re.sub(r"\s+", " ", text).replace(": ", " - ")
    text = UNSAFE.sub("-", text).strip().lstrip(".").strip()
    return text[:limit].rstrip(" .") or "Untitled"


def folder_name(meta: dict) -> tuple[str, str]:
    """(Show folder, Episode folder) for yt-dlp metadata: `<Show>/<upload date> <title> [<id>]`."""
    show = safe_name(meta.get("channel") or meta.get("uploader") or "Unknown Show")
    date = meta.get("upload_date") or ""
    date = f"{date[:4]}-{date[4:6]}-{date[6:8]}" if len(date) == 8 else "Undated"
    return show, f"{date} {safe_name(meta.get('title') or 'Untitled')} [{meta['id']}]"


def is_english(meta: dict) -> bool:
    language = (meta.get("language") or "en").lower()
    return language.split("-")[0] == "en"


def card(episode: dict) -> dict:
    """What the web app needs to show an Episode's card."""
    return {
        "id": episode["id"],
        "title": episode["title"],
        "show": episode["show"],
        "duration": episode["duration"],
        "status": episode["status"],  # in_line · working · waiting (for internet) · waiting_ai · failed · ready
        "step": episode.get("step"),  # the step it is on (or failed at): audio, …
        "progress": episode.get("progress"),  # 0–100 while working, else null
        "note": episode.get("note"),  # while working, words to show instead of the step's own (a model download)
        "steps_done": episode.get("steps_done", []),
        "error": episode.get("error"),  # {message, advice, details} when failed
        # when waiting_ai: {reason: no_ai · signed_out · usage_limit, details, resets_at, since}
        "waiting_for_ai": episode.get("waiting_for_ai"),
        "can_cancel": not episode.get("transcript_done", False),
        "warning": None if episode.get("english", True) else NOT_ENGLISH,
        "added": episode.get("added"),  # ISO time it was pasted
        "opened": episode.get("opened"),  # ISO time its Hub was last opened, or null
        "show_url": episode.get("show_url"),  # the Show on YouTube, if YouTube said
        "ready_at": episode.get("ready_at"),  # ISO time it last became ready, or null
        # finished while no window was open, and not opened since
        "new": episode["status"] == "ready" and bool(episode.get("finished_away")) and not opened_since_ready(episode),
    }


def opened_since_ready(episode: dict) -> bool:
    """Its Hub was opened after it became ready (an open while it was still working doesn't count)."""
    opened, ready_at = episode.get("opened"), episode.get("ready_at")
    return bool(opened) and (not ready_at or opened >= ready_at)


def youtube_info(episode: dict) -> dict:
    """The free YouTube info the Hub shows while it works: link, upload date, description, chapters."""
    date = episode.get("upload_date") or ""
    return {
        "url": episode.get("url") or f"https://www.youtube.com/watch?v={episode['id']}",
        "upload_date": f"{date[:4]}-{date[4:6]}-{date[6:8]}" if len(date) == 8 else None,
        "description": episode.get("description") or "",
        "chapters": [
            {"start": float(c.get("start_time") or 0), "title": c.get("title") or ""}
            for c in episode.get("chapters") or []
        ],
    }


class Library:
    def __init__(self, root: Path) -> None:
        self.root = root

    def episodes(self) -> list[tuple[Path, dict]]:
        """Every Episode folder under the root (any `<Show>/<Episode>/episode.json`), newest added first."""
        found = []
        for path in self.root.glob("*/*/episode.json"):
            try:
                episode = json.loads(path.read_text())
            except (OSError, ValueError):
                continue  # half-copied or hand-broken folder: skip it
            if not isinstance(episode, dict) or not CARD_KEYS <= episode.keys():
                continue  # valid JSON but not a whole Episode: skip it too
            found.append((path.parent, episode))
        found.sort(key=lambda item: item[1].get("added", ""), reverse=True)
        return found

    def find(self, id: str) -> tuple[Path, dict] | None:
        return next(((f, e) for f, e in self.episodes() if e.get("id") == id), None)

    def add(self, meta: dict, thumbnail: bytes | None) -> dict:
        show, name = folder_name(meta)
        folder = self.root / show / name
        # A folder with no episode.json isn't an Episode (a step that wrote after its Episode was cancelled): free.
        folder.mkdir(parents=True, exist_ok=not (folder / "episode.json").exists())
        episode = {
            "id": meta["id"],
            "url": meta.get("webpage_url") or f"https://www.youtube.com/watch?v={meta['id']}",
            "title": meta.get("title") or "Untitled",
            "show": meta.get("channel") or meta.get("uploader") or "Unknown Show",
            "show_url": meta.get("channel_url"),
            "upload_date": meta.get("upload_date"),
            "duration": meta.get("duration") or 0,
            "language": meta.get("language"),
            "english": is_english(meta),
            "description": meta.get("description") or "",
            "chapters": meta.get("chapters") or [],
            "added": datetime.now(UTC).isoformat(timespec="seconds"),
            "line_at": datetime.now(UTC).isoformat(timespec="microseconds"),  # place in line; Retry moves it
            "status": "in_line",
            "steps_done": [],
        }
        if thumbnail:
            (folder / "thumbnail.jpg").write_bytes(thumbnail)
        (folder / "episode.md").write_text(_markdown(episode))
        self.save(folder, episode)
        return episode

    def move(self, to: Path) -> list[Path]:
        """Move every Episode folder to the root `to`, keeping `<Show>/<Episode>`. All or nothing: if one can't go,
        the ones already moved go back and only our own copies are removed (raises OSError). On the same disk each
        folder is just renamed. On another disk each is copied, and the originals are kept: they are returned, to be
        removed with `remove_originals` once the new folder is in use."""
        folders = sorted({path.parent for path in self.root.glob("*/*/episode.json")})
        targets = [to / folder.parent.name / folder.name for folder in folders]
        taken = next((t for t in targets if t.exists()), None)
        if taken:
            raise FileExistsError(errno.EEXIST, "Already there", str(taken))
        made = [d for d in [to, *{t.parent for t in targets}] if not d.exists()]
        renamed: list[tuple[Path, Path]] = []
        copied: list[tuple[Path, Path]] = []
        try:
            for folder, target in zip(folders, targets):
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.rename(folder, target)  # same disk: instant
                    renamed.append((folder, target))
                except OSError as error:
                    if error.errno != errno.EXDEV:
                        raise
                    copied.append((folder, target))  # another disk: copy now, delete the original at the end
                    shutil.copytree(folder, target)
        except OSError:
            for folder, target in reversed(renamed):
                os.rename(target, folder)
            for _, target in copied:
                shutil.rmtree(target, ignore_errors=True)
            for folder in sorted(made, key=lambda d: len(d.parts), reverse=True):
                _remove_if_empty(folder)
            raise
        for show in {folder.parent for folder, _ in renamed}:
            _remove_if_empty(show)
        return [folder for folder, _ in copied]

    @staticmethod
    def remove_originals(originals: list[Path]) -> list[Path]:
        """Remove the old copies left by a move to another disk. Returns those that couldn't be (fully) removed."""
        left = []
        for folder in originals:
            try:
                shutil.rmtree(folder)
            except OSError:
                left.append(folder)
        for show in {folder.parent for folder in originals}:
            _remove_if_empty(show)
        return left

    @staticmethod
    def save(folder: Path, episode: dict) -> None:
        """Write episode.json whole (via a temp file), so a scan never sees half of it."""
        temp = folder / ".episode.json.tmp"
        temp.write_text(json.dumps(episode, indent=2, ensure_ascii=False))
        temp.replace(folder / "episode.json")


def _remove_if_empty(folder: Path) -> None:
    """Remove a folder left empty (macOS's own .DS_Store doesn't count)."""
    try:
        if [path.name for path in folder.iterdir()] == [".DS_Store"]:
            (folder / ".DS_Store").unlink()
        folder.rmdir()
    except OSError:
        pass


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def _markdown(episode: dict) -> str:
    """The people-readable twin of episode.json. Rewritten by the app; hand edits are ignored."""
    date = episode["upload_date"] or ""
    lines = [
        f"# {episode['title']}",
        "",
        f"**Show:** {episode['show']}  ",
        f"**Published:** {date[:4]}-{date[4:6]}-{date[6:8]}  " if len(date) == 8 else "**Published:** unknown  ",
        f"**Length:** {_clock(episode['duration'])}  ",
        f"**Link:** {episode['url']}",
    ]
    if not episode["english"]:
        lines += ["", f"> {NOT_ENGLISH}"]
    if episode["chapters"]:
        lines += ["", "## Chapters", ""]
        lines += [
            f"- [{_clock(c['start_time'])}]({episode['url']}&t={int(c['start_time'])}s) {c['title']}"
            for c in episode["chapters"]
        ]
    if episode["description"]:
        lines += ["", "## Description", "", episode["description"]]
    return "\n".join(lines) + "\n"
