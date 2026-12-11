"""Speaker names (spec §6.5). After Find who is speaking, the AI guesses each Speaker's name and role from the YouTube
title, description and channel plus the first ~10 min of the Transcript. The user can confirm, rename and merge
(two Speakers given the same name become one). A rename changes one spot: the Speaker list in transcript.json.
Turn boundaries never move.
"""

import json
import re
import threading
from pathlib import Path

from pod_convo import links
from pod_convo.transcript import markdown

FIRST = 10 * 60  # seconds of Transcript the AI reads
ROLES = ("host", "guest")
LONGEST = 60  # characters in a name

INSTRUCTIONS = """You name the Speakers of one podcast Episode.

You get the Episode's YouTube title, channel and description, then the first minutes of its Transcript. Each line
starts with its time and a Speaker id (S1, S2…). The ids come from a model that told the voices apart; it does not
know who anyone is.

Reply with JSON only, no other words, like:
{"speakers": [{"id": "S1", "name": "Dwarkesh Patel", "role": "host"}, {"id": "S2", "name": "Paul Christiano", "role": "guest"}]}

- One entry per Speaker id that talks in the lines you get.
- "name": the person's name as the title, description or talk gives it. If you are not sure who it is, null.
  Never invent a name.
- "role": "host" (runs the Show, asks the questions) or "guest", or null if unclear.
"""


def question(episode: dict, transcript: dict) -> str:
    """What the AI is asked: the YouTube info, then the first ~10 min of the Transcript by Speaker id."""
    out = [
        f"Title: {episode.get('title') or ''}",
        f"Channel: {episode.get('show') or ''}",
        "Description:",
        episode.get("description") or "(none)",
        "",
        "Transcript (first 10 minutes):",
    ]
    out += [f"[{links.clock(line['start'])}] {line['speaker']}: {line['text']}"
            for line in transcript["lines"] if line["start"] < FIRST]
    return "\n".join(out) + "\n"


def guessed(reply: str, transcript: dict) -> dict[str, dict]:
    """The AI's reply → `{Speaker id: {name, role}}`. Anything broken or unknown is left out; a name it isn't sure
    of is None, so that Speaker stays "Speaker N". Only the user may merge Speakers: a name the AI gives twice goes
    to the first Speaker only, and the other stays "Speaker N" until the user decides."""
    found = re.search(r"\{.*\}", reply or "", re.S)
    try:
        entries = json.loads(found.group(0))["speakers"] if found else []
    except (ValueError, KeyError, TypeError):
        return {}
    ids = {speaker["id"] for speaker in transcript["speakers"]}
    out, given = {}, set()
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and entry.get("id") in ids and entry["id"] not in out:
            role = entry.get("role") if entry.get("role") in ROLES else None
            name = clean(entry.get("name"))
            if name and name.casefold() in given:
                name = role = None
            given.add(name.casefold() if name else "")
            out[entry["id"]] = {"name": name, "role": role}
    return out


def clean(name) -> str | None:
    """A name as saved: one line, trimmed, not too long. Empty is None ("Speaker N")."""
    if not isinstance(name, str):
        return None
    return re.sub(r"\s+", " ", name).strip()[:LONGEST].strip() or None


def renamed(transcript: dict, names: dict[str, str | None], roles: dict[str, str | None] | None = None,
            confirm: bool | set[str] = False) -> dict:
    """The Transcript with new names (and roles). Two Speakers with the same name become one: the later one's lines
    go to the first, and its id is kept in `merged` so saved answers that point at it still find a name.
    `confirm`: the user said the names are right (Looks right, or saved an Edit): all of them, or these ids."""
    speakers = [dict(speaker) for speaker in transcript["speakers"]]
    for speaker in speakers:
        if speaker["id"] in names:
            speaker["name"] = clean(names[speaker["id"]])
        if roles and speaker["id"] in roles:
            speaker["role"] = roles[speaker["id"]]
        if confirm is True or (confirm and speaker["id"] in confirm):
            speaker["confirmed"] = True
    merged = dict(transcript.get("merged") or {})
    first: dict[str, dict] = {}  # a name (any case) → the first Speaker with it
    kept = []
    for speaker in speakers:
        same = first.get(speaker["name"].casefold()) if speaker["name"] else None
        if same:
            merged[speaker["id"]] = same["id"]
            same["role"] = same["role"] or speaker["role"]
            continue
        if speaker["name"]:
            first[speaker["name"].casefold()] = speaker
        kept.append(speaker)
    for old, new in merged.items():
        while new in merged:  # merged into one that was later merged too
            new = merged[new]
        merged[old] = new
    lines = [line | {"speaker": merged.get(line["speaker"], line["speaker"])} for line in transcript["lines"]]
    return {**transcript, "speakers": kept, "lines": lines, **({"merged": merged} if merged else {})}


_changing = threading.Lock()  # one change of a transcript.json at a time (the guess and the user's Edit)


def change(folder: Path, episode: dict, how) -> dict | None:
    """Read transcript.json, change it with `how(transcript) → new or None` (None: leave it), save it and rewrite
    transcript.md. Returns the new Transcript, or None if nothing changed."""
    with _changing:
        path = folder / "transcript.json"
        new = how(json.loads(path.read_text()))
        if new is None:
            return None
        temp = path.with_name(".transcript.json.tmp")
        temp.write_text(json.dumps(new, indent=1, ensure_ascii=False))
        temp.replace(path)
        md = folder / ".transcript.md.tmp"
        md.write_text(markdown(new, episode["id"], episode["title"]))
        md.replace(folder / "transcript.md")
        return new
